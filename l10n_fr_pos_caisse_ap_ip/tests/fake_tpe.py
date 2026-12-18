"""Fake Caisse-AP payment terminal (TCP) reused by the tests."""

import socketserver
import threading
import time


def _parse_tlv(text):
    result = {}
    i = 0
    while i + 5 <= len(text):
        tag, size = text[i : i + 2], int(text[i + 2 : i + 5])
        result[tag] = text[i + 5 : i + 5 + size]
        i += 5 + size
    return result


def _tlv(items):
    return "".join("%s%03d%s" % (tag, len(val), val) for tag, val in items)


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        fake = self.server.fake
        sock = self.request
        data = sock.recv(4096)
        if not data:
            return  # connection test: opened then closed without a byte
        fake.received.append(data)
        behavior = fake.behavior
        if behavior == "silent":
            fake.release.wait(30)
            return
        if behavior == "close":
            return
        if behavior == "garbage":
            sock.sendall(b"XX9abc")
            return
        if behavior == "refused":
            sock.sendall(_tlv([("AE", "01"), ("AF", "04")]).encode("ascii"))
            return
        req = _parse_tlv(data.decode("ascii"))
        answer = _tlv(
            [("AE", "10")]
            + [(tag, req[tag]) for tag in ("CA", "CB", "CD", "CE") if tag in req]
            + [("AC", "123456"), ("AA", "497010######1234")]
        ).encode("ascii")
        if behavior == "split":
            sock.sendall(answer[:40])
            time.sleep(0.05)
            sock.sendall(answer[40:])
        else:
            sock.sendall(answer)


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class FakeTpe:
    """Context manager: ``with FakeTpe("success") as fake: fake.port``."""

    def __init__(self, behavior="success"):
        self.behavior = behavior
        self.received = []
        self.release = threading.Event()
        self._server = _Server(("127.0.0.1", 0), _Handler)
        self._server.fake = self
        self.port = self._server.server_address[1]

    def __enter__(self):
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self.release.set()
        self._server.shutdown()
        self._server.server_close()
