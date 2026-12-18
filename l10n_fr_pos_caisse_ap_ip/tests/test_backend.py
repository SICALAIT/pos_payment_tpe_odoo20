from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import CommonPosTest


@tagged("post_install", "-at_install")
class TestCaisseApBackend(CommonPosTest):
    def _create_method(self, **vals):
        values = {
            "name": "TPE Caisse-AP",
            "journal_id": self.company_data["default_journal_bank"].id,
            "type": "bank",
            "payment_method_type": "terminal",
            "payment_provider": "fr-caisse_ap_ip",
            "fr_caisse_ap_ip_address": "172.17.240.136",
        }
        values.update(vals)
        return self.env["pos.payment.method"].create(values)

    def test_provider_selection(self):
        sel = self.env["pos.payment.method"]._fields["payment_provider"]
        self.assertIn(
            ("fr-caisse_ap_ip", "Caisse AP over IP (France only)"),
            sel._description_selection(self.env),
        )

    def test_defaults_and_load_fields(self):
        method = self._create_method()
        self.assertEqual(method.fr_caisse_ap_ip_port, 8888)
        self.assertEqual(method.fr_caisse_ap_ip_mode, "card")
        self.assertEqual(method.fr_caisse_ap_ip_transport, "server")
        self.assertEqual(method.fr_caisse_ap_ip_brand, "ingenico")
        self.assertEqual(method.fr_caisse_ap_ip_relay_url, "http://localhost:8099")
        fields = method._load_pos_data_fields(self.pos_config_eur)
        for name in (
            "fr_caisse_ap_ip_mode",
            "fr_caisse_ap_ip_transport",
            "fr_caisse_ap_ip_relay_url",
            "fr_caisse_ap_ip_address",
            "fr_caisse_ap_ip_port",
        ):
            self.assertIn(name, fields)

    def test_constraint_address_required(self):
        with self.assertRaises(ValidationError):
            self._create_method(fr_caisse_ap_ip_address=False)
        with self.assertRaises(ValidationError):
            self._create_method(fr_caisse_ap_ip_port=70000)

    def test_relay_url_format(self):
        with self.assertRaises(ValidationError):
            self._create_method(
                fr_caisse_ap_ip_transport="relay",
                fr_caisse_ap_ip_relay_url="localhost:8099",
            )
        method = self._create_method(
            fr_caisse_ap_ip_transport="relay",
            fr_caisse_ap_ip_relay_url="https://localhost:8099",
        )
        self.assertTrue(method)

    def test_message_bf_only_for_pax(self):
        """Recent Ingenico software refuses a request with the BF tag (AF=12)."""
        data = {"amount": 1, "currency_id": self.env.ref("base.EUR").id}
        for transport in ("server", "relay"):
            for brand, expected in (("ingenico", None), ("pax", "0")):
                with self.subTest(transport=transport, brand=brand):
                    method = self._create_method(
                        fr_caisse_ap_ip_brand=brand,
                        fr_caisse_ap_ip_transport=transport,
                    )
                    msg = method._fr_caisse_ap_ip_prepare_message(data)
                    self.assertEqual(msg.get("BF"), expected)

    def test_message_payment(self):
        method = self._create_method()
        eur = self.env.ref("base.EUR")
        msg = method._fr_caisse_ap_ip_prepare_message(
            {"amount": 112.45, "currency_id": eur.id}
        )
        self.assertEqual(msg["CB"], "11245")
        self.assertEqual(msg["CD"], "0")
        self.assertEqual(msg["CE"], "978")

    def test_message_refund_is_credit(self):
        method = self._create_method()
        eur = self.env.ref("base.EUR")
        msg = method._fr_caisse_ap_ip_prepare_message(
            {"amount": -12.34, "currency_id": eur.id}
        )
        self.assertEqual(msg["CD"], "1")
        self.assertEqual(msg["CB"], "1234")

    def test_message_check_mode(self):
        eur = self.env.ref("base.EUR")
        card = self._create_method()
        card_msg = card._fr_caisse_ap_ip_prepare_message(
            {"amount": 5.0, "currency_id": eur.id}
        )
        self.assertNotIn("CC", card_msg)
        check = self._create_method(fr_caisse_ap_ip_mode="check")
        check_msg = check._fr_caisse_ap_ip_prepare_message(
            {"amount": 5.0, "currency_id": eur.id}
        )
        self.assertEqual(check_msg["CC"], "00C")
        self.assertEqual(check_msg["CD"], "0")

    def test_message_unsupported_currency_is_issue(self):
        method = self._create_method()
        currency = self.env["res.currency"].create(
            {"name": "ZZZ", "symbol": "Z", "rounding": 0.01}
        )
        res = method._fr_caisse_ap_ip_prepare_message(
            {"amount": 5.0, "currency_id": currency.id}
        )
        self.assertIs(res, False)

    def test_message_amount_over_max_is_issue(self):
        method = self._create_method()
        eur = self.env.ref("base.EUR")
        res = method._fr_caisse_ap_ip_prepare_message(
            {"amount": 10**11, "currency_id": eur.id}
        )
        self.assertEqual(res["payment_status"], "issue")
        self.assertIn("maximum", res["error_message"])
