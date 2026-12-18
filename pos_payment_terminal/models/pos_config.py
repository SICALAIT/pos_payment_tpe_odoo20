from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PosConfig(models.Model):
    _inherit = "pos.config"

    iface_payment_terminal = fields.Boolean(
        string="OCA Payment Terminal",
        help="Tick this box to send card and check payments to a payment terminal "
        "(TPE) through a proxy installed on the shop network, usually pywebdriver "
        "on the computer plugged into the terminal. Then fill in the proxy URL "
        "below. Example: http://192.168.1.50:8069",
    )
    payment_terminal_hide_back_btn = fields.Boolean(
        string="Hide Back Button",
        help="Prevents going back to the basket from the payment screen as soon "
        "as an OCA Payment Terminal payment line exists. Useful so that the "
        "cashier does not cancel the payment by mistake while the terminal is "
        "waiting for the card.",
        default=True,
    )
    oca_payment_terminal_proxy_url = fields.Char(
        string="Payment Terminal Proxy URL",
        help="Base URL of pywebdriver / POSBox, for example "
        "http://192.168.1.50:8069. Enter the address of the computer running "
        "pywebdriver on the shop network, written as a private IP address in "
        "full (the browser needs it for Local Network Access). https:// can "
        "only be used with Local Network Access unticked: with Local Network "
        "Access, the scheme is forced to http://.",
    )
    oca_payment_terminal_use_lna = fields.Boolean(
        string="Use Local Network Access",
        default=True,
        help="Allows a POS served over HTTPS to reach the proxy over plain "
        "http:// on the local network, without a certificate. Requires Chrome, "
        "Edge or Brave 142 or later and the browser permission "
        '"Local network access" granted to the Odoo site on each cash '
        "register. Firefox and Safari are not supported.",
    )

    @api.constrains("oca_payment_terminal_proxy_url")
    def _check_oca_payment_terminal_proxy_url(self):
        for config in self:
            url = config.oca_payment_terminal_proxy_url
            if url and not url.startswith(("http://", "https://")):
                raise ValidationError(
                    self.env._("The proxy URL must start with http:// or https://")
                )
