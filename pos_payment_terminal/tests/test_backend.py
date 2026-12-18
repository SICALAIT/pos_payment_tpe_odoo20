from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import CommonPosTest


@tagged("post_install", "-at_install")
class TestOcaTerminalBackend(CommonPosTest):
    def test_provider_selection(self):
        sel = dict(
            self.env["pos.payment.method"]
            ._fields["payment_provider"]
            ._description_selection(self.env)
        )
        self.assertEqual(sel.get("oca_payment_terminal"), "OCA Payment Terminal")

    def test_payment_method_terminal_type(self):
        pm = self.env["pos.payment.method"].create(
            {
                "name": "TPE OCA",
                "journal_id": self.company_data["default_journal_bank"].id,
                "type": "bank",
                "payment_method_type": "terminal",
                "payment_provider": "oca_payment_terminal",
                "oca_payment_terminal_mode": "card",
                "oca_payment_terminal_id": "T1",
            }
        )
        fields = pm._load_pos_data_fields(self.pos_config_eur)
        self.assertIn("oca_payment_terminal_mode", fields)
        self.assertIn("oca_payment_terminal_id", fields)
        self.assertNotIn("oca_fast_payment", fields)

    def test_config_proxy_url_related(self):
        settings = self.env["res.config.settings"].create(
            {"pos_config_id": self.pos_config_eur.id}
        )
        settings.pos_oca_payment_terminal_proxy_url = "https://localhost:8443"
        settings.execute()
        self.assertEqual(
            self.pos_config_eur.oca_payment_terminal_proxy_url,
            "https://localhost:8443",
        )

    def test_proxy_url_scheme_constraint(self):
        with self.assertRaises(ValidationError):
            self.pos_config_eur.oca_payment_terminal_proxy_url = "192.168.1.50:8069"
        self.pos_config_eur.oca_payment_terminal_proxy_url = "http://192.168.1.50:8069"
        self.assertTrue(self.pos_config_eur.oca_payment_terminal_use_lna)
