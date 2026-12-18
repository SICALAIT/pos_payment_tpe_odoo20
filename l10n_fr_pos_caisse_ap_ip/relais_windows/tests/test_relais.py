import http.client
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import relais_caisse_ap as relais  # noqa: E402
from fake_tpe import FakeTpe, make_tlv  # noqa: E402

ORIGIN = "https://sicalait.odoo.com"
MESSAGE = make_tlv([("CZ", "0300"), ("CB", "1250"), ("CD", "0")])


class RelayTestCase(unittest.TestCase):
    origins = "https://*.odoo.com"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        ini = os.path.join(self.tmp.name, "relais.ini")
        with open(ini, "w") as f:
            f.write(
                "[relais]\nport = 0\norigines_autorisees = %s\n"
                "destinations_autorisees = 127.0.0.0/8\ndelai_max_tpe = 180\n"
                % self.origins
            )
        self.config = relais.load_config(ini)
        self.config.log_path = os.path.join(self.tmp.name, "relais.log")
        self.server = relais.make_server(self.config)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self._stop)

    def _stop(self):
        self.server.shutdown()
        self.server.server_close()

    def request(self, method, path, body=None, origin=ORIGIN, raw=None):
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=15)
        headers = {}
        if origin:
            headers["Origin"] = origin
        data = raw
        if body is not None:
            data = json.dumps(body)
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=data, headers=headers)
        response = conn.getresponse()
        text = response.read().decode()
        result = (response.status, dict(response.getheaders()), text)
        conn.close()
        return result

    def post_json(self, path, body, **kwargs):
        status, headers, text = self.request("POST", path, body, **kwargs)
        return status, json.loads(text)

    def send(self, port, timeout=5000, host="127.0.0.1"):
        return self.post_json(
            "/caisse_ap/send",
            {"host": host, "port": port, "message": MESSAGE, "timeout": timeout},
        )


class TestHttp(RelayTestCase):
    def test_hello(self):
        status, headers, text = self.request("GET", "/hello", origin=None)
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(text), {"ok": True, "version": relais.VERSION, "origin_allowed": False}
        )
        self.assertEqual(headers["Content-Type"], "application/json")
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_hello_allowed_origin(self):
        status, headers, text = self.request("GET", "/hello", origin=ORIGIN)
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(text), {"ok": True, "version": relais.VERSION, "origin_allowed": True}
        )
        self.assertEqual(headers["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(headers["Vary"], "Origin")

    def test_hello_disallowed_origin_is_readable(self):
        origin = "https://evil.example"
        status, headers, text = self.request("GET", "/hello", origin=origin)
        self.assertEqual(status, 200)
        self.assertEqual(
            json.loads(text), {"ok": True, "version": relais.VERSION, "origin_allowed": False}
        )
        self.assertEqual(headers["Access-Control-Allow-Origin"], origin)
        self.assertEqual(headers["Vary"], "Origin")

    def test_preflight_allowed(self):
        status, headers, _text = self.request(
            "OPTIONS", "/caisse_ap/send", origin=ORIGIN
        )
        self.assertEqual(status, 204)
        self.assertEqual(headers["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(
            headers["Access-Control-Allow-Methods"], "GET, POST, OPTIONS"
        )
        self.assertEqual(headers["Access-Control-Allow-Headers"], "Content-Type")
        self.assertEqual(headers["Access-Control-Allow-Private-Network"], "true")
        self.assertEqual(headers["Vary"], "Origin")

    def test_origin_refused_403(self):
        status, headers, text = self.request(
            "POST", "/caisse_ap/test", {"host": "127.0.0.1", "port": 1},
            origin="https://odoo.com.evil.fr",
        )
        self.assertEqual(status, 403)
        self.assertEqual(
            json.loads(text),
            {"ok": False, "error": "origin not allowed: https://odoo.com.evil.fr"},
        )
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        # no Origin header at all: refused too
        status, _headers, _text = self.request(
            "POST", "/caisse_ap/test", {"host": "127.0.0.1", "port": 1}, origin=None
        )
        self.assertEqual(status, 403)
        status, _headers, _text = self.request("OPTIONS", "/caisse_ap/send", origin=None)
        self.assertEqual(status, 403)

    def test_origin_wildcard(self):
        patterns = ["https://*.odoo.com", "http://localhost:8069"]
        self.assertTrue(relais.origin_allowed("https://sicalait.odoo.com", patterns))
        self.assertTrue(relais.origin_allowed("http://localhost:8069", patterns))
        self.assertFalse(relais.origin_allowed("https://odoo.com.evil.fr", patterns))
        self.assertFalse(relais.origin_allowed("https://evil.fr/.odoo.com", patterns))
        self.assertFalse(relais.origin_allowed("http://sicalait.odoo.com", patterns))
        self.assertFalse(relais.origin_allowed("", patterns))
        self.assertFalse(relais.origin_allowed(None, patterns))
        self.assertFalse(relais.origin_allowed("https://sicalait.odoo.com", []))

    def test_invalid_json_400(self):
        status, _headers, text = self.request(
            "POST", "/caisse_ap/send", raw="{not json"
        )
        self.assertEqual(status, 400)
        self.assertFalse(json.loads(text)["ok"])

    def test_missing_field_400(self):
        status, payload = self.post_json("/caisse_ap/send", {"host": "127.0.0.1"})
        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])

    def test_unknown_path_404(self):
        status, _headers, _text = self.request("GET", "/nothing")
        self.assertEqual(status, 404)

    def test_destination_refused(self):
        with FakeTpe() as fake:
            status, payload = self.send(fake.port, host="8.8.8.8")
        self.assertEqual(status, 200)
        self.assertEqual(
            payload,
            {"ok": False, "stage": "connect", "error": "destination not allowed"},
        )
        status, payload = self.post_json(
            "/caisse_ap/test", {"host": "8.8.8.8", "port": 8888}
        )
        self.assertFalse(payload["ok"])
        self.assertFalse(fake.received)

    def test_destination_allowed_function(self):
        import ipaddress

        nets = [ipaddress.ip_network("192.168.0.0/16")]
        self.assertTrue(relais.destination_allowed("192.168.1.5", nets))
        self.assertFalse(relais.destination_allowed("172.17.0.1", nets))
        self.assertFalse(relais.destination_allowed("host.invalid.", nets))


class TestSend(RelayTestCase):
    def test_send_success(self):
        with FakeTpe("success") as fake:
            status, payload = self.send(fake.port)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"], payload)
        self.assertIn("AE00210", payload["answer"])
        self.assertIn("AA016497010######1234", payload["answer"])
        self.assertEqual(fake.received, [MESSAGE.encode("ascii")])

    def test_send_split(self):
        with FakeTpe("split") as fake:
            status, payload = self.send(fake.port)
        self.assertTrue(payload["ok"], payload)
        self.assertTrue(relais.tlv_is_complete(payload["answer"]))
        self.assertIn("AA016497010######1234", payload["answer"])

    def test_send_silent_timeout(self):
        with FakeTpe("silent") as fake:
            started = time.monotonic()
            status, payload = self.send(fake.port, timeout=2000)
            elapsed = time.monotonic() - started
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["stage"], "exchange")
        self.assertGreaterEqual(elapsed, 1.8)
        self.assertLess(elapsed, 5)

    def test_timeout_capped_by_config(self):
        self.config.max_delay = 1
        with FakeTpe("silent") as fake:
            started = time.monotonic()
            _status, payload = self.send(fake.port, timeout=60000)
            elapsed = time.monotonic() - started
        self.assertEqual(payload["stage"], "exchange")
        self.assertLess(elapsed, 4)

    def test_send_connect_refused(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        status, payload = self.send(port)
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["stage"], "connect")

    def test_lock_second_send_refused(self):
        with FakeTpe("silent") as fake:
            first = {}

            def run_first():
                first["result"] = self.send(fake.port, timeout=4000)

            thread = threading.Thread(target=run_first)
            thread.start()
            for _i in range(100):
                if fake.received:
                    break
                time.sleep(0.05)
            self.assertTrue(fake.received, "first send did not reach the terminal")
            _status, second = self.send(fake.port, timeout=4000)
            self.assertEqual(
                second,
                {
                    "ok": False,
                    "stage": "connect",
                    "error": "a payment is already running on this terminal",
                },
            )
            self.assertEqual(len(fake.received), 1)  # second sent no byte
            fake.release.set()
            thread.join(10)
        # the first one was not disturbed (silent terminal -> exchange error)
        self.assertEqual(first["result"][1]["stage"], "exchange")

    def test_lock_released_after_send(self):
        with FakeTpe("success") as fake:
            self.assertTrue(self.send(fake.port)[1]["ok"])
            self.assertTrue(self.send(fake.port)[1]["ok"])

    def test_test_sends_nothing(self):
        with FakeTpe("success") as fake:
            status, payload = self.post_json(
                "/caisse_ap/test", {"host": "127.0.0.1", "port": fake.port}
            )
            for _i in range(100):
                if fake.connections:
                    break
                time.sleep(0.02)
            time.sleep(0.1)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"], payload)
        self.assertIn("message", payload)
        self.assertEqual(fake.connections, 1)
        self.assertEqual(fake.received, [])

    def test_test_connect_refused(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        status, payload = self.post_json(
            "/caisse_ap/test", {"host": "127.0.0.1", "port": port}
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["message"])

    def test_test_gives_up_before_the_browser(self):
        # The browser waits 15 s: the relay must answer before, otherwise an
        # unplugged terminal is reported as "relay not running".
        seen = {}

        def no_route(address, timeout=None):
            seen["timeout"] = timeout
            raise TimeoutError("timed out")

        with mock.patch.object(relais.socket, "create_connection", no_route):
            payload = self.server.RequestHandlerClass.server_test(
                mock.Mock(server=self.server), {"host": "127.0.0.1", "port": 8888}
            )
        self.assertFalse(payload["ok"])
        self.assertLessEqual(seen["timeout"], 5)

    def test_huge_timeout_refused_before_sending(self):
        with FakeTpe("success") as fake:
            status, _payload = self.send(fake.port, timeout=10**400)
            time.sleep(0.1)
        self.assertEqual(status, 400)
        self.assertEqual(fake.received, [])

    def test_log_masks_card_data(self):
        with FakeTpe("success") as fake:
            self.send(fake.port)
        for handler in self.server.logger.handlers:
            handler.flush()
        with open(self.config.log_path) as f:
            log = f.read()
        self.assertIn("AE002", log)  # the answer is logged...
        self.assertIn("AA016***", log)  # ...with card data hidden
        self.assertNotIn("497010", log)


class TestTlv(unittest.TestCase):
    def test_tlv_is_complete(self):
        self.assertTrue(relais.tlv_is_complete("AE00210AC006123456"))
        self.assertFalse(relais.tlv_is_complete("AE00210AC006123"))  # cut
        self.assertFalse(relais.tlv_is_complete("AC006123456"))  # no AE
        self.assertFalse(relais.tlv_is_complete("AE00210x"))  # trailing garbage
        self.assertFalse(relais.tlv_is_complete(""))

    def test_mask_tlv(self):
        masked = relais.mask_tlv("AE00210AA004abcdAB003xyzAI001z")
        self.assertEqual(masked, "AE00210AA004***AB003***AI001***")


class TestConfig(unittest.TestCase):
    def _write(self, text, encoding="utf-8"):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "relais.ini")
        with open(path, "w", encoding=encoding) as f:
            f.write(text)
        return path

    def test_bom_ini_loads(self):
        path = self._write(
            "[relais]\nport = 9123\norigines_autorisees = https://a.odoo.com\n",
            encoding="utf-8-sig",
        )
        config = relais.load_config(path)
        self.assertEqual(config.port, 9123)
        self.assertEqual(config.origins, ["https://a.odoo.com"])

    def test_invalid_values_raise_clear_error(self):
        for text, needle in (
            ("[relais]\ndestinations_autorisees = 10.0.0/99\n", "destinations_autorisees"),
            ("[relais]\nport = abc\n", "port"),
            ("[relais]\nport = 70000\n", "port"),
            ("[relais]\ndelai_max_tpe = 0\n", "delai_max_tpe"),
            ("not an ini", "cannot read"),
        ):
            with self.assertRaises(relais.ConfigError) as ctx:
                relais.load_config(self._write(text))
            self.assertIn(needle, str(ctx.exception))

    def test_main_logs_config_error_and_exits_nonzero(self):
        path = self._write("[relais]\nport = abc\n")
        log = os.path.join(os.path.dirname(path), "relais.log")
        old = relais.DEFAULT_LOG
        relais.DEFAULT_LOG = log
        try:
            self.assertNotEqual(relais.main(["--config", path]), 0)
        finally:
            relais.DEFAULT_LOG = old
        with open(log) as f:
            self.assertIn("port", f.read())

    def test_second_server_on_same_port_fails(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        first = relais.Config()
        first.port = 0
        first.log_path = os.path.join(tmp.name, "1.log")
        server = relais.make_server(first)
        self.addCleanup(server.server_close)
        second = relais.Config()
        second.port = server.server_address[1]
        second.log_path = os.path.join(tmp.name, "2.log")
        with self.assertRaises(OSError):
            relais.make_server(second)

    def test_start_waits_for_a_busy_port(self):
        """Restart right after a payment: the port may still be held."""
        config = relais.Config()
        config.port = 0
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config.log_path = os.path.join(tmp.name, "1.log")
        first = relais.make_server(config)
        config2 = relais.Config()
        config2.port = first.server_address[1]
        config2.log_path = os.path.join(tmp.name, "2.log")
        threading.Timer(0.6, first.server_close).start()
        second = relais.wait_for_server(config2, delay=10, pause=0.2)
        self.addCleanup(second.server_close)
        self.assertEqual(second.server_address[1], config2.port)

    def test_start_gives_up_when_port_stays_busy(self):
        config = relais.Config()
        config.port = 0
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config.log_path = os.path.join(tmp.name, "1.log")
        first = relais.make_server(config)
        self.addCleanup(first.server_close)
        config2 = relais.Config()
        config2.port = first.server_address[1]
        config2.log_path = os.path.join(tmp.name, "2.log")
        with self.assertRaises(OSError):
            relais.wait_for_server(config2, delay=0.5, pause=0.2)

    def test_defaults_when_file_missing(self):
        config = relais.load_config("/nonexistent/relais.ini")
        self.assertEqual(config.port, 8099)
        self.assertEqual(config.origins, [])
        self.assertEqual(config.max_delay, 180)
        self.assertEqual(len(config.networks), 3)


if __name__ == "__main__":
    unittest.main()
