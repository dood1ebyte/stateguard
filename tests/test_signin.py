"""``stateguard login`` and the bridge's use of it, against a strict OAuth service and server."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import queue
import socket
import stat
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from stateguard import bridge, install, signin

STATE = "io.stateguard/executionState"
TOOLS = [{"name": "refund", "inputSchema": {"type": "object"}}]


class Service(ThreadingHTTPServer):
    """An MCP server that wants a sign-in, and the service that does it, on one address."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server_address[1]}"
        self.url = self.base + "/mcp"
        self.resource: dict[str, Any] | None = {
            "resource": self.url,
            "authorization_servers": [self.base],
            "scopes_supported": ["read", "write"],
        }
        self.metadata: dict[str, Any] = {
            "issuer": self.base,
            "authorization_endpoint": self.base + "/authorize?tenant=1",
            "token_endpoint": self.base + "/token",
            "registration_endpoint": self.base + "/register",
            "revocation_endpoint": self.base + "/revoke",
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none", "client_secret_basic"],
            "authorization_response_iss_parameter_supported": True,
        }
        self.wants = True  # a sign-in
        self.answer: dict[str, str] = {}  # what the browser's answer has instead
        self.clients: dict[str, dict[str, Any]] = {}
        self.codes: dict[str, dict[str, str]] = {}
        self.access = ""  # the one access token that is good now
        self.refresh = ""  # the one refresh token that is good now
        self.lifetime: Any = 3600
        self.count = 0
        self.log: list[tuple[str, dict[str, str]]] = []
        self.ran = 0
        self.short_of: str | None = None  # the scope the next call lacks
        self.lock = threading.Lock()

    def tokens(self) -> dict[str, Any]:
        self.count += 1
        self.access, self.refresh = f"access-{self.count}", f"refresh-{self.count}"
        return {
            "access_token": self.access,
            "refresh_token": self.refresh,
            "token_type": "Bearer",
            "expires_in": self.lifetime,
        }

    def asked(self, path: str) -> list[dict[str, str]]:
        return [form for place, form in self.log if place == path]


class Handler(BaseHTTPRequestHandler):
    server: Service

    def log_message(self, *_: Any) -> None:
        pass

    def reply(self, status: int, body: Any = None, **headers: str) -> None:
        raw = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        for name, value in {"Content_Type": "application/json", **headers}.items():
            self.send_header(name.replace("_", "-"), value)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_DELETE(self) -> None:
        self.reply(200)

    def do_GET(self) -> None:
        service, parts = self.server, urllib.parse.urlsplit(self.path)
        if parts.path == "/.well-known/oauth-protected-resource/mcp" and service.resource:
            return self.reply(200, service.resource)
        if parts.path == "/.well-known/oauth-authorization-server" and service.metadata:
            return self.reply(200, service.metadata)
        if parts.path != "/authorize":
            return self.reply(405 if parts.path == "/mcp" else 404)
        asked = dict(urllib.parse.parse_qsl(parts.query))
        service.log.append(("/authorize", asked))
        assert asked["redirect_uri"] in service.clients[asked["client_id"]]["redirect_uris"]
        service.codes["code-1"] = asked
        answer = {"code": "code-1", "state": asked["state"], "iss": service.base}
        answer = {k: v for k, v in {**answer, **service.answer}.items() if v}
        place = asked["redirect_uri"] + "?" + urllib.parse.urlencode(answer)
        return self.reply(302, Location=place)

    def do_POST(self) -> None:
        service = self.server
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/mcp":
            return self.mcp(json.loads(raw))
        if self.path == "/register":
            client = json.loads(raw)
            name = f"client-{len(service.clients) + 1}"
            service.clients[name] = client
            return self.reply(201, {**client, "client_id": name})
        if self.path not in ("/token", "/revoke"):
            return self.reply(404)
        form = dict(urllib.parse.parse_qsl(raw.decode()))
        with service.lock:
            service.log.append((self.path, {**form, "auth": self.headers.get("Authorization", "")}))
            if self.path == "/revoke":
                service.access = service.refresh = ""
                return self.reply(200)
            return self.token(form)

    def token(self, form: dict[str, str]) -> None:
        service = self.server
        if form["grant_type"] == "refresh_token":
            good = form["refresh_token"] == service.refresh  # each works once
        else:
            asked = service.codes.pop(form["code"], {})
            digest = hashlib.sha256(form["code_verifier"].encode()).digest()
            good = (
                asked.get("code_challenge") == base64.urlsafe_b64encode(digest).decode().rstrip("=")
                and asked["redirect_uri"] == form["redirect_uri"]
                and asked["resource"] == form["resource"] == service.url
            )
        if good:
            self.reply(200, service.tokens())
        else:
            self.reply(400, {"error": "invalid_grant", "error_description": "used\x1b[31m up"})

    def mcp(self, message: dict[str, Any]) -> None:
        service = self.server
        given = self.headers.get("Authorization")
        if service.wants and (not service.access or given != f"Bearer {service.access}"):
            where = f"{service.base}/.well-known/oauth-protected-resource/mcp"
            return self.reply(401, WWW_Authenticate=f'Bearer resource_metadata="{where}"')
        if "id" not in message:
            return self.reply(202)
        result: dict[str, Any] = {"tools": TOOLS}
        if message["method"] == "initialize":
            result = {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "shop", "version": "1"},
            }
        elif message["method"] == "tools/call":
            if service.short_of is not None:
                lacks = f'Bearer error="insufficient_scope", scope="{service.short_of}"'
                return self.reply(403, WWW_Authenticate=lacks)
            service.ran += 1
            result = {"content": [{"type": "text", "text": f"done {service.ran}"}]}
        return self.reply(200, {"jsonrpc": "2.0", "id": message["id"], "result": result})


@pytest.fixture
def service() -> Iterator[Service]:
    server = Service()
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty home, and a browser whose person always says yes."""
    folder = tmp_path / "home"
    folder.mkdir()
    for name, value in {"HOME": str(folder), "USERPROFILE": str(folder), "DISPLAY": ":9"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("UV", raising=False)
    monkeypatch.setattr(signin.webbrowser, "open", browse)
    return folder


def browse(page: str) -> bool:
    def visit() -> None:
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            opener.open(page, timeout=10).close()
        except urllib.error.HTTPError as exc:
            exc.close()

    threading.Thread(target=visit, daemon=True).start()
    return True


def sign_in(service: Service, **options: Any) -> list[str]:
    said: list[str] = []
    assert signin.login(service.url, say=said.append, **{"patience": 10, **options}) is True
    return said


class Session:
    """The bridge in this process, as one relay has it."""

    def __init__(self, url: str, headers: dict[str, str] | None = None) -> None:
        self.lines: queue.Queue[dict[str, Any]] = queue.Queue()
        out: Any = self
        self.bridge = bridge.Bridge(url, headers or {}, out, signin.Login(url))
        params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
        self.hello = self.request("initialize", params)

    def write(self, line: bytes) -> None:
        self.lines.put(json.loads(line))

    def flush(self) -> None:
        pass

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        self.bridge.line(json.dumps(message).encode())
        return self.lines.get(timeout=20)

    def call(self) -> dict[str, Any]:
        return self.request("tools/call", {"name": "refund", "arguments": {}})


def stored(home: Path) -> Path:
    (path,) = (home / ".stateguard" / "logins").glob("*.json")
    return path


def test_signing_in_and_calling(service: Service, home: Path) -> None:
    said = sign_in(service)
    (asked,) = service.asked("/authorize")
    assert asked["tenant"] == "1" and asked["resource"] == service.url
    assert asked["scope"] == "read write" and asked["code_challenge_method"] == "S256"
    (client,) = service.clients.values()
    assert client["application_type"] == "native" and client["client_name"] == "StateGuard"
    session = Session(service.url)
    assert session.call()["result"]["content"][0]["text"] == "done 1"
    assert not any("access-" in line or "refresh-" in line for line in said)
    if os.name != "nt":
        assert stat.S_IMODE(stored(home).stat().st_mode) == 0o600
        assert stat.S_IMODE(stored(home).parent.stat().st_mode) == 0o700


def test_a_token_that_ran_out_is_renewed_and_the_call_runs_once(service: Service) -> None:
    sign_in(service)
    session = Session(service.url)
    for expected in (1, 2):  # the second time with the new refresh token
        service.access = "changed"
        assert session.call()["result"]["content"][0]["text"] == f"done {expected}"
    assert service.ran == 2 and service.count == 3


def test_a_token_about_to_run_out_is_renewed_first(service: Service) -> None:
    service.lifetime = 30
    sign_in(service)
    service.lifetime = 3600
    session = Session(service.url)
    session.call()
    assert [f["grant_type"] for f in service.asked("/token")][1:] == ["refresh_token"]


def test_relays_that_find_the_token_over_at_once_renew_it_once(service: Service) -> None:
    sign_in(service)
    logins = [signin.Login(service.url) for _ in range(8)]
    service.access = "changed"
    results: list[bool] = []
    threads = [
        threading.Thread(target=lambda one=one: results.append(one.renew("access-1")))  # type: ignore[misc]
        for one in logins
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert results == [True] * 8 and service.count == 2
    assert {one.token() for one in logins} == {"access-2"}


def test_a_sign_in_that_is_over_says_what_to_do(service: Service) -> None:
    sign_in(service)
    session = Session(service.url)
    service.access = service.refresh = "revoked"
    error = session.call()["error"]
    session.call()
    assert len(service.asked("/token")) == 2  # a refresh token that is over is tried once
    assert error["data"][STATE] == "not_sent" and service.ran == 0
    assert "has ended" in error["message"]
    assert error["message"].endswith(f"stateguard login {service.url}")
    sign_in(service)  # while the relay runs
    assert "result" in session.call()


def test_no_sign_in_yet(service: Service, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UV", "/usr/bin/uv")
    session = Session(service.url)
    assert "wants a sign-in" in session.hello["error"]["message"]
    assert f"uvx --from sguard stateguard login {service.url}" in session.hello["error"]["message"]
    sign_in(service)
    assert "result" in session.request("initialize", {"protocolVersion": "2025-06-18"})


def test_a_permission_that_is_missing(service: Service) -> None:
    sign_in(service)
    service.short_of = "refunds read"
    error = Session(service.url).call()["error"]
    assert error["data"][STATE] == "not_sent"
    assert error["message"].endswith("--scope 'read write refunds'")
    service.short_of = None
    sign_in(service, scope="read write refunds")
    assert service.asked("/authorize")[-1]["scope"] == "read write refunds"


def test_a_token_in_the_headers_is_used_instead(service: Service) -> None:
    sign_in(service)
    session = Session(service.url, {"authorization": "Bearer mine"})
    assert "refused the token in its headers" in session.hello["error"]["message"]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"issuer": "https://honest.example"}, "speaks for https://honest.example"),
        ({"code_challenge_methods_supported": ["plain"]}, "PKCE"),
        ({"code_challenge_methods_supported": None}, "PKCE"),
        ({"token_endpoint": "http://203.0.113.9/token"}, "not https"),
        ({"authorization_endpoint": "file:///etc/passwd"}, "not a web address"),
        ({"registration_endpoint": None}, "--client-id ID --port"),
        ({"token_endpoint": None}, "does not say how to sign in"),
    ],
)
def test_a_service_that_cannot_be_trusted_or_used(
    service: Service, home: Path, change: dict[str, Any], why: str
) -> None:
    service.metadata.update(change)
    with pytest.raises(signin.SignInError, match=why):
        sign_in(service)
    assert service.asked("/authorize") == [] and not (home / ".stateguard").exists()


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        ({"iss": "https://evil.example"}, "another sign-in service"),
        ({"iss": ""}, "another sign-in service"),
        ({"iss": "https://evil.example", "error": "x"}, "another sign-in service"),
        ({"error": "access_denied", "code": ""}, "refused: access_denied"),
        ({"code": ""}, "without a code"),
        ({"code": "stolen"}, "no token: used\\[31m up"),
        ({"state": "guessed"}, "nobody signed in"),
    ],
)
def test_an_answer_that_is_not_right(
    service: Service, home: Path, answer: dict[str, str], why: str
) -> None:
    service.answer = answer
    with pytest.raises(signin.SignInError, match=why):
        sign_in(service, patience=1)
    assert not (home / ".stateguard").exists()


def test_a_token_for_another_server_is_not_asked_for(service: Service) -> None:
    assert service.resource is not None
    service.resource["resource"] = "https://bank.example/mcp"
    with pytest.raises(signin.SignInError, match="another address"):
        sign_in(service)


def test_a_server_elsewhere_cannot_point_to_this_machine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    far, here = "https://far.example/mcp", "http://127.0.0.1:9/x"
    with pytest.raises(signin.SignInError, match="points to this machine"):
        signin._resource(far, {"resource_metadata": here})
    with pytest.raises(signin.SignInError, match="points to this machine"):
        signin._service("http://127.0.0.1:9", far)
    found = {"issuer": "https://far.example", "authorization_endpoint": "https://far.example/a"}
    monkeypatch.setattr(signin, "_document", lambda _: {**found, "token_endpoint": here})
    with pytest.raises(signin.SignInError, match="points to this machine"):
        signin._service("https://far.example", far)
    request = urllib.request.Request("https://far.example/")
    with pytest.raises(signin.SignInError, match="points to this machine"):
        signin._CarefulRedirect().redirect_request(request, None, 302, "", {}, here)


def test_a_renewal_that_cannot_be_saved_still_counts(
    service: Service, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sign_in(service)
    login = signin.Login(service.url)

    def full(_: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(signin, "_save", full)
    assert login.renew("access-1") is True and login.token() == "access-2"
    assert "not saved: disk full" in capsys.readouterr().err


def test_servers_without_such_a_sign_in(service: Service) -> None:
    with pytest.raises(signin.SignInError, match="not https"):
        signin.login("http://203.0.113.9/mcp", say=print)
    with pytest.raises(signin.SignInError, match="HTTP 404"):
        signin.login(service.base + "/other", say=print)
    service.resource, service.metadata = None, {}
    with pytest.raises(signin.SignInError, match="wants a key"):
        sign_in(service)
    service.wants = False
    assert signin.login(service.url, say=print) is False


def test_an_app_of_the_persons_own(service: Service) -> None:
    del service.metadata["registration_endpoint"]
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    service.clients["me"] = {"redirect_uris": [f"http://localhost:{port}/callback"]}
    sign_in(service, client=("me", "s:1"), port=port)
    basic = "Basic " + base64.b64encode(b"me:s%3A1").decode()
    assert service.asked("/token")[0]["auth"] == basic
    service.metadata["token_endpoint_auth_methods_supported"] = ["client_secret_post"]
    sign_in(service, client=("me", "s:1"), port=port)
    assert service.asked("/token")[1]["client_secret"] == "s:1"


def test_a_port_another_program_listens_on(service: Service) -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        with pytest.raises(signin.SignInError, match="cannot be used here"):
            sign_in(service, port=taken.getsockname()[1])


def test_offline_access_is_asked_for_where_it_exists() -> None:
    offers = {"scopes_supported": ["openid", "offline_access"]}
    assert signin._scope("read", {}, offers) == "read offline_access"
    assert signin._scope(None, {"scopes_supported": ["a"]}, {}) == "a"
    assert signin._scope(None, {}, offers) == ""


def test_where_the_metadata_is_looked_for() -> None:
    assert signin._well_known("https://A.example/x/mcp", "n") == [
        "https://a.example/.well-known/n/x/mcp",
        "https://a.example/.well-known/n",
    ]
    assert signin._well_known("https://a.example/", "n") == ["https://a.example/.well-known/n"]
    assert signin._covers("https://a.example", "https://a.example/mcp")
    assert signin._covers("https://a.example/mcp/", "https://a.example/mcp")
    assert not signin._covers("https://a.example/mc", "https://a.example/mcp")
    assert not signin._covers("https://a.example.evil/mcp", "https://a.example/mcp")


def test_the_whole_way_from_the_command_line(
    service: Service, tmp_path: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "p" / ".mcp.json"
    config.parent.mkdir()
    before = {"mcpServers": {"shop": {"type": "http", "url": service.url}}}
    config.write_text(json.dumps(before))
    at = ["--dir", str(config.parent), "--json"]
    # A server on this machine needs no naming, so this one is guarded before anybody signs in.
    assert install.main("install", at) == 0
    assert install.main("uninstall", at) == 0
    assert json.loads(config.read_text()) == before
    capsys.readouterr()
    assert install.main("login", ["shop", *at, "--runner", "installed", "--wait", "10"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["signed_in"] is True and report["changed"] == [".mcp.json: shop"]
    assert "access-1" not in json.dumps(report)
    entry = json.loads(config.read_text())["mcpServers"]["shop"]
    assert entry["args"][-2:] == ["--", service.url]
    code, listed = install.main("tools", at), capsys.readouterr().out  # signed in
    assert code == 0 and '"refund"' in listed, listed
    assert install.main("logout", ["shop", *at]) == 0
    assert '"signed_out": true' in capsys.readouterr().out
    assert service.asked("/revoke")[0]["token"] == "refresh-1"
    assert list((home / ".stateguard" / "logins").glob("*.json")) == []
    assert install.main("logout", [service.url, *at]) == 0
    assert install.main("login", ["typo", *at]) == 2
    assert "no server named 'typo'" in capsys.readouterr().err


def test_a_renewal_in_a_real_relay(service: Service) -> None:
    """The bridge as the process the relay starts: the sign-in is found and renewed there too."""
    sign_in(service)
    service.access = "changed"
    params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
    with subprocess.Popen(
        [sys.executable, "-m", "stateguard", "guard", "--", service.url],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as relay:
        assert relay.stdin is not None and relay.stdout is not None
        hello = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params}
        relay.stdin.write(json.dumps(hello) + "\n")
        relay.stdin.flush()
        assert "result" in json.loads(relay.stdout.readline())
        relay.stdin.close()
        relay.wait(20)
    assert service.count == 2
    assert signin.Login(service.url).token() == "access-2"


def test_a_token_without_an_end_is_not_renewed_early(service: Service, home: Path) -> None:
    service.lifetime = None
    sign_in(service)
    assert json.loads(stored(home).read_text())["expires_at"] is None
    assert signin.Login(service.url).token() == "access-1" and service.count == 1
