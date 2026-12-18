# Copyrght 2020 Akretion France (http://www.akretion.com/)
# @author: Alexis de Lattre <alexis.delattre@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    def _get_terminal_provider_selection(self):
        return super()._get_terminal_provider_selection() + [
            ("oca_payment_terminal", "OCA Payment Terminal")
        ]

    oca_payment_terminal_mode = fields.Selection(
        [("card", "Card"), ("check", "Check")],
        string="Payment Mode",
        default="card",
        help='Card for card payments. Check only for a "Check" payment method '
        "when a check printer (e.g. Ingenico i2200) is plugged into the terminal.",
    )
    oca_payment_terminal_id = fields.Char(
        string="Terminal Identifier",
        help='Leave empty in most cases. Only needed when several payment '
        "terminals are connected to the same pywebdriver: enter the name given "
        "to this terminal in the pywebdriver configuration file (config.ini). "
        'When empty, the terminal "0" (the default one) is used.',
    )
    # conservé pour compatibilité de données v18, non utilisé en v20
    oca_fast_payment = fields.Boolean(
        string="Fast Payment",
        default=True,
    )

    @api.model
    def _load_pos_data_fields(self, config):
        fields = super()._load_pos_data_fields(config)
        fields.extend(
            [
                "oca_payment_terminal_mode",
                "oca_payment_terminal_id",
            ]
        )
        return fields
