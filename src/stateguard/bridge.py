"""
An MCP server reached by URL, as a process that speaks stdio (``stateguard guard -- https://...``).

The relay starts this as its server, so a remote server gets everything a local one does. Each
JSON-RPC line on stdin is one POST to the URL (MCP Streamable HTTP); every message that comes
back is a line on stdout. Standard library only.

What makes it more than a pipe is that it says **what is known about a request that got no
answer**, in the error's ``data["io.stateguard/executionState"]``:

* ``not_sent``: it certainly did not run. The connection was never made, or the server turned the
  request away at the door (sign-in needed, too many requests, a redirect to another place).
* ``unknown``: it was sent, and then the connection broke, the answer never came, or a gateway
  answered for the server (5xx). It may have run. The relay treats it like any lost answer: a
  read is sent again, a write is not, and an identical write is held.

Request headers (a token, usually) come from the environment variable ``STATEGUARD_HEADERS``, one
``Name: value`` per line, so they are not in the command line, which other users can read. They
are sent to the URL's own host only: a redirect elsewhere is refused. Without an ``Authorization``
among them, the sign-in that ``stateguard login`` stored for the URL is used, and renewed when it
runs out.

A server's ``server/discover`` is answered "unknown method" here, so the client uses the session
handshake (``initialize``), which is the form of the protocol this speaks. Servers that offer only
the old HTTP+SSE transport, or only the stateless 2026-07-28 form, are not supported.
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import json
import os
import re
import shutil
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator, Mapping
from typing import IO, Any, Protocol

import stateguard

__all__ = [
    "HEADERS_VARIABLE",
    "command_for",
    "expand",
    "has_authorization",
    "how_to_run",
    "is_loopback",
    "is_url",
    "main",
]

HEADERS_VARIABLE = "STATEGUARD_HEADERS"
#: The same key the relay uses in its own answers.
STATE_KEY = "io.stateguard/executionState"

CONNECT_TIMEOUT = 15.0
#: Silence on an open answer after which it counts as lost (the MCP SDKs' own default).
READ_TIMEOUT = 300.0
#: How long calls still running get when the client closes.
CLOSING_TIMEOUT = 5.0
#: Refused before the server acted on it, by HTTP's own meaning of these codes.
TURNED_AWAY = frozenset({401, 402, 403, 404, 405, 406, 407, 411, 413, 414, 415, 421, 426, 429, 431})
MAX_RESUMES = 5

_VARIABLE = re.compile(r"\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def is_url(text: str) -> bool:
    return text.lower().startswith(("http://", "https://"))


def is_loopback(url: str) -> bool:
    try:
        host = urllib.parse.urlsplit(url).hostname or ""
    except ValueError:
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return True
    with contextlib.suppress(ValueError):
        return ipaddress.ip_address(host).is_loopback
    return False


def command_for(command: list[str]) -> list[str]:
    """*command*, or, when it is one URL, the command that bridges to it."""
    if len(command) == 1 and is_url(command[0]):
        # -P: this runs in the project's directory, whose files must not shadow the library's.
        return [sys.executable, "-P", "-m", "stateguard.bridge", command[0]]
    return command


def startable(command: list[str], path: str | None = None) -> list[str]:
    """*command* with a program that a plain process start finds on this system.

    On Windows a client finds ``npx.cmd`` for a bare ``npx``; a process start does not.
    """
    if os.name == "nt" and command:
        return [shutil.which(command[0], path=path) or command[0], *command[1:]]
    return command


def expand(text: str, environ: Mapping[str, str]) -> str:
    """``${NAME}``, ``${NAME:-default}`` and ``${env:NAME}``, as the MCP clients expand them."""

    def value(match: re.Match[str]) -> str:
        found = environ.get(match[1])
        return found if found is not None else match[2] if match[2] is not None else match[0]

    return _VARIABLE.sub(value, text)


def headers_from(text: str) -> dict[str, str]:
    out = {}
    for line in text.splitlines():
        name, colon, value = line.partition(":")
        if colon and name.strip():
            out[name.strip()] = expand(value.strip(), os.environ)
    return out


def has_authorization(headers: Mapping[str, Any]) -> bool:
    return any(name.lower() == "authorization" for name in headers)


def how_to_run() -> str:
    """What starts ``stateguard`` for the person reading a message from it."""
    # uv names itself to what it starts; there, 'stateguard' is not a command of the person's own.
    return "uvx --from sguard stateguard" if os.environ.get("UV") else "stateguard"


# -- HTTP ----------------------------------------------------------------------------------------


class NotConnectedError(OSError):
    """The connection was never made, so nothing was sent."""


class _Plain(http.client.HTTPConnection):
    def connect(self) -> None:
        _connect(self, super().connect)


class _Tls(http.client.HTTPSConnection):
    def connect(self) -> None:
        _connect(self, super().connect)


def _connect(connection: http.client.HTTPConnection, connect: Any) -> None:
    wanted, connection.timeout = connection.timeout, CONNECT_TIMEOUT
    try:
        connect()
    except OSError as exc:  # includes TLS failures and a proxy that refuses the tunnel
        raise NotConnectedError(str(exc) or type(exc).__name__) from exc
    connection.sock.settimeout(wanted)
    with contextlib.suppress(OSError):
        connection.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)


class _PlainHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_Plain, req)


class _TlsHandler(urllib.request.HTTPSHandler):
    def __init__(self) -> None:
        self._tls = ssl.create_default_context()
        if sys.platform == "darwin" and not self._tls.cert_store_stats()["x509_ca"]:
            with contextlib.suppress(OSError):  # a Python that came without certificates
                self._tls.load_verify_locations("/etc/ssl/cert.pem")
        super().__init__(context=self._tls)

    def https_open(self, req: urllib.request.Request) -> http.client.HTTPResponse:
        return self.do_open(_Tls, req, context=self._tls)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any) -> None:
        return None  # the 3xx itself is raised as an HTTPError


def _moved_here(old: str, new: str) -> bool:
    """A redirect that stays on the same server (a trailing slash, or http to https)."""
    a, b = urllib.parse.urlsplit(old), urllib.parse.urlsplit(new)
    if a.hostname != b.hostname:
        return False
    if a.scheme == b.scheme:
        return a.port == b.port
    return (a.scheme, b.scheme) == ("http", "https") and a.port is None and b.port is None


def events(stream: IO[bytes]) -> Iterator[tuple[str | None, bytes]]:
    """(event id, data) for each server-sent event; data may be empty (a priming event)."""
    data: list[bytes] = []
    identifier: str | None = None
    for raw in stream:
        line = raw.rstrip(b"\r\n")
        if not line:
            if data or identifier is not None:
                yield identifier, b"\n".join(data)
            data, identifier = [], None
            continue
        name, _, value = line.partition(b":")
        value = value.removeprefix(b" ")
        if name == b"data":
            data.append(value)
        elif name == b"id":
            identifier = value.decode("utf-8", "replace")


# -- the bridge ------------------------------------------------------------------------------------


class SignIn(Protocol):
    """A stored sign-in (``stateguard.signin.Login``)."""

    @property
    def held(self) -> bool: ...
    @property
    def scope(self) -> str: ...
    def token(self) -> str | None: ...
    def renew(self, refused: str | None) -> bool: ...


class SessionGoneError(Exception):
    """404 for a session the server had given out: it has forgotten it."""


class Bridge:
    def __init__(
        self, url: str, headers: dict[str, str], out: IO[bytes], login: SignIn | None = None
    ) -> None:
        self.url = self.named = url
        self.headers = headers
        self.login = None if has_authorization(headers) else login
        self.session: str | None = None
        self.version: str | None = None
        self._out = out
        self._write = threading.Lock()
        self._renew = threading.Lock()
        self._initialize: dict[str, Any] | None = None
        self._running: set[threading.Thread] = set()
        handlers: list[Any] = [_PlainHandler(), _TlsHandler(), _NoRedirect()]
        if is_loopback(url):
            handlers.append(urllib.request.ProxyHandler({}))
        self._opener = urllib.request.build_opener(*handlers)

    # -- one HTTP request --

    def _open(
        self, method: str, body: bytes | None, *, timeout: float, last_event: str | None = None
    ) -> Any:
        """The open response; HTTPError, NotConnectedError, or (sent) OSError/HTTPException."""
        renewed = False
        for _ in range(4):
            token = self.login.token() if self.login is not None else None
            headers = {
                "User-Agent": f"stateguard/{stateguard.__version__}",
                **self.headers,
                "Accept": "text/event-stream"
                if method == "GET"
                else "application/json, text/event-stream",
            }
            if body is not None:
                headers["Content-Type"] = "application/json"
            if self.session is not None:
                headers["Mcp-Session-Id"] = self.session
            if token is not None:
                headers["Authorization"] = f"Bearer {token}"
            if self.version is not None:
                headers["MCP-Protocol-Version"] = self.version
            if last_event is not None:
                headers["Last-Event-ID"] = last_event
            request = urllib.request.Request(self.url, data=body, headers=headers, method=method)
            try:
                return self._opener.open(request, timeout=timeout)
            except urllib.error.HTTPError as exc:
                if exc.code == 401 and self.login is not None and not renewed:
                    # Turned away before it did anything, so it can go again with a new token.
                    renewed = True
                    if self.login.renew(token):
                        exc.close()
                        continue
                place = exc.headers.get("Location")
                if exc.code not in (307, 308) or not place:
                    raise
                target = urllib.parse.urljoin(self.url, place)
                exc.close()
                if not _moved_here(self.url, target):
                    host = urllib.parse.urlsplit(target).hostname
                    raise NotConnectedError(f"it redirects to another server ({host})") from None
                self.url = target
            except urllib.error.URLError as exc:
                if isinstance(exc.reason, OSError):
                    raise exc.reason from exc
                raise NotConnectedError(str(exc.reason)) from exc
        raise NotConnectedError("it redirects in a circle")

    # -- to the relay --

    def _emit(self, raw: bytes) -> None:
        # A line break in JSON text is white space: inside a string it is written \n.
        line = raw.replace(b"\r", b" ").replace(b"\n", b" ").strip()
        with self._write:
            self._out.write(line + b"\n")
            self._out.flush()

    def _fail(self, identifier: Any, state: str | None, message: str) -> None:
        error: dict[str, Any] = {"code": -32000, "message": message}
        if state is not None:
            error["data"] = {STATE_KEY: state}
        self._emit(json.dumps({"jsonrpc": "2.0", "id": identifier, "error": error}).encode())

    def _pass_on(self, raw: bytes, identifier: Any) -> bool:
        """Forward what a body or an event holds; True if the answer to *identifier* was in it."""
        if not raw.strip():
            return False
        try:
            parsed = json.loads(raw)
        except ValueError:
            return False
        if isinstance(parsed, list):  # a batch (protocol 2025-03-26)
            return any([self._pass_on(json.dumps(one).encode(), identifier) for one in parsed])
        if not isinstance(parsed, dict):
            return False
        answer = "method" not in parsed and parsed.get("id") == identifier
        if answer and self.version is None and isinstance(parsed.get("result"), dict):
            # Before the client sees it: every later request must name the agreed version.
            agreed = parsed["result"].get("protocolVersion")
            self.version = agreed if isinstance(agreed, str) else None
        self._emit(raw)
        return answer

    # -- requests --

    def _ask(self, message: dict[str, Any], body: bytes) -> None:
        """POST one request and forward its answer."""
        identifier = message["id"]
        with self._open("POST", body, timeout=READ_TIMEOUT) as response:
            headers = {k.lower(): v for k, v in response.headers.items()}
            if message["method"] == "initialize":
                self.session = headers.get("mcp-session-id")
                self._initialize = message
            if not headers.get("content-type", "").lower().startswith("text/event-stream"):
                if not self._pass_on(response.read(), identifier):
                    self._fail(
                        identifier, "unknown", f"the server's answer (HTTP {response.status}) was "
                        "not an MCP message"
                    )  # fmt: skip
                return
            last = None
            try:
                for event, data in events(response):
                    last = event if event is not None else last
                    if self._pass_on(data, identifier):
                        return
            except (OSError, http.client.HTTPException):
                if last is None:
                    raise
        self._resume(identifier, last)

    def _resume(self, identifier: Any, last: str | None) -> None:
        """The stream ended without the answer: read on from the last event, if it had one."""
        for attempt in range(MAX_RESUMES if last is not None else 0):
            time.sleep(min(1.0 * attempt, 3.0))
            try:
                with self._open("GET", None, timeout=READ_TIMEOUT, last_event=last) as response:
                    for event, data in events(response):
                        last = event if event is not None else last
                        if self._pass_on(data, identifier):
                            return
            except urllib.error.HTTPError as exc:
                exc.close()
                break  # it does not offer that
            except (OSError, http.client.HTTPException):
                continue
        self._fail(identifier, "unknown", "the connection closed before the answer came")

    def request(self, message: dict[str, Any], body: bytes) -> None:
        identifier = message["id"]
        try:
            self._request(message, body)
        except NotConnectedError as exc:
            self._fail(identifier, "not_sent", f"not sent: the server was not reached: {exc}")
        except SessionGoneError:
            self._fail(identifier, "not_sent", "not sent: the server ended the session")
        except (OSError, http.client.HTTPException) as exc:
            what = str(exc) or type(exc).__name__
            self._fail(identifier, "unknown", f"the connection was lost: {what}")

    def _request(self, message: dict[str, Any], body: bytes) -> None:
        session = self.session
        try:
            self._ask(message, body)
        except urllib.error.HTTPError as exc:
            if exc.code == 404 and session is not None and message["method"] != "initialize":
                exc.close()
                self._start_over(session)
                try:
                    self._ask(message, body)  # the server never took the first one
                except urllib.error.HTTPError as again:
                    self._refused(message["id"], again)
                return
            self._refused(message["id"], exc)

    def _refused(self, identifier: Any, exc: urllib.error.HTTPError) -> None:
        with exc:
            try:
                text = exc.read(1_000_000)
            except (OSError, http.client.HTTPException):
                text = b""
        needed = self._sign_in_needed(exc)
        if needed is not None:
            self._fail(identifier, "not_sent", f"not sent: {needed}")
            return
        with contextlib.suppress(ValueError):
            parsed = json.loads(text)
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                state = "not_sent" if exc.code in TURNED_AWAY else None
                error = parsed["error"]
                if state is not None:
                    data = error.get("data")
                    error = {**error, "data": {**(data if isinstance(data, dict) else {}),
                                               STATE_KEY: state}}  # fmt: skip
                self._emit(
                    json.dumps({"jsonrpc": "2.0", "id": identifier, "error": error}).encode()
                )
                return
        why = f"the server answered HTTP {exc.code} {exc.reason}"
        if exc.code in TURNED_AWAY or 300 <= exc.code < 400:
            self._fail(identifier, "not_sent", f"not sent: {why}")
        elif exc.code >= 500 or exc.code == 408:
            self._fail(identifier, "unknown", why)
        else:
            self._fail(identifier, None, why)

    def _sign_in_needed(self, exc: urllib.error.HTTPError) -> str | None:
        """What the person has to do before the server lets this in, if that is the trouble."""
        from stateguard import signin  # noqa: PLC0415 -- it imports this module

        if exc.code == 401 and has_authorization(self.headers):
            return "the server refused the token in its headers (HTTP 401)"
        command = f"{how_to_run()} login {self.named}"
        if exc.code == 401:
            over = self.login is not None and self.login.held
            what = "the sign-in has ended" if over else "the server wants a sign-in"
            return f"{what} (HTTP 401). Ask the user to run: {command}"
        asked = signin.challenge(exc.headers)
        if exc.code == 403 and asked.get("error") == "insufficient_scope" and self.login:
            wanted = [*self.login.scope.split(), *asked.get("scope", "").split()]
            scope = " ".join(dict.fromkeys(s for s in wanted if s.isprintable() and "'" not in s))
            return (
                "the sign-in does not allow this (HTTP 403). Ask the user whether it should, and "
                f"then to run: {command} --scope '{scope}'"
            )
        return None

    def _start_over(self, gone: str) -> None:
        """A new session in place of *gone*, once however many calls found it gone."""
        with self._renew:
            if self.session != gone:
                return
            if self._initialize is None:
                raise SessionGoneError
            self.session = None
            hello = {**self._initialize, "id": "stateguard-bridge"}
            try:
                with self._open(
                    "POST", json.dumps(hello).encode(), timeout=CONNECT_TIMEOUT
                ) as response:
                    self.session = response.headers.get("Mcp-Session-Id")
                    if response.headers.get("Content-Type", "").startswith("text/event-stream"):
                        next((d for _, d in events(response) if d), None)
                    else:
                        response.read()
                self.notify(b'{"jsonrpc":"2.0","method":"notifications/initialized"}')
            except (OSError, http.client.HTTPException) as exc:
                self.session = gone  # the next call tries again
                raise SessionGoneError from exc
        self._listen_soon()

    def notify(self, body: bytes) -> None:
        """A notification, or the client's answer to a server's request: nothing comes back."""
        try:
            with self._open("POST", body, timeout=CONNECT_TIMEOUT) as response:
                response.read()
        except urllib.error.HTTPError as exc:
            exc.close()
        except (OSError, http.client.HTTPException) as exc:
            print(f"stateguard bridge: a notification was lost: {exc}", file=sys.stderr)

    # -- what the server sends on its own --

    def _listen_soon(self) -> None:
        threading.Thread(target=self._listen, args=(self.session,), daemon=True).start()

    def _listen(self, session: str | None) -> None:
        wait = 1.0
        while self.session == session:
            began = time.monotonic()
            try:
                with self._open("GET", None, timeout=READ_TIMEOUT) as response:
                    for _, data in events(response):
                        self._pass_on(data, None)
            except urllib.error.HTTPError as exc:
                exc.close()
                return  # no such stream here (405), or not for us
            except (OSError, http.client.HTTPException):
                pass
            wait = 1.0 if time.monotonic() - began > 60 else min(wait * 2, 60.0)
            time.sleep(wait)

    # -- the client's side --

    def _spawn(self, target: Any, *args: Any) -> None:
        def run() -> None:
            try:
                target(*args)
            finally:
                self._running.discard(threading.current_thread())

        thread = threading.Thread(target=run, daemon=True)
        self._running.add(thread)
        thread.start()

    def line(self, raw: bytes) -> None:
        try:
            message = json.loads(raw)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        method, asks = message.get("method"), "id" in message
        if method == "server/discover" and asks:
            error = {"code": -32601, "message": "Method not found"}
            self._emit(json.dumps({"jsonrpc": "2.0", "id": message["id"], "error": error}).encode())
        elif method is not None and asks:
            if method == "initialize":
                self.session = self.version = None
            self._spawn(self.request, message, raw)
        elif method == "notifications/initialized":
            self.notify(raw)  # in order: the server may refuse a request that overtakes it
            self._listen_soon()
        else:
            self._spawn(self.notify, raw)

    def close(self) -> None:
        deadline = time.monotonic() + CLOSING_TIMEOUT
        for thread in list(self._running):
            thread.join(max(0.0, deadline - time.monotonic()))
        if self.session is not None:
            with (
                contextlib.suppress(OSError, http.client.HTTPException),
                self._open("DELETE", None, timeout=3.0),
            ):
                pass


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not is_url(args[0]):
        print("usage: python -m stateguard.bridge URL", file=sys.stderr)
        return 2
    from stateguard import signin  # noqa: PLC0415 -- it imports this module

    headers = headers_from(os.environ.get(HEADERS_VARIABLE, ""))
    url = expand(args[0], os.environ)
    bridge = Bridge(url, headers, sys.stdout.buffer, signin.Login(url))
    try:
        for raw in sys.stdin.buffer:
            bridge.line(raw)
        bridge.close()
    except (KeyboardInterrupt, BrokenPipeError):
        pass
    sys.stdout.flush()
    os._exit(0)  # a call still waiting must not keep the client waiting


if __name__ == "__main__":
    sys.exit(main())
