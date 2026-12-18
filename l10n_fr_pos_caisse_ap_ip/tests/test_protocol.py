import socket

from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import CommonPosTest

from ..models.pos_payment_method import read_tlv_answer, tlv_is_complete
from .fake_tpe import FakeTpe

LOGGER = "odoo.addons.l10n_fr_pos_caisse_ap_ip.models.pos_payment_method"


def _closed_port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


@tagged("post_install", "-at_install")
class TestCaisseApProtocol(CommonPosTest):
    def _method(self, port, **vals):
        values = {
            "name": "TPE Caisse-AP",
            "journal_id": self.company_data["default_journal_bank"].id,
            "type": "bank",
            "payment_method_type": "terminal",
            "payment_provider": "fr-caisse_ap_ip",
            "fr_caisse_ap_ip_address": "127.0.0.1",
            "fr_caisse_ap_ip_port": port,
        }
        values.update(vals)
        return self.env["pos.payment.method"].create(values)

    def _data(self, method, amount=12.5):
        return {
            "amount": amount,
            "currency_id": self.env.ref("base.EUR").id,
            "payment_method_id": method.id,
            "payment_id": 1,
            "timeout": 6000,  # 3 s on the socket
        }

    def _send(self, behavior, amount=12.5, **vals):
        with FakeTpe(behavior) as fake:
            method = self._method(fake.port, **vals)
            res = self.env["pos.payment.method"].fr_caisse_ap_ip_send_payment(
                self._data(method, amount)
            )
        return res, fake

    def test_success(self):
        res, fake = self._send("success")
        self.assertEqual(res["payment_status"], "success", res)
        self.assertIn("AC-123456", res["transaction_id"])
        self.assertEqual(len(fake.received), 1)

    def test_request_sent_by_brand(self):
        """Exact bytes received by the terminal, checked on the real ones."""
        common = "CZ0040300CJ012012345678901CA00201CE003978CD0010CB00201"
        _res, ingenico = self._send("success", amount=0.01)
        self.assertEqual(ingenico.received, [common.encode()])
        _res, pax = self._send("success", amount=0.01, fr_caisse_ap_ip_brand="pax")
        self.assertEqual(pax.received, [(common + "BF0010").encode()])

    def test_split_answer(self):
        res, _fake = self._send("split")
        expected, _fake = self._send("success")
        self.assertEqual(res["payment_status"], "success", res)
        self.assertEqual(res, expected)

    def test_short_amount_is_zero_filled(self):
        res, fake = self._send("success", amount=0.05)
        self.assertEqual(res["payment_status"], "success", res)
        self.assertIn("CB00205", fake.received[0].decode())

    def test_refund_is_sent_as_credit(self):
        res, fake = self._send("success", amount=-12.5)
        self.assertEqual(res["payment_status"], "success", res)
        sent = fake.received[0].decode()
        self.assertIn("CD0011", sent)
        self.assertIn("CB0041250", sent)

    def test_check_mode_sends_cc(self):
        res, fake = self._send("success", fr_caisse_ap_ip_mode="check")
        self.assertEqual(res["payment_status"], "success", res)
        self.assertIn("CC00300C", fake.received[0].decode())

    def test_refused(self):
        res, _fake = self._send("refused")
        self.assertEqual(res["payment_status"], "failure")
        self.assertIn("Refusée", res["error_message"])

    def test_silent_is_unknown(self):
        res, _fake = self._send("silent")
        self.assertEqual(res["payment_status"], "unknown", res)

    def test_close_is_unknown(self):
        res, _fake = self._send("close")
        self.assertEqual(res["payment_status"], "unknown", res)

    def test_garbage_is_unknown(self):
        res, _fake = self._send("garbage")
        self.assertEqual(res["payment_status"], "unknown", res)

    def test_connection_refused_is_issue(self):
        method = self._method(_closed_port())
        res = self.env["pos.payment.method"].fr_caisse_ap_ip_send_payment(
            self._data(method)
        )
        self.assertEqual(res["payment_status"], "issue", res)
        self.assertTrue(res["error_message"])

    def test_zero_amount_is_issue(self):
        res, fake = self._send("success", amount=0)
        self.assertEqual(res["payment_status"], "issue")
        self.assertEqual(fake.received, [])

    def test_prepare_then_process_equals_send(self):
        model = self.env["pos.payment.method"]
        expected, _fake = self._send("success")
        with FakeTpe("success") as fake:
            method = self._method(fake.port)
            data = self._data(method)
            req = model.fr_caisse_ap_ip_prepare_request(data)
            self.assertEqual(req["host"], "127.0.0.1")
            self.assertEqual(req["port"], fake.port)
            self.assertEqual(req["timeout"], 6000)
            with socket.create_connection((req["host"], req["port"]), 5) as sock:
                sock.sendall(req["message"].encode("ascii"))
                answer = read_tlv_answer(sock, 3)
        self.assertEqual(model.fr_caisse_ap_ip_process_answer(data, answer), expected)

    def test_prepare_request_issue(self):
        method = self._method(1234)
        res = self.env["pos.payment.method"].fr_caisse_ap_ip_prepare_request(
            self._data(method, amount=0)
        )
        self.assertEqual(res["payment_status"], "issue")

    def test_process_answer_empty_is_unknown(self):
        method = self._method(1234)
        model = self.env["pos.payment.method"]
        for answer in ("", False, "XX9abc"):
            res = model.fr_caisse_ap_ip_process_answer(self._data(method), answer)
            self.assertEqual(res["payment_status"], "unknown", answer)

    @staticmethod
    def _answer(cb, cd="0"):
        items = [("AE", "10"), ("CA", "01"), ("CB", cb), ("CD", cd), ("CE", "978")]
        return "".join("%s%03d%s" % (tag, len(val), val) for tag, val in items)

    def test_process_answer_mismatch_is_unknown(self):
        method = self._method(1234)
        model = self.env["pos.payment.method"]
        # amount 12.50 -> CB=1250 in the request
        for answer in (self._answer("999"), self._answer("1250", cd="1")):
            res = model.fr_caisse_ap_ip_process_answer(self._data(method), answer)
            self.assertEqual(res["payment_status"], "unknown", answer)
            self.assertIn("should be identical", res["error_message"])

    def test_process_answer_leading_zero_cb_is_success(self):
        method = self._method(1234)
        res = self.env["pos.payment.method"].fr_caisse_ap_ip_process_answer(
            self._data(method), self._answer("00001250")
        )
        self.assertEqual(res["payment_status"], "success", res)

    def test_tlv_is_complete(self):
        self.assertTrue(tlv_is_complete("AE00210"))
        self.assertTrue(tlv_is_complete("AC006123456AE00210"))
        self.assertFalse(tlv_is_complete(""))
        self.assertFalse(tlv_is_complete("AC006123456"))  # no AE
        self.assertFalse(tlv_is_complete("AE0021"))  # truncated
        self.assertFalse(tlv_is_complete("AE00210X"))  # trailing junk
        self.assertFalse(tlv_is_complete("XX9abc"))

    def test_test_connection_sends_nothing(self):
        with FakeTpe("success") as fake:
            method = self._method(fake.port)
            res = method.fr_caisse_ap_ip_test_connection()
            self.assertIs(res["ok"], True, res)
            self.assertTrue(res["message"])
        self.assertEqual(fake.received, [])
        method = self._method(_closed_port())
        res = method.fr_caisse_ap_ip_test_connection()
        self.assertIs(res["ok"], False)
        self.assertTrue(res["message"])

    def test_logs_mask_card_data(self):
        with self.assertLogs(LOGGER, "DEBUG") as logs:
            res, _fake = self._send("success")
        self.assertEqual(res["payment_status"], "success")
        for line in logs.output:
            self.assertNotIn("497010", line)
        self.assertTrue(any("***" in line for line in logs.output))
