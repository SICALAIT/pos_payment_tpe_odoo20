from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    pos_iface_payment_terminal = fields.Boolean(
        related="pos_config_id.iface_payment_terminal",
        readonly=False,
        help="Tick this box to send card and check payments to a payment terminal "
        "(TPE) through a proxy installed on the shop network, usually pywebdriver "
        "on the computer plugged into the terminal. Then fill in the proxy URL "
        "below. Example: http://192.168.1.50:8069",
    )
    pos_payment_terminal_hide_back_btn = fields.Boolean(
        related="pos_config_id.payment_terminal_hide_back_btn",
        readonly=False,
        help="Prevents going back to the basket from the payment screen as soon "
        "as an OCA Payment Terminal payment line exists. Useful so that the "
        "cashier does not cancel the payment by mistake while the terminal is "
        "waiting for the card.",
    )
    pos_oca_payment_terminal_proxy_url = fields.Char(
        related="pos_config_id.oca_payment_terminal_proxy_url",
        readonly=False,
        help="Base URL of pywebdriver / POSBox, for example "
        "http://192.168.1.50:8069. Enter the address of the computer running "
        "pywebdriver on the shop network, written as a private IP address in "
        "full (the browser needs it for Local Network Access). https:// can "
        "only be used with Local Network Access unticked: with Local Network "
        "Access, the scheme is forced to http://.",
    )
    pos_oca_payment_terminal_use_lna = fields.Boolean(
        related="pos_config_id.oca_payment_terminal_use_lna",
        readonly=False,
        help="Allows a POS served over HTTPS to reach the proxy over plain "
        "http:// on the local network, without a certificate. Requires Chrome, "
        "Edge or Brave 142 or later and the browser permission "
        '"Local network access" granted to the Odoo site on each cash '
        "register. Firefox and Safari are not supported.",
    )
