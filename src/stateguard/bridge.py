"""
An MCP server reached by URL, as a process that speaks stdio (``stateguard guard -- https://...``).

The relay starts this as its server, so a remote server gets everything a local one does. Each
JSON-RPC line on stdin is one POST to the URL (MCP Streamable HTTP); every message that comes
back is a line on stdout. Both forms of the protocol are spoken: with a session (``initialize``)
and, since revision 2026-07-28, without one (``stateguard.stateless``). The client's
``server/discover`` is passed on, so the two ends agree on a form as they would without this in
between. A server that refuses ``initialize`` is tried as one of the old kind (HTTP+SSE, protocol
2024-11-05), which sends all its answers on one long stream. Standard library only.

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
"""

from __future__ import annotations

import contextlib
import http.client
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator, Mapping
from typing import IO, Any, NamedTuple, Protocol

import stateguard
from stateguard import stateless

__all__ = [
    "HEADERS_VARIABLE",
    "TRANSPORT_VARIABLE",
    "command_for",
    "expand",
    "has_authorization",
    "how_to_run",
    "is_loopback",
    "is_url",
    "main",
]

HEADERS_VARIABLE = "STATEGUARD_HEADERS"
#: ``sse`` for a server that is known to be of the old kind, so nothing else is tried first.
TRANSPORT_VARIABLE = "STATEGUARD_TRANSPORT"
#: The same key the relay uses in its own answers.
STATE_KEY = "io.stateguard/executionState"

CONNECT_TIMEOUT = 15.0
#: How long ``server/discover`` may take: the MCP SDKs stop waiting for it after 10 seconds.
DISCOVER_TIMEOUT = 8.0
#: Silence on an open answer after which it counts as lost (the MCP SDKs' own default).
READ_TIMEOUT = 300.0
#: How long calls still running get when the client closes.
CLOSING_TIMEOUT = 5.0
#: Refused before the server acted on it, by HTTP's own meaning of these codes.
TURNED_AWAY = frozenset({401, 402, 403, 404, 405, 406, 407, 411, 413, 414, 415, 421, 426, 429, 431})
MAX_RESUMES = 5
MAX_PAGES = 100
#: The id of requests that the client did not make.
OWN_ID = "stateguard-bridge"
#: The first message of a subscription.
ACKNOWLEDGED = "notifications/subscriptions/acknowledged"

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
    if isinstance(wanted, int | float):
        connection.timeout = min(wanted, CONNECT_TIMEOUT)
    try:
        connect()
    except OSError as exc:  # includes TLS failures and a proxy that refuses the tunnel
        raise NotConnectedError(str(exc) or type(exc).__name__) from exc
    connection.sock.settimeout(wanted)
    with contextlib.suppress(OSError):
        connection.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    call: _Call | None = getattr(_here, "call", None)
    if call is not None:
        call.connected(connection.sock)


#: The call that the running thread makes.
_here = threading.local()


class _Call:
    """
    A request without a session, while it runs. The client takes it back by closing its connection:
    there is no message for that over HTTP.
    """

    def __init__(self) -> None:
        self.over = False
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()

    def connected(self, sock: socket.socket) -> None:
        with self._lock:
            self._sock = sock
            if self.over:
                raise NotConnectedError("the client took it back")

    def silence(self, seconds: float) -> None:
        """How long its connection may be silent from here on."""
        with self._lock:
            if self._sock is not None:
                self._sock.settimeout(seconds)

    def stop(self) -> None:
        with self._lock:
            self.over = True
            if self._sock is not None:
                with contextlib.suppress(OSError):  # not SSLSocket's own, which is not for threads
                    socket.socket.shutdown(self._sock, socket.SHUT_RDWR)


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


class Event(NamedTuple):
    id: str | None
    data: bytes  # may be empty (a priming event)
    name: str
    #: How many seconds the server wants a client to wait before it connects again.
    retry: float | None = None


def events(stream: IO[bytes]) -> Iterator[Event]:
    """The server-sent events of a response, as they come."""
    data: list[bytes] = []
    identifier: str | None = None
    kind = "message"
    retry: float | None = None
    for raw in stream:
        line = raw.rstrip(b"\r\n")
        if not line:
            if data or identifier is not None or retry is not None:
                yield Event(identifier, b"\n".join(data), kind, retry)
            data, identifier, kind, retry = [], None, "message", None
            continue
        name, _, value = line.partition(b":")
        value = value.removeprefix(b" ")
        if name == b"data":
            data.append(value)
        elif name == b"id":
            identifier = value.decode("utf-8", "replace")
        elif name == b"event":
            kind = value.decode("utf-8", "replace")
        elif name == b"retry" and value.isdigit():
            retry = min(int(value[:9]) / 1000, READ_TIMEOUT)


def _body(exc: urllib.error.HTTPError) -> bytes:
    with exc:
        try:
            return exc.read(1_000_000)
        except (OSError, http.client.HTTPException):
            return b""


def _parts(response: Any) -> Iterator[bytes]:
    """The messages in a response: one as its body, or a stream of them."""
    if response.headers.get("Content-Type", "").lower().startswith("text/event-stream"):
        for event in events(response):
            yield event.data
    else:
        yield response.read()


def _object(raw: bytes) -> dict[str, Any]:
    """The JSON object in *raw*, or an empty one."""
    try:
        parsed = json.loads(raw)
    except (ValueError, RecursionError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _speaks_new(refusal: bytes) -> bool:
    """Whether a refusal of ``initialize`` is that of a server without sessions."""
    error = _object(refusal).get("error")
    code = error.get("code") if isinstance(error, dict) else None
    return code in (stateless.HEADER_MISMATCH, stateless.UNSUPPORTED_VERSION)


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


class _Line:
    """A connection to a server of the old kind: one stream of answers, one place for requests."""

    def __init__(self, place: str, call: _Call) -> None:
        self.place = place
        self.stop = call.stop
        self._waiting: dict[str, threading.Event] = {}
        self._over = False
        self._lock = threading.Lock()

    def expect(self, key: str) -> threading.Event:
        with self._lock:
            if self._over:
                raise SessionGoneError
            self._waiting[key] = answered = threading.Event()
            return answered

    def given_up(self, key: str) -> bool:
        """Stop expecting an answer; False if it has come."""
        with self._lock:
            return self._waiting.pop(key, None) is not None

    def answered(self, key: str) -> None:
        with self._lock:
            waiting = self._waiting.pop(key, None)
        if waiting is not None:
            waiting.set()

    def end(self) -> None:
        with self._lock:
            self._over = True
            for waiting in self._waiting.values():
                waiting.set()


class Bridge:
    def __init__(
        self,
        url: str,
        headers: dict[str, str],
        out: IO[bytes],
        login: SignIn | None = None,
        *,
        old: bool = False,
    ) -> None:
        self.url = self.named = url
        self.headers = headers
        self.login = None if has_authorization(headers) else login
        self.session: str | None = None
        self._over = False  # the server was told that the session has ended
        self.version: str | None = None
        self._out = out
        self._write = threading.Lock()
        self._renew = threading.Lock()
        self._initialize: dict[str, Any] | None = None
        self._running: set[threading.Thread] = set()
        #: The connection to a server of the old kind; *old* when it is said to be one.
        self._line: _Line | None = None
        self._old = old
        #: Requests without a session that are under way, by id.
        self._calls: dict[str, _Call] = {}
        self._sessionless = False
        #: Per tool, the arguments that its schema wants repeated in headers.
        self._marked: dict[str, dict[tuple[str, ...], str]] = {}
        handlers: list[Any] = [_PlainHandler(), _TlsHandler(), _NoRedirect()]
        if is_loopback(url):
            handlers.append(urllib.request.ProxyHandler({}))
        self._opener = urllib.request.build_opener(*handlers)

    # -- one HTTP request --

    def _open(
        self,
        method: str,
        body: bytes | None,
        *,
        timeout: float,
        last_event: str | None = None,
        alone: dict[str, str] | None = None,
        place: str | None = None,
    ) -> Any:
        """
        The open response; HTTPError, NotConnectedError, or (sent) OSError/HTTPException.
        *alone* holds the headers of a request that belongs to no session; *place* is where a
        server of the old kind takes requests.
        """
        renewed = False
        url = place or self.url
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
            if token is not None:
                headers["Authorization"] = f"Bearer {token}"
            if alone is not None:
                headers |= alone
            elif self.session is not None:
                headers["Mcp-Session-Id"] = self.session
            if alone is None and self.version is not None:
                headers["MCP-Protocol-Version"] = self.version
            if last_event is not None:
                headers["Last-Event-ID"] = last_event
            request = urllib.request.Request(url, data=body, headers=headers, method=method)
            try:
                return self._opener.open(request, timeout=timeout)
            except urllib.error.HTTPError as exc:
                if exc.code == 401 and self.login is not None and not renewed:
                    # Turned away before it did anything, so it can go again with a new token.
                    renewed = True
                    if self.login.renew(token):
                        exc.close()
                        continue
                moved = exc.headers.get("Location")
                if exc.code not in (307, 308) or not moved:
                    raise
                target = urllib.parse.urljoin(url, moved)
                exc.close()
                if not _moved_here(url, target):
                    host = urllib.parse.urlsplit(target).hostname
                    raise NotConnectedError(f"it redirects to another server ({host})") from None
                url = target
                if place is None:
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
            # A batch (protocol 2025-03-26). Python may read what it cannot write again.
            parts = parsed if isinstance(parsed, list) else []
            batch = [json.dumps(one).encode() for one in parts if isinstance(one, dict)]
        except (ValueError, RecursionError):
            return False
        if batch:
            return any([self._pass_on(one, identifier) for one in batch])
        if not isinstance(parsed, dict):
            return False
        if parsed.get("method") == "ping" and "id" in parsed:
            # Whether this connection is alive: this is its other end. Not every client answers.
            pong = {"jsonrpc": "2.0", "id": parsed["id"], "result": {}}
            self._spawn(self.notify, json.dumps(pong).encode())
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
            last, wait = None, None
            try:
                for event in events(response):
                    last = event.id if event.id is not None else last
                    wait = event.retry if event.retry is not None else wait
                    if self._pass_on(event.data, identifier):
                        return
            except (OSError, http.client.HTTPException):
                if last is None:
                    raise
        self._resume(identifier, last, wait)

    def _resume(self, identifier: Any, last: str | None, wait: float | None) -> None:
        """
        The stream ended without the answer: read on from the last event, if it had one, after
        the *wait* that the server asked for.
        """
        for attempt in range(MAX_RESUMES if last is not None else 0):
            time.sleep(min(1.0 * attempt, 3.0) if wait is None else wait)
            try:
                with self._open("GET", None, timeout=READ_TIMEOUT, last_event=last) as response:
                    for event in events(response):
                        last = event.id if event.id is not None else last
                        wait = event.retry if event.retry is not None else wait
                        if self._pass_on(event.data, identifier):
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
        if self._line is not None:
            self._ask_old(self._line, message, body)
            return
        if message["method"] == "initialize":
            self._begin(message, body)
            return
        session = self.session
        try:
            self._ask(message, body)
        except urllib.error.HTTPError as exc:
            if exc.code != 404 or session is None:
                self._refused(message["id"], exc)
                return
            exc.close()
            self._start_over(session)
            try:
                self._ask(message, body)  # the server never took the first one
            except urllib.error.HTTPError as again:
                self._refused(message["id"], again)

    def _begin(self, message: dict[str, Any], body: bytes) -> None:
        """``initialize``, which also shows of what kind the server is."""
        refusal, text = None, b""
        if not self._old:
            try:
                self._ask(message, body)
                return
            except urllib.error.HTTPError as exc:
                refusal, text = exc, _body(exc)
        try:
            if refusal is None or (refusal.code in (400, 404, 405) and not _speaks_new(text)):
                self._line = self._connect_old()
        except urllib.error.HTTPError as exc:
            refusal, text = exc, _body(exc)
        if self._line is not None:
            self._initialize = message
            self._ask_old(self._line, message, body)
        elif refusal is not None:
            self._refused(message["id"], refusal, text)
        else:
            self._old = False  # its config says otherwise, but it is not
            self._begin(message, body)

    def _refused(
        self, identifier: Any, exc: urllib.error.HTTPError, text: bytes | None = None
    ) -> None:
        text = _body(exc) if text is None else text
        needed = self._sign_in_needed(exc)
        if needed is not None:
            self._fail(identifier, "not_sent", f"not sent: {needed}")
            return
        with contextlib.suppress(ValueError, RecursionError):
            parsed = json.loads(text)
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                error = parsed["error"]
                state = "not_sent" if exc.code in TURNED_AWAY else None
                if error.get("code") in (stateless.HEADER_MISMATCH, stateless.UNSUPPORTED_VERSION):
                    state = "not_sent"  # both are looked at before the request is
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

    # -- servers of the old kind (HTTP+SSE, protocol 2024-11-05) --

    def _connect_old(self) -> _Line | None:
        """Open the stream of answers; None if this is no such server (HTTPError: a sign-in)."""
        call = _here.call = _Call()
        try:
            response = self._open("GET", None, timeout=CONNECT_TIMEOUT)
            stream = events(response)
            kind = response.headers.get("Content-Type", "").lower()
            first = next(stream, None) if kind.startswith("text/event-stream") else None
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise
            exc.close()
            return None
        except (OSError, http.client.HTTPException):
            return None
        finally:
            _here.call = None
        if first is None or first.name != "endpoint":
            response.close()
            return None
        place = urllib.parse.urljoin(self.url, first.data.decode("utf-8", "replace"))
        if not _moved_here(self.url, place):
            response.close()
            host = urllib.parse.urlsplit(place).hostname
            raise NotConnectedError(f"it takes requests on another server ({host})")
        call.silence(READ_TIMEOUT)
        line = _Line(place, call)
        reading = (line, response, stream)
        threading.Thread(target=self._read_old, args=reading, daemon=True).start()
        return line

    def _read_old(self, line: _Line, response: Any, stream: Iterator[Event]) -> None:
        try:
            with response:
                for event in stream:
                    one = _object(event.data)
                    if one.get("id") != OWN_ID:
                        self._pass_on(event.data, None)
                    if "method" not in one:
                        line.answered(json.dumps(one.get("id")))
        except (OSError, http.client.HTTPException, ValueError):
            pass
        finally:
            line.end()

    def _ask_old(self, line: _Line, message: dict[str, Any], body: bytes) -> None:
        try:
            self._ask_on(line, message, body)
            return
        except SessionGoneError:
            pass
        except urllib.error.HTTPError as exc:
            if exc.code not in (400, 404) or message["method"] == "initialize":
                self._refused(message["id"], exc)
                return
            exc.close()
        # The stream has ended, or the server does not know it any more: it took nothing.
        try:
            self._ask_on(self._again_old(line), message, body)
        except urllib.error.HTTPError as exc:
            self._refused(message["id"], exc)

    def _ask_on(self, line: _Line, message: dict[str, Any], body: bytes) -> None:
        """Send a request, and wait until its answer has been passed on."""
        key = json.dumps(message["id"])
        answered = line.expect(key)
        try:
            with self._open("POST", body, timeout=READ_TIMEOUT, place=line.place) as response:
                response.read()
        except (OSError, http.client.HTTPException):
            if line.given_up(key):
                raise
            return
        answered.wait()
        if line.given_up(key):
            raise ConnectionResetError("the server ended the stream its answers come on")

    def _again_old(self, gone: _Line) -> _Line:
        """A new connection in place of *gone*, once however many calls found it gone."""
        with self._renew:
            if self._line is not gone and self._line is not None:
                return self._line
            line = self._connect_old() if self._initialize is not None else None
            if line is None:
                raise SessionGoneError
            gone.stop()
            hello = {**(self._initialize or {}), "id": OWN_ID}
            try:
                self._ask_on(line, hello, json.dumps(hello).encode())
            except (OSError, http.client.HTTPException) as exc:
                line.stop()
                raise SessionGoneError from exc
            self._line = line
            self.notify(b'{"jsonrpc":"2.0","method":"notifications/initialized"}')
            return line

    def _start_over(self, gone: str) -> None:
        """A new session in place of *gone*, once however many calls found it gone."""
        with self._renew:
            if self.session != gone:
                return
            if self._initialize is None:
                raise SessionGoneError
            self.session = None
            hello = {**self._initialize, "id": OWN_ID}
            try:
                with self._open(
                    "POST", json.dumps(hello).encode(), timeout=CONNECT_TIMEOUT
                ) as response:
                    self.session = response.headers.get("Mcp-Session-Id")
                    if response.headers.get("Content-Type", "").startswith("text/event-stream"):
                        next((e for e in events(response) if e.data), None)
                    else:
                        response.read()
                self.notify(b'{"jsonrpc":"2.0","method":"notifications/initialized"}')
            except (OSError, http.client.HTTPException) as exc:
                self.session = gone  # the next call tries again
                raise SessionGoneError from exc
        self._listen_soon()

    def notify(self, body: bytes) -> None:
        """A notification, or the client's answer to a server's request: nothing comes back."""
        place = self._line.place if self._line is not None else None
        try:
            with self._open("POST", body, timeout=CONNECT_TIMEOUT, place=place) as response:
                response.read()
        except urllib.error.HTTPError as exc:
            exc.close()
        except (OSError, http.client.HTTPException) as exc:
            print(f"stateguard bridge: a notification was lost: {exc}", file=sys.stderr)

    # -- requests without a session (since 2026-07-28) --

    def discover(self, message: dict[str, Any], body: bytes) -> None:
        """
        Which form of the protocol? The server's own answer if it offers the one without sessions.
        Whatever else comes back, the client is told that the method is unknown, and goes on to
        ``initialize``: there it learns what is wrong, if something is.
        """
        answer = None
        version = stateless.version_of(message)
        if version is not None and not self._old:
            with contextlib.suppress(OSError, http.client.HTTPException):
                answer = self._answer(message, body, stateless.headers(message, version, {}))
        if answer is None or not stateless.offered(answer):
            unknown = {"code": -32601, "message": "Method not found"}
            answer = {"jsonrpc": "2.0", "id": message["id"], "error": unknown}
        self._emit(json.dumps(answer).encode())

    def _answer(
        self, message: dict[str, Any], body: bytes, alone: dict[str, str]
    ) -> dict[str, Any] | None:
        """The answer to a quick request, whatever its HTTP status, or None."""
        try:
            with self._open("POST", body, timeout=DISCOVER_TIMEOUT, alone=alone) as response:
                for part in _parts(response):
                    one = _object(part)
                    if "method" not in one and one.get("id") == message["id"]:
                        return one
        except urllib.error.HTTPError as exc:
            return _object(_body(exc)) or None
        return None

    def alone(self, message: dict[str, Any], body: bytes, version: str, call: _Call) -> None:
        """A request that belongs to no session: send it, and forward its answer."""
        identifier, key = message["id"], json.dumps(message["id"])
        _here.call = call
        try:
            if message["method"] == stateless.LISTEN:
                self._listen_alone(message, body, version, call)
            else:
                self._ask_alone(message, body, version)
        except (OSError, http.client.HTTPException) as exc:
            what = str(exc) or type(exc).__name__
            if call.over:
                pass  # taken back: the client expects no answer
            elif isinstance(exc, NotConnectedError):
                self._fail(identifier, "not_sent", f"not sent: the server was not reached: {what}")
            else:
                self._fail(identifier, "unknown", f"the connection was lost: {what}")
        finally:
            _here.call = None
            if self._calls.get(key) is call:
                del self._calls[key]

    def _headers(self, message: dict[str, Any], version: str) -> dict[str, str]:
        params = message.get("params")
        tool = params.get("name") if isinstance(params, dict) else None
        marked = self._marked.get(tool, {}) if isinstance(tool, str) else {}
        return stateless.headers(message, version, marked)

    def _ask_alone(self, message: dict[str, Any], body: bytes, version: str) -> None:
        for again in (False, True):
            try:
                self._forward(message, body, version)
                return
            except urllib.error.HTTPError as exc:
                text = _body(exc)
                error = _object(text).get("error")
                stale = isinstance(error, dict) and error.get("code") == stateless.HEADER_MISMATCH
                if again or not stale or not self._learn_marks(message, version):
                    self._refused(message["id"], exc, text)
                    return

    def _forward(
        self, message: dict[str, Any], body: bytes, version: str, seen: list[str] | None = None
    ) -> bool:
        """
        POST a request and pass on what comes back. For a subscription, *seen* holds whether the
        client has been told that it began; False if it did, and its stream ended.
        """
        identifier = message["id"]
        alone = self._headers(message, version)
        with self._open("POST", body, timeout=READ_TIMEOUT, alone=alone) as response:
            for part in _parts(response):
                one = _object(part)
                if message["method"] == "tools/list" and "method" not in one:
                    part = self._usable(one, part)
                if seen is not None and one.get("method") == ACKNOWLEDGED:
                    if seen:
                        continue  # a subscription made again, which the client need not know
                    seen.append(ACKNOWLEDGED)
                if self._pass_on(part, identifier):
                    return True
        if not seen:
            self._fail(identifier, "unknown", "the connection closed before the answer came")
        return not seen

    def _usable(self, answer: dict[str, Any], raw: bytes) -> bytes:
        """
        A page of the tool list, without the tools whose marks for headers are wrong (a client over
        HTTP must leave those out). Notes the marks of the others.
        """
        result = answer.get("result")
        tools = result.get("tools") if isinstance(result, dict) else None
        if not isinstance(result, dict) or not isinstance(tools, list):
            return raw
        good = []
        for tool in tools:
            name = tool.get("name") if isinstance(tool, dict) else None
            if isinstance(name, str):
                try:
                    self._marked[name] = stateless.marked_arguments(tool.get("inputSchema"))
                except ValueError as exc:
                    print(f"stateguard bridge: left out the tool {name}: {exc}", file=sys.stderr)
                    continue
            good.append(tool)
        if len(good) == len(tools):
            return raw
        return json.dumps({**answer, "result": {**result, "tools": good}}).encode()

    def _learn_marks(self, message: dict[str, Any], version: str) -> bool:
        """
        The server refused a call because of its headers: read the tool list again. True if the
        headers of the call are different now.
        """
        before = self._headers(message, version)
        cursor: str | None = None
        for _ in range(MAX_PAGES):
            params: dict[str, Any] = {"_meta": stateless.protocol_meta(message)}
            if cursor is not None:
                params["cursor"] = cursor
            ask = {"jsonrpc": "2.0", "id": OWN_ID, "method": "tools/list"} | {"params": params}
            body = json.dumps(ask).encode()
            try:
                answer = self._answer(ask, body, stateless.headers(ask, version, {})) or {}
            except (OSError, http.client.HTTPException):
                return False
            self._usable(answer, b"")
            result = answer.get("result")
            cursor = result.get("nextCursor") if isinstance(result, dict) else None
            if not isinstance(cursor, str):
                break
        return self._headers(message, version) != before

    def _listen_alone(
        self, message: dict[str, Any], body: bytes, version: str, call: _Call
    ) -> None:
        """
        A subscription to what changes on the server. Its stream is made again when it breaks: the
        client sees one connection to the server, this process, and that is still there.
        """
        seen: list[str] = []
        wait = 1.0
        while not call.over:
            began = time.monotonic()
            try:
                if self._forward(message, body, version, seen):
                    return
            except urllib.error.HTTPError as exc:
                if not seen or (exc.code < 500 and exc.code != 429):
                    self._refused(message["id"], exc)
                    return
                exc.close()
            except (OSError, http.client.HTTPException):
                if not seen:
                    raise
            wait = 1.0 if time.monotonic() - began > 60 else min(wait * 2, 60.0)
            time.sleep(wait)

    def _take_back(self, message: dict[str, Any]) -> bool:
        """The client cancels a request; False if the server is still to be told so."""
        params = message.get("params")
        key = json.dumps(params.get("requestId") if isinstance(params, dict) else None)
        if self._line is not None:
            self._line.answered(key)  # it is told, and need not answer any more
        call = self._calls.get(key)
        if call is not None:
            call.stop()
        return call is not None or self._sessionless

    # -- what the server sends on its own --

    def _listen_soon(self) -> None:
        threading.Thread(target=self._listen, args=(self.session,), daemon=True).start()

    def _listen(self, session: str | None) -> None:
        wait, asked = 1.0, 0.0
        while self.session == session:
            began = time.monotonic()
            try:
                with self._open("GET", None, timeout=READ_TIMEOUT) as response:
                    for event in events(response):
                        asked = event.retry if event.retry is not None else asked
                        self._pass_on(event.data, None)
            except urllib.error.HTTPError as exc:
                exc.close()
                return  # no such stream here (405), or not for us
            except (OSError, http.client.HTTPException):
                pass
            wait = 1.0 if time.monotonic() - began > 60 else min(wait * 2, 60.0)
            time.sleep(max(wait, asked))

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
        except (ValueError, RecursionError):
            return
        if not isinstance(message, dict):
            return
        method, asks = message.get("method"), "id" in message
        version = stateless.version_of(message) if asks else None
        if method == stateless.DISCOVER and asks:
            self._spawn(self.discover, message, raw)
        elif method is not None and version is not None:
            self._sessionless = True
            call = self._calls[json.dumps(message["id"])] = _Call()
            ask = (message, raw, version, call)
            if method == stateless.LISTEN:  # it runs until the end, which must not wait for it
                threading.Thread(target=self.alone, args=ask, daemon=True).start()
            else:
                self._spawn(self.alone, *ask)
        elif method == "notifications/cancelled" and self._take_back(message):
            pass
        elif method is not None and asks:
            if method == "initialize":
                self.session = self.version = None
                self._sessionless = False
                if self._line is not None:
                    self._line.stop()
                    self._line = None
            self._spawn(self.request, message, raw)
        elif method == "notifications/initialized":
            self.notify(raw)  # in order: the server may refuse a request that overtakes it
            if self._line is None:
                self._listen_soon()
        else:
            self._spawn(self.notify, raw)

    def close(self, patience: float = CLOSING_TIMEOUT, timeout: float = 3.0) -> None:
        """Give the running calls *patience*, then tell the server that the session is over."""
        deadline = time.monotonic() + patience
        for thread in list(self._running):
            thread.join(max(0.0, deadline - time.monotonic()))
        if self.session is not None and not self._over:
            self._over = True
            with (
                contextlib.suppress(OSError, http.client.HTTPException),
                self._open("DELETE", None, timeout=timeout),
            ):
                pass


def _stop(number: int, frame: Any) -> None:
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not is_url(args[0]):
        print("usage: python -m stateguard.bridge URL", file=sys.stderr)
        return 2
    from stateguard import signin  # noqa: PLC0415 -- it imports this module

    headers = headers_from(os.environ.get(HEADERS_VARIABLE, ""))
    url = expand(args[0], os.environ)
    old = os.environ.get(TRANSPORT_VARIABLE, "").strip().lower() == "sse"
    bridge = Bridge(url, headers, sys.stdout.buffer, signin.Login(url), old=old)
    signal.signal(signal.SIGTERM, _stop)  # as Ctrl-C: some clients end a server with it at once
    try:
        for raw in sys.stdin.buffer:
            bridge.line(raw)
        bridge.close()
    except KeyboardInterrupt:
        with contextlib.suppress(KeyboardInterrupt):
            bridge.close(patience=0.0, timeout=0.5)
    except BrokenPipeError:
        pass
    with contextlib.suppress(OSError):
        sys.stdout.flush()
    os._exit(0)  # a call still waiting must not keep the client waiting


if __name__ == "__main__":
    sys.exit(main())
