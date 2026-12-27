"""
Signing in to an MCP server reached by URL: OAuth, as the MCP specification lays it out.

``stateguard login`` does it once, in the person's browser. The bridge (``stateguard.bridge``)
then sends the access token with every request, and renews it when it runs out. Standard library
only.

What it holds itself to (MCP authorization, revisions 2025-11-25 and 2026-07-28):

* The server says who signs people in (RFC 9728), and the token is asked for that server alone
  (RFC 8707). A document that names another server, or another issuer than it was fetched for, is
  not used.
* The code comes back to a listener on this machine, is good only with a secret that never left
  this process (PKCE, S256), and only with the ``state`` that was sent. A sign-in service that
  cannot do S256 is refused. ``iss`` is checked where it is sent (RFC 9207).
* Tokens go over https only (or stay on this machine), in the ``Authorization`` header, to the
  server's own address. Where they are kept: one file per server in ``~/.stateguard/logins``,
  readable by its owner only. They are never printed.

Renewing swaps the refresh token for a new one, so two relays must not do it at once: it is done
under a lock that all processes share, and whoever comes second finds the first one's result.
"""

from __future__ import annotations

import base64
import contextlib
import errno
import hashlib
import hmac
import http.client
import json
import os
import queue
import re
import secrets
import socket
import socketserver
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Callable, Iterator, Mapping
from email.message import Message
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import stateguard
from stateguard import bridge

__all__ = ["Login", "SignInError", "challenge", "forget", "is_stored", "login"]

TIMEOUT = 15.0
#: How long the person has to sign in.
PATIENCE = 300.0
#: An access token this close to its end is renewed before it is used.
EARLY = 60.0
_LIMIT = 1_000_000


class SignInError(Exception):
    """Why it did not work, for the person signing in."""


# -- HTTP ----------------------------------------------------------------------------------------


def _allowed(url: str) -> str:
    """*url*, if a secret may go there: https, or this machine."""
    if not url.isprintable() or " " in url or not bridge.is_url(url):
        raise SignInError(f"not a web address: {_plain(url)}")
    if not url.lower().startswith("https://") and not bridge.is_loopback(url):
        raise SignInError(f"it is not https, so a sign-in would not be private: {_plain(url)}")
    return url


def _public(url: str, server: str) -> str:
    """*url*, unless a server elsewhere uses it to reach into this machine."""
    if bridge.is_loopback(url) and not bridge.is_loopback(server):
        raise SignInError(f"its sign-in points to this machine ({_plain(url)}), so it is not used")
    return url


def _plain(text: object) -> str:
    """Text from a server, fit for a terminal."""
    return "".join(c for c in str(text) if c.isprintable())[:300]


class _CarefulRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Any:
        _public(_allowed(newurl), req.full_url)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _http(
    url: str, data: bytes | None = None, headers: Mapping[str, str] | None = None
) -> tuple[int, bytes, Message]:
    """(status, body, headers) of a GET, or of a POST of *data*. OSError: there was no answer."""
    handlers: list[Any] = [
        bridge._PlainHandler(),
        bridge._TlsHandler(),
        _CarefulRedirect() if data is None else bridge._NoRedirect(),
    ]
    if bridge.is_loopback(url):
        handlers.append(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        _allowed(url),
        data=data,
        headers={
            "User-Agent": f"stateguard/{stateguard.__version__}",
            "Accept": "application/json",
            **(headers or {}),
        },
    )
    try:
        with urllib.request.build_opener(*handlers).open(request, timeout=TIMEOUT) as answer:
            # A stream stays open: its status is all there is to wait for.
            streams = answer.headers.get_content_type() == "text/event-stream"
            return answer.status, b"" if streams else answer.read(_LIMIT), answer.headers
    except urllib.error.HTTPError as exc:
        with exc:
            return exc.code, exc.read(_LIMIT), exc.headers
    except (urllib.error.URLError, http.client.HTTPException) as exc:
        raise OSError(f"no answer from {urllib.parse.urlsplit(url).hostname}: {exc}") from exc


def _object(raw: bytes) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _document(url: str) -> dict[str, Any]:
    """The JSON object at *url*, or an empty one."""
    try:
        status, raw, _ = _http(url)
    except OSError:
        return {}
    return _object(raw) if status == 200 else {}


# -- finding out who signs people in -------------------------------------------------------------


def challenge(headers: Message | None) -> dict[str, str]:
    """The parameters of a 401's or 403's ``WWW-Authenticate``: resource_metadata, scope, error."""
    values = headers.get_all("WWW-Authenticate") if headers is not None else None
    found = re.findall(r'([A-Za-z_]+)=(?:"((?:[^"\\]|\\.)*)"|([^\s,"]+))', ", ".join(values or []))
    return {name.lower(): quoted or bare for name, quoted, bare in found}


def canonical(url: str) -> str:
    """The server's name in OAuth (RFC 8707): lower-case scheme and host, no fragment."""
    parts = urllib.parse.urlsplit(url)
    return parts._replace(
        scheme=parts.scheme.lower(), netloc=parts.netloc.lower(), fragment=""
    ).geturl()


def _origin(url: str) -> str:
    parts = urllib.parse.urlsplit(canonical(url))
    return f"{parts.scheme}://{parts.netloc}"


def _well_known(url: str, name: str) -> list[str]:
    path = urllib.parse.urlsplit(url).path.rstrip("/")
    place = f"{_origin(url)}/.well-known/{name}"
    return [place + path, place] if path else [place]


def _covers(resource: str, url: str) -> bool:
    """A token for *resource* is meant for *url*: the same server, and *url* is at or below it."""
    if not bridge.is_url(resource) or _origin(resource) != _origin(url):
        return False
    whole, part = (urllib.parse.urlsplit(u).path.rstrip("/") + "/" for u in (resource, url))
    return part.startswith(whole)


def _resource(url: str, asked: Mapping[str, str]) -> dict[str, Any] | None:
    """What the server says about its sign-in (RFC 9728), or None if it says nothing."""
    places = [_public(p, url) for p in [asked.get("resource_metadata")] if p]
    for place in [*places, *_well_known(url, "oauth-protected-resource")]:
        found = _document(place)
        issuers = found.get("authorization_servers")
        if not isinstance(issuers, list) or not issuers or not isinstance(issuers[0], str):
            continue
        if not _covers(str(found.get("resource")), url):
            raise SignInError(
                f"its sign-in is for another address ({_plain(found.get('resource'))}), so a "
                "token for it must not be sent here"
            )
        return found
    return None


def _service(issuer: str, url: str) -> dict[str, Any]:
    """The metadata of the service that signs people in to *url* (RFC 8414, or OpenID Connect)."""
    _public(_allowed(issuer), url)
    places = _well_known(issuer, "oauth-authorization-server")[:1]
    places += _well_known(issuer, "openid-configuration")[:1]
    if urllib.parse.urlsplit(issuer).path.rstrip("/"):
        places.append(issuer.rstrip("/") + "/.well-known/openid-configuration")
    for place in places:
        found = _document(place)
        if not found.get("token_endpoint"):
            continue
        if found.get("issuer") != issuer:
            raise SignInError(
                f"{_plain(place)} speaks for {_plain(found.get('issuer'))}, not for "
                f"{_plain(issuer)}, so it is not used"
            )
        for name in ("authorization", "token", "registration", "revocation"):
            if found.get(f"{name}_endpoint") or name == "authorization":
                _public(_allowed(str(found.get(f"{name}_endpoint"))), url)
        methods = found.get("code_challenge_methods_supported")
        if not isinstance(methods, list) or "S256" not in methods:
            raise SignInError(f"{_plain(issuer)} does not offer PKCE with S256, which MCP requires")
        return found
    raise SignInError(
        f"{_plain(issuer)} does not say how to sign in (no OAuth metadata there). If the server "
        "also takes a key or a token, put that in its 'headers' in the config"
    )


# -- the browser's part --------------------------------------------------------------------------


class _Callback(BaseHTTPRequestHandler):
    server: _Listener

    def log_message(self, *_: Any) -> None:
        pass

    def do_GET(self) -> None:
        parts = urllib.parse.urlsplit(self.path)
        given = dict(urllib.parse.parse_qsl(parts.query))
        expected = self.server.state.encode()
        if parts.path != "/callback":
            status, text = 404, "Nothing here."
        elif not hmac.compare_digest(given.get("state", "").encode(), expected):
            status, text = 400, "This is not the sign-in StateGuard is waiting for."
        else:
            status, text = 200, "StateGuard has the answer. Close this tab and go back to it."
            self.server.answers.put(given)
        body = f"<!doctype html><title>StateGuard</title><p>{text}</p>".encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)


class _Listener(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # there it would let another program take the port

    def __init__(self, address: str, port: int, state: str, answers: queue.Queue[Any]) -> None:
        self.address_family = socket.AF_INET6 if ":" in address else socket.AF_INET
        self.state, self.answers = state, answers
        super().__init__((address, port), _Callback)

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)  # HTTPServer's own also asks the DNS
        self.server_name, self.server_port = "localhost", self.server_address[1]


@contextlib.contextmanager
def _listening(port: int, state: str) -> Iterator[tuple[int, queue.Queue[dict[str, str]]]]:
    """Listeners for ``http://localhost:<port>/callback``, on both addresses that can mean."""
    answers: queue.Queue[dict[str, str]] = queue.Queue()
    open_now: list[HTTPServer] = []
    for _ in range(10):
        try:
            open_now = [_Listener("127.0.0.1", port, state, answers)]
        except OSError as exc:
            raise SignInError(f"port {port} cannot be used here: {exc}") from None
        try:
            open_now.append(_Listener("::1", open_now[0].server_port, state, answers))
        except OSError as exc:  # else: no IPv6 on this machine
            if exc.errno == errno.EADDRINUSE:  # another program there would get the code
                open_now.pop().server_close()
                continue
        break
    if not open_now:
        raise SignInError("no free port on this machine for the answer")
    for server in open_now:
        threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True).start()
    try:
        yield open_now[0].server_port, answers
    finally:
        for server in open_now:
            server.shutdown()
            server.server_close()


def _can_open_a_browser() -> bool:
    """Not on a Linux machine without a screen, where a text browser would take the terminal."""
    names = ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER", "WSL_DISTRO_NAME")
    return not sys.platform.startswith("linux") or any(os.environ.get(n) for n in names)


# -- signing in ----------------------------------------------------------------------------------


def _hello(url: str, headers: Mapping[str, str]) -> tuple[int, dict[str, str]]:
    """(status, challenge) for an ``initialize``: does the server let these headers in?"""
    params = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "stateguard", "version": stateguard.__version__},
    }
    message = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": params}
    accept = "application/json, text/event-stream"
    status, _, answered = _http(
        url,
        json.dumps(message).encode(),
        {"Content-Type": "application/json", "Accept": accept, **headers},
    )
    return status, challenge(answered)


def _client(
    service: Mapping[str, Any], redirect: str, scope: str | None, own: tuple[str, str | None] | None
) -> dict[str, Any]:
    """Who this program is to the sign-in service: a client id, and how it proves it."""
    offered = service.get("token_endpoint_auth_methods_supported")
    methods = offered if isinstance(offered, list) else ["none"]
    known = [m for m in ("none", "client_secret_post", "client_secret_basic") if m in methods]
    if own is not None:
        name, secret = own
        proof = [m for m in known if m != "none"] or ["client_secret_basic"]
        return {
            "client_id": name,
            "client_secret": secret,
            "client_auth": proof[0] if secret else "none",
        }
    place = service.get("registration_endpoint")
    if not isinstance(place, str):
        raise SignInError(
            f"{_plain(service['issuer'])} does not let programs register themselves. Create an "
            f"OAuth app there with the redirect address {redirect}, then run this again with "
            f"--client-id ID --port {urllib.parse.urlsplit(redirect).port} (and its secret, if it "
            "has one, in the environment variable STATEGUARD_CLIENT_SECRET)"
        )
    asked: dict[str, Any] = {
        "client_name": "StateGuard",
        "client_uri": "https://github.com/dood1ebyte/stateguard",
        "redirect_uris": [redirect],
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": known[0] if known else "none",
        "application_type": "native",
    }
    if scope:
        asked["scope"] = scope
    status, raw, _ = _http(place, json.dumps(asked).encode(), {"Content-Type": "application/json"})
    given = _object(raw)
    if status not in (200, 201) or not isinstance(given.get("client_id"), str):
        why = _plain(given.get("error_description") or given.get("error") or f"HTTP {status}")
        raise SignInError(f"{_plain(service['issuer'])} did not register StateGuard: {why}")
    secret = given.get("client_secret")
    how = given.get("token_endpoint_auth_method") or asked["token_endpoint_auth_method"]
    return {
        "client_id": given["client_id"],
        "client_secret": secret if isinstance(secret, str) else None,
        "client_auth": how if isinstance(secret, str) else "none",
    }


def _token(record: Mapping[str, Any], form: dict[str, str]) -> tuple[int, dict[str, Any]]:
    """One request to the token endpoint, as the client in *record*."""
    form = {**form, "resource": record["resource"]}
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    name, secret = record["client_id"], record.get("client_secret")
    if secret and record.get("client_auth") == "client_secret_basic":
        pair = ":".join(urllib.parse.quote(part, safe="") for part in (name, secret))
        headers["Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode()
    else:
        form["client_id"] = name
        if secret:
            form["client_secret"] = secret
    status, raw, _ = _http(record["token_endpoint"], urllib.parse.urlencode(form).encode(), headers)
    return status, _object(raw)


def _with_tokens(record: Mapping[str, Any], given: Mapping[str, Any]) -> dict[str, Any] | None:
    """*record* with the tokens of an answer in it, or None if it holds none that can be used."""
    token, kind = given.get("access_token"), given.get("token_type", "bearer")
    if not isinstance(token, str) or not token.isascii() or not token.isprintable():
        return None
    if str(kind).lower() != "bearer":
        return None
    out = {**record, "access_token": token, "expires_at": None}
    lifetime = given.get("expires_in")
    with contextlib.suppress(TypeError, ValueError):
        out["expires_at"] = time.time() + float(lifetime)  # type: ignore[arg-type]
    if isinstance(given.get("refresh_token"), str):
        out["refresh_token"] = given["refresh_token"]
    if isinstance(given.get("scope"), str):
        out["scope"] = given["scope"]
    return out


def _check_answer(answer: Mapping[str, str], service: Mapping[str, Any]) -> str:
    """The code in the browser's answer. Nothing in it is believed before ``iss`` is right."""
    issuer = answer.get("iss")
    promised = service.get("authorization_response_iss_parameter_supported") is True
    if (issuer is not None or promised) and issuer != service["issuer"]:
        raise SignInError("the answer came from another sign-in service, so it is not used")
    if "error" in answer:
        why = answer.get("error_description") or answer["error"]
        raise SignInError(f"the sign-in was refused: {_plain(why)}")
    if not answer.get("code"):
        raise SignInError("the sign-in came back without a code")
    return answer["code"]


def _scope(asked: str | None, resource: Mapping[str, Any], service: Mapping[str, Any]) -> str:
    """What to ask permission for: what was named, else everything the server lists."""
    listed = resource.get("scopes_supported")
    scope = asked or " ".join(s for s in (listed if isinstance(listed, list) else []) if s)
    offered = service.get("scopes_supported")
    if scope and "offline_access" in (offered if isinstance(offered, list) else []):
        # Without it some services give no refresh token, and the sign-in ends within the hour.
        scope = " ".join(dict.fromkeys([*scope.split(), "offline_access"]))
    return scope


def login(
    url: str,
    *,
    say: Callable[[str], None],
    scope: str | None = None,
    client: tuple[str, str | None] | None = None,
    port: int = 0,
    browser: bool = True,
    patience: float = PATIENCE,
) -> bool:
    """Sign in to the server at *url* and keep the result. False: it wants no sign-in."""
    _allowed(url)
    status, asked = _hello(url, {})
    if status not in (401, 403) and not 200 <= status < 300:
        raise SignInError(f"the server answered HTTP {status}; is the address right?")
    resource = _resource(url, asked)
    if resource is None:
        if status not in (401, 403):
            return False
        resource = {"resource": canonical(url), "authorization_servers": [_origin(url)]}
        if not _document(_well_known(_origin(url), "oauth-authorization-server")[0]):
            raise SignInError(
                "the server wants a key or a token and offers no sign-in. Put the key in its "
                "'headers' in the config, and run 'stateguard install'"
            )
    service = _service(resource["authorization_servers"][0], url)
    wanted = _scope(scope or asked.get("scope"), resource, service)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    with _listening(port, state) as (port, answers):
        redirect = f"http://localhost:{port}/callback"
        record: dict[str, Any] = {
            "url": canonical(url),
            "resource": resource["resource"],
            "issuer": service["issuer"],
            "token_endpoint": service["token_endpoint"],
            "revocation_endpoint": service.get("revocation_endpoint"),
            "scope": wanted,
            **_client(service, redirect, wanted, client),
        }
        digest = hashlib.sha256(verifier.encode()).digest()
        query = {
            "response_type": "code",
            "client_id": record["client_id"],
            "redirect_uri": redirect,
            "state": state,
            "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
            "code_challenge_method": "S256",
            "resource": record["resource"],
            **({"scope": wanted} if wanted else {}),
            **({"prompt": "consent"} if "offline_access" in wanted.split() else {}),
        }
        page = service["authorization_endpoint"]
        page += ("&" if urllib.parse.urlsplit(page).query else "?") + urllib.parse.urlencode(query)
        opened = browser and _can_open_a_browser() and webbrowser.open(page)
        host, where = (_plain(urllib.parse.urlsplit(u).hostname) for u in (url, page))
        say(
            f"Sign in to {host} "
            + (f"in your browser, at {where}. If it did not open:" if opened else "on this page:")
            + f"\n{page}"
        )
        say(f"Waiting up to {patience / 60:g} minutes for the sign-in...")
        try:
            answer = answers.get(timeout=patience)
        except queue.Empty:
            raise SignInError("nobody signed in, so nothing changed") from None
        code = _check_answer(answer, service)
        status, given = _token(
            record,
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect,
                "code_verifier": verifier,
            },
        )
    whole = _with_tokens(record, given) if status == 200 else None
    if whole is None:
        why = _plain(given.get("error_description") or given.get("error") or f"HTTP {status}")
        raise SignInError(f"{_plain(service['issuer'])} gave no token: {why}")
    status, _ = _hello(url, {"Authorization": f"Bearer {whole['access_token']}"})
    if status in (401, 403):
        raise SignInError(f"signed in, but the server still refuses it (HTTP {status})")
    with _alone(url):
        _save(whole)
    return True


# -- the stored sign-in --------------------------------------------------------------------------


def _file(url: str) -> Path:
    name = hashlib.sha256(canonical(url).encode()).hexdigest()[:32]
    return Path.home() / ".stateguard" / "logins" / f"{name}.json"


def _read(url: str) -> dict[str, Any] | None:
    try:
        record = _object(_file(url).read_bytes())
    except (OSError, RuntimeError):
        return None
    usable = record.get("url") == canonical(url) and isinstance(record.get("access_token"), str)
    return record if usable else None


def _save(record: Mapping[str, Any]) -> None:
    path = _file(record["url"])
    handle, temporary = tempfile.mkstemp(dir=path.parent)  # mode 0600 from the start
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump(record, out)
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def is_stored(url: str) -> bool:
    return _read(url) is not None


def forget(url: str) -> bool:
    """Delete the sign-in for *url*, and tell the service (best effort). False: there was none."""
    if not _file(url).exists():
        return False
    with _alone(url):  # not while a relay renews it, which would bring it back
        record = _read(url)
        _file(url).unlink(missing_ok=True)
    if record is None:
        return False
    place = record.get("revocation_endpoint")
    token = record.get("refresh_token") or record["access_token"]
    if isinstance(place, str):
        with contextlib.suppress(OSError, SignInError):
            _token({**record, "token_endpoint": place}, {"token": token})
    return True


@contextlib.contextmanager
def _alone(url: str) -> Iterator[None]:
    """One process at a time. SQLite's write lock works everywhere, and ends with its owner."""
    path = _file(url).with_suffix(".lock")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    connection = sqlite3.connect(path, timeout=2 * TIMEOUT, isolation_level=None)
    try:
        connection.execute("BEGIN IMMEDIATE")
        yield
    finally:
        connection.close()


class Login:
    """The stored sign-in for one URL, kept valid. For any number of threads and processes."""

    def __init__(self, url: str) -> None:
        self.url = url
        self._lock = threading.Lock()
        self._record = _read(url)
        self._early = 0.0  # when renewing ahead of time was last tried

    @property
    def held(self) -> bool:
        return self._record is not None

    @property
    def scope(self) -> str:
        return str((self._record or {}).get("scope") or "")

    def token(self) -> str | None:
        """The access token to send now; None when nobody signed in here."""
        record = self._record
        if record is None:
            return None
        ends, now = record.get("expires_at"), time.time()
        if isinstance(ends, int | float) and now > ends - EARLY and now > self._early + EARLY / 2:
            self._early = now
            self.renew(record["access_token"])
        return str((self._record or record)["access_token"])

    def renew(self, refused: str | None) -> bool:
        """Get past *refused*, a token that is over: True if there is another one to try."""
        with self._lock:
            if self._record is not None and self._record["access_token"] != refused:
                return True  # another thread was here first
            if _read(self.url) is None:
                return False
            try:
                with _alone(self.url):
                    return self._renew(refused)
            except (OSError, sqlite3.Error, SignInError) as exc:
                print(f"stateguard: the sign-in was not renewed: {exc}", file=sys.stderr)
                return False

    def _renew(self, refused: str | None) -> bool:
        record = _read(self.url)
        if record is None:
            return False
        if record["access_token"] != refused:  # another relay renewed it, or a new sign-in
            self._record = record
            return True
        refresh = record.get("refresh_token")
        if not isinstance(refresh, str):
            return False
        status, given = _token(record, {"grant_type": "refresh_token", "refresh_token": refresh})
        renewed = _with_tokens(record, given) if status == 200 else None
        if renewed is None:
            if given.get("error") == "invalid_grant":  # over for good: do not ask again
                _save({k: v for k, v in record.items() if k != "refresh_token"})
            return False
        self._record = renewed
        try:
            _save(renewed)
        except OSError as exc:  # good for this relay; the next one has to sign in again
            print(f"stateguard: the renewed sign-in was not saved: {exc}", file=sys.stderr)
        return True
