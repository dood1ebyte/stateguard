"""
A Redis for the tests: a real one where ``redis-server`` is installed, and a small one in this
process that knows the commands ``SharedRecord`` uses, so that they run everywhere.
"""

from __future__ import annotations

import contextlib
import shutil
import socket
import socketserver
import subprocess
import threading
import time
from collections.abc import Iterator
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

REAL = shutil.which("redis-server")


class SmallRedis(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, port: int = 0, password: str = "") -> None:
        super().__init__(("127.0.0.1", port), _Connection)
        self.password = password
        self.forbidden: set[str] = set()
        self.data: dict[str, Any] = {}
        self.ends: dict[str, float] = {}
        self.versions: dict[str, int] = {}
        self.lock = threading.RLock()
        self.seen: list[list[str]] = []
        self.open: set[socket.socket] = set()
        threading.Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()

    @property
    def url(self) -> str:
        return f"redis://127.0.0.1:{self.server_address[1]}"

    def handle_error(self, request: Any, client_address: Any) -> None:
        pass  # a connection that the test cut

    def cut(self) -> None:
        """Every connection breaks; new ones are taken."""
        for one in list(self.open):
            with contextlib.suppress(OSError):
                one.shutdown(socket.SHUT_RDWR)

    def stop(self) -> None:
        self.shutdown()
        self.server_close()
        self.cut()

    def run(self, command: list[str]) -> Any:
        name, key, *rest = [*command, ""] if len(command) == 1 else command
        for one in [k for k, end in self.ends.items() if end <= time.time()]:
            self.data.pop(one, None)
            del self.ends[one]
        value = self.data.get(key)
        if name in ("DEL", "HSET", "ZADD", "ZREM") or (name == "SET" and value is None):
            self.versions[key] = self.versions.get(key, 0) + 1
        match name:
            case "TIME":
                whole, part = f"{time.time():.6f}".split(".")
                return [whole, part]
            case "GET":
                return value
            case "SET":
                if "NX" in rest and value is not None:
                    return None
                self.data[key] = rest[0]
                self.ends[key] = time.time() + int(rest[rest.index("PX") + 1]) / 1000
                return True
            case "DEL":
                self.ends.pop(key, None)
                return int(self.data.pop(key, None) is not None)
            case "EXPIRE":
                if value is not None:
                    self.ends[key] = time.time() + int(rest[0])
                return int(value is not None)
            case "HSET":
                self.data.setdefault(key, {}).update(zip(rest[::2], rest[1::2], strict=True))
                return 1
            case "HGETALL":
                return [part for pair in (value or {}).items() for part in pair]
            case "ZADD":
                self.data.setdefault(key, {})[rest[1]] = float(rest[0])
                return 1
            case "ZREM":
                return int((value or {}).pop(rest[0], None) is not None)
            case "ZREMRANGEBYSCORE":
                old = [k for k, score in (value or {}).items() if score <= float(rest[1])]
                for one in old:
                    del value[one]
                return len(old)
            case "ZREVRANGEBYSCORE":
                since = float(rest[1].removeprefix("("))
                rows = sorted((value or {}).items(), key=lambda row: -row[1])
                return [k for k, score in rows if score > since]
            case "SCAN":
                return ["0", [k for k in self.data if fnmatchcase(k, rest[1])]]
        return ValueError(f"ERR unknown command {name}")


class _Connection(socketserver.StreamRequestHandler):
    disable_nagle_algorithm = True
    server: SmallRedis

    def handle(self) -> None:
        self.server.open.add(self.connection)
        try:
            self._serve()
        finally:
            self.server.open.discard(self.connection)

    def _serve(self) -> None:
        queued: list[list[str]] | None = None
        watched: dict[str, int] = {}
        signed_in = not self.server.password
        while line := self.rfile.readline():
            command = []
            for _ in range(int(line[1:])):
                size = int(self.rfile.readline()[1:])
                command.append(self.rfile.read(size + 2)[:-2].decode())
            name = command[0]
            with self.server.lock:
                self.server.seen.append(command)
                answer: Any = True
                if name == "AUTH":
                    signed_in = command[-1] == self.server.password
                    if not signed_in:
                        answer = ValueError("WRONGPASS invalid username-password pair")
                elif not signed_in:
                    answer = ValueError("NOAUTH Authentication required.")
                elif name in self.server.forbidden:
                    answer = ValueError(f"NOPERM no permissions to run the '{name}' command")
                elif name == "WATCH":
                    self.server.run(["GET", command[1]])
                    watched[command[1]] = self.server.versions.get(command[1], 0)
                elif name == "MULTI":
                    queued = []
                elif name == "EXEC" and queued is not None:
                    same = all(self.server.versions.get(k, 0) == v for k, v in watched.items())
                    answer = [self.server.run(one) for one in queued] if same else None
                    queued, watched = None, {}
                elif name == "SELECT":
                    pass
                elif queued is not None:
                    queued.append(command)
                    answer = "QUEUED"
                else:
                    answer = self.server.run(command)
            self.wfile.write(self._coded(answer))

    def _coded(self, answer: Any) -> bytes:
        if answer is None:
            return b"$-1\r\n"
        if answer is True:
            return b"+OK\r\n"
        if isinstance(answer, ValueError):
            return b"-%s\r\n" % str(answer).encode()
        if isinstance(answer, int):
            return b":%d\r\n" % answer
        if isinstance(answer, list):
            return b"*%d\r\n" % len(answer) + b"".join(map(self._coded, answer))
        raw = str(answer).encode()
        return b"$%d\r\n%s\r\n" % (len(raw), raw)


@contextlib.contextmanager
def small_redis() -> Iterator[str]:
    server = SmallRedis()
    try:
        yield server.url
    finally:
        server.stop()


@contextlib.contextmanager
def real_redis(folder: Path) -> Iterator[str]:
    assert REAL is not None
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    options = ["--port", str(port), "--bind", "127.0.0.1", "--save", "", "--dir", str(folder)]
    started = subprocess.Popen([REAL, *options], stdout=subprocess.DEVNULL)
    try:
        for _ in range(200):
            with contextlib.suppress(OSError):
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            time.sleep(0.02)
        yield f"redis://127.0.0.1:{port}"
    finally:
        started.terminate()
        started.wait()
