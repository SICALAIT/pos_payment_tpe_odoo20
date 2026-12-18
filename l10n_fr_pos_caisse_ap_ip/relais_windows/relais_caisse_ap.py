"""Local relay between the Odoo POS (HTTP) and a Caisse-AP payment terminal (TCP).

Runs on the Windows POS computer. Listens on 127.0.0.1 only. Standard library
only, Python 3.10 or later. Installed with its own Python by
RelaisCaisseAP-Setup.exe. See LISEZMOI.md.
"""

import argparse
import configparser
import ipaddress
import json
import logging
import logging.handlers
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "1.1"
LISTEN_HOST = "127.0.0.1"
CONNECT_TIMEOUT = 10  # seconds, connection phase only
# Connection test: must stay well below the 15 s the browser waits, otherwise an
# unplugged terminal looks like a relay that is not running.
TEST_TIMEOUT = 5  # seconds
MAX_TIMEOUT = 24 * 3600 * 1000  # milliseconds, highest accepted "timeout"
PORT_WAIT = 90  # seconds to wait at startup for a port still in use
TLV_GRACE = 0.3  # seconds read after a complete answer, for trailing bytes
BUFFER_SIZE = 1024
MAX_BODY = 64 * 1024
MASKED_TAGS = ("AA", "AB", "AI")  # card data: never logged
DEFAULT_PORT = 8099
DEFAULT_DESTINATIONS = "10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16"
DEFAULT_MAX_DELAY = 180  # seconds
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_INI = os.path.join(SCRIPT_DIR, "relais_caisse_ap.ini")
DEFAULT_LOG = os.path.join(SCRIPT_DIR, "relais_caisse_ap.log")
_TLV_HEADER = re.compile(r"[A-Z0-9]{2}\d{3}")


# ---------------------------------------------------------------- TLV helpers


def split_tlv(buffer):
    """Split a Caisse-AP buffer in [(tag, value)]: 2 chars tag, 3 digits length,
    value. Return None if the buffer is not exactly made of complete TLV."""
    pairs = []
    i = 0
    while i < len(buffer):
        header = buffer[i : i + 5]
        if not _TLV_HEADER.fullmatch(header):
            return None
        end = i + 5 + int(header[2:])
        if end > len(buffer):
            return None
        pairs.append((header[:2], buffer[i + 5 : end]))
        i = end
    return pairs


def tlv_is_complete(buffer):
    """True if the buffer is exactly made of complete TLV and has the AE tag."""
    pairs = split_tlv(buffer)
    return bool(pairs) and any(tag == "AE" for tag, _value in pairs)


def mask_tlv(buffer):
    """Return the buffer to log, with the card data (AA, AB, AI) hidden."""
    pairs = split_tlv(buffer or "")
    if pairs is None:
        return "<unreadable data, %d chars>" % len(buffer or "")
    return "".join(
        "%s%03d%s" % (tag, len(value), "***" if tag in MASKED_TAGS else value)
        for tag, value in pairs
    )


def read_tlv_answer(sock, timeout):
    """Read the answer of the terminal from a connected socket.

    The answer is complete when the buffer is exactly made of TLV and contains
    the AE tag; then read at most TLV_GRACE seconds more for extra bytes. Stop
    also when the terminal closes the connection or after `timeout` seconds.
    Return what was read (possibly incomplete or empty).
    """
    deadline = time.monotonic() + timeout
    buffer = b""
    complete_since = None
    while True:
        remaining = deadline - time.monotonic()
        if complete_since is not None:
            remaining = min(remaining, TLV_GRACE - (time.monotonic() - complete_since))
        if remaining <= 0:
            break
        sock.settimeout(remaining)
        try:
            chunk = sock.recv(BUFFER_SIZE)
        except OSError:  # includes timeout and connection reset
            break
        if not chunk:
            break
        buffer += chunk
        if tlv_is_complete(buffer.decode("ascii", "replace")):
            if complete_since is None:
                complete_since = time.monotonic()
        else:
            complete_since = None
    return buffer.decode("ascii", "replace")


# ---------------------------------------------------------------- config


class ConfigError(ValueError):
    """The ini file is not usable; the message tells what to fix."""


class Config:
    def __init__(self):
        self.port = DEFAULT_PORT
        self.origins = []
        self.networks = parse_networks(DEFAULT_DESTINATIONS)
        self.max_delay = DEFAULT_MAX_DELAY  # seconds
        self.log_path = DEFAULT_LOG


def _split_list(value):
    return [item.strip() for item in re.split(r"[,\n]", value or "") if item.strip()]


def parse_networks(value):
    try:
        return [ip_network_of(item) for item in _split_list(value)]
    except ValueError as error:
        raise ConfigError("destinations_autorisees: %s" % error) from error


def ip_network_of(item):
    return ipaddress.ip_network(item, strict=False)


def _int_option(section, name, default, low, high):
    try:
        value = section.getint(name, default)
    except ValueError as error:
        raise ConfigError("%s: not a number (%s)" % (name, error)) from error
    if not low <= value <= high:
        raise ConfigError("%s: must be between %d and %d" % (name, low, high))
    return value


def load_config(path):
    """Read the ini file (section [relais]); missing file or key = defaults.
    Raise ConfigError with a clear message if the file is unusable."""
    config = Config()
    parser = configparser.ConfigParser()
    if path and os.path.exists(path):
        try:
            parser.read(path, encoding="utf-8-sig")  # Notepad may add a BOM
        except (configparser.Error, UnicodeError) as error:
            raise ConfigError("cannot read %s: %s" % (path, error)) from error
    if parser.has_section("relais"):
        section = parser["relais"]
        config.port = _int_option(section, "port", config.port, 0, 65535)
        config.origins = _split_list(section.get("origines_autorisees", ""))
        config.networks = parse_networks(
            section.get("destinations_autorisees", DEFAULT_DESTINATIONS)
        )
        config.max_delay = _int_option(
            section, "delai_max_tpe", config.max_delay, 1, 86400
        )
    return config


def origin_allowed(origin, patterns):
    """Exact match, or `*` wildcard inside a host name (https://*.odoo.com)."""
    if not origin:
        return False
    for pattern in patterns:
        regex = "[A-Za-z0-9.-]*".join(
            re.escape(part) for part in pattern.rstrip("/").split("*")
        )
        if re.fullmatch(regex, origin.rstrip("/"), re.IGNORECASE):
            return True
    return False


def destination_allowed(host, networks):
    """Resolve the host, then check every address belongs to an allowed network."""
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return False
    if not infos:
        return False
    for info in infos:
        try:
            address = ipaddress.ip_address(info[4][0].split("%")[0])
        except ValueError:
            return False
        if not any(address in network for network in networks):
            return False
    return True


# ---------------------------------------------------------------- logging


def setup_logger(path):
    logger = logging.getLogger("relais_caisse_ap:" + path)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handler = logging.handlers.RotatingFileHandler(
        path, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logger.addHandler(handler)
    return logger


# ---------------------------------------------------------------- server


class RelayServer(ThreadingHTTPServer):
    daemon_threads = True
    # Never share the port: a second relay would have its own locks and defeat
    # the double-charge protection.
    allow_reuse_address = False

    def __init__(self, config):
        self.config = config
        self.logger = setup_logger(config.log_path)
        self.locks = {}
        self.locks_guard = threading.Lock()
        super().__init__((LISTEN_HOST, config.port), RelayHandler)

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def lock_for(self, key):
        with self.locks_guard:
            return self.locks.setdefault(key, threading.Lock())

    def handle_error(self, request, client_address):
        # Under pythonw there is no console: the default would lose the error.
        self.logger.error("request failed: %r", sys.exc_info()[1])

    def server_close(self):
        super().server_close()
        for handler in list(self.logger.handlers):
            self.logger.removeHandler(handler)
            handler.close()


def make_server(config):
    return RelayServer(config)


def wait_for_server(config, delay=PORT_WAIT, pause=2):
    """Like make_server, but retry while the port is in use: after a restart the
    system may hold it for a while because of the last connections."""
    deadline = time.monotonic() + delay
    while True:
        try:
            return make_server(config)
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(pause)


class RelayHandler(BaseHTTPRequestHandler):
    server_version = "RelaisCaisseAP/" + VERSION
    protocol_version = "HTTP/1.0"

    # -- plumbing
    def log_message(self, format, *args):  # noqa: A002
        self.server.logger.info("http %s", format % args)

    def _origin(self):
        return self.headers.get("Origin") or ""

    def _origin_ok(self):
        return origin_allowed(self._origin(), self.server.config.origins)

    def _reply(self, status, payload=None, extra_headers=None, cors=True):
        body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        if payload is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        if cors and self._origin_ok():
            self.send_header("Access-Control-Allow-Origin", self._origin())
            self.send_header("Vary", "Origin")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _refuse_origin(self):
        self._reply(
            403,
            {"ok": False, "error": "origin not allowed: %s" % self._origin()},
            cors=False,
        )

    # -- verbs
    def do_OPTIONS(self):
        if not self._origin_ok():
            return self._refuse_origin()
        self._reply(
            204,
            extra_headers={
                "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                "Access-Control-Allow-Headers": "Content-Type",
                "Access-Control-Allow-Private-Network": "true",
            },
        )

    def do_GET(self):
        if self.path == "/hello":
            # Readable by any origin (no action): the POS learns whether it is
            # allowed. The Origin header is echoed, so the answer can be read.
            origin = self._origin()
            headers = {"Access-Control-Allow-Origin": origin, "Vary": "Origin"}
            return self._reply(
                200,
                {"ok": True, "version": VERSION, "origin_allowed": self._origin_ok()},
                extra_headers=headers if origin else None,
                cors=False,
            )
        if not self._origin_ok():
            return self._refuse_origin()
        self._reply(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        if not self._origin_ok():
            return self._refuse_origin()
        if self.path not in ("/caisse_ap/send", "/caisse_ap/test"):
            return self._reply(404, {"ok": False, "error": "not found"})
        data = self._read_json()
        if data is None:
            return
        if self.path == "/caisse_ap/send":
            self._reply(200, self.server_send(data))
        else:
            self._reply(200, self.server_test(data))

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= MAX_BODY:
                raise ValueError("bad length")
            data = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
        except (ValueError, UnicodeError):
            self._reply(400, {"ok": False, "error": "invalid JSON"})
            return None
        host, port = data.get("host"), data.get("port")
        valid = (
            isinstance(host, str)
            and host
            and isinstance(port, int)
            and not isinstance(port, bool)
            and 0 < port < 65536
        )
        if self.path == "/caisse_ap/send":
            message, timeout = data.get("message"), data.get("timeout")
            valid = (
                valid
                and isinstance(message, str)
                and message.isascii()
                and isinstance(timeout, int)
                and not isinstance(timeout, bool)
                and 0 < timeout <= MAX_TIMEOUT
            )
        if not valid:
            self._reply(400, {"ok": False, "error": "invalid or missing field"})
            return None
        return data

    # -- actions
    def server_test(self, data):
        host, port = data["host"], data["port"]
        logger = self.server.logger
        if not destination_allowed(host, self.server.config.networks):
            logger.info("test %s:%s refused: destination not allowed", host, port)
            return {"ok": False, "message": "destination not allowed"}
        try:  # open then close: no byte is sent
            socket.create_connection((host, port), TEST_TIMEOUT).close()
        except OSError as error:
            logger.info("test %s:%s failed: %s", host, port, error)
            return {"ok": False, "message": "connection failed: %s" % error}
        logger.info("test %s:%s ok", host, port)
        return {"ok": True, "message": "connection to %s:%s successful" % (host, port)}

    def server_send(self, data):
        host, port = data["host"], data["port"]
        logger = self.server.logger

        def fail(stage, error):
            logger.info("send %s:%s %s error: %s", host, port, stage, error)
            return {"ok": False, "stage": stage, "error": error}

        if not destination_allowed(host, self.server.config.networks):
            return fail("connect", "destination not allowed")
        lock = self.server.lock_for("%s:%s" % (host, port))
        if not lock.acquire(blocking=False):
            return fail("connect", "a payment is already running on this terminal")
        try:
            try:
                sock = socket.create_connection((host, port), CONNECT_TIMEOUT)
            except OSError as error:
                return fail("connect", "connection failed: %s" % error)
            with sock:
                # From here on a byte may have reached the terminal: never "connect".
                logger.info("send %s:%s >> %s", host, port, mask_tlv(data["message"]))
                try:
                    sock.settimeout(CONNECT_TIMEOUT)
                    sock.sendall(data["message"].encode("ascii"))
                except OSError as error:
                    return fail("exchange", "send failed: %s" % error)
                read_timeout = min(data["timeout"] / 1000, self.server.config.max_delay)
                answer = read_tlv_answer(sock, read_timeout)
            logger.info("send %s:%s << %s", host, port, mask_tlv(answer))
            if not tlv_is_complete(answer):
                return fail(
                    "exchange",
                    "no answer from the terminal"
                    if not answer
                    else "incomplete or unreadable answer",
                )
            return {"ok": True, "answer": answer}
        finally:
            lock.release()


# ---------------------------------------------------------------- main


def main(argv=None):
    parser = argparse.ArgumentParser(description="Caisse-AP local relay")
    parser.add_argument("--config", default=DEFAULT_INI, help="path of the ini file")
    args = parser.parse_args(argv)
    # Under pythonw nobody sees the console: everything goes to the log file.
    logger = setup_logger(DEFAULT_LOG)
    try:
        config = load_config(args.config)
        server = wait_for_server(config)
    except Exception as error:  # config error, port already used, log not writable
        logger.error("cannot start: %s", error)
        for handler in list(logger.handlers):  # Windows: do not keep the file locked
            logger.removeHandler(handler)
            handler.close()
        return 1
    server.logger.info(
        "relay %s started on %s:%s, origins=%s, destinations=%s",
        VERSION,
        LISTEN_HOST,
        server.server_address[1],
        config.origins,
        [str(net) for net in config.networks],
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
