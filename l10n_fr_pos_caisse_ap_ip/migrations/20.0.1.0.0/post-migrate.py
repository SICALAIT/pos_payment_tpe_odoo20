import logging

from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)


def _map_v17_provider(cr):
    """Map v17 ``use_payment_terminal = 'fr-caisse_ap_ip'`` payment methods
    to the v20 ``payment_provider`` / ``payment_method_type`` fields.

    Return the number of updated rows (0 on a fresh install, where the legacy
    column does not exist).
    """
    if not column_exists(cr, "pos_payment_method", "use_payment_terminal"):
        return 0
    cr.execute(
        """
        UPDATE pos_payment_method
           SET payment_provider = 'fr-caisse_ap_ip',
               payment_method_type = 'terminal'
         WHERE use_payment_terminal = 'fr-caisse_ap_ip'
        """
    )
    _logger.info(
        "l10n_fr_pos_caisse_ap_ip: %s payment method(s) migrated from v17",
        cr.rowcount,
    )
    return cr.rowcount


def migrate(cr, version):
    if version and not column_exists(cr, "pos_payment_method", "use_payment_terminal"):
        _logger.warning(
            "l10n_fr_pos_caisse_ap_ip: upgrade from %s without the v17 column "
            "pos_payment_method.use_payment_terminal: no payment method was "
            "converted. Configure the card payment methods manually: "
            "Integration = Terminal, Integrate with = Caisse AP over IP "
            "(France only), then the Caisse-AP tab.",
            version,
        )
        return
    _map_v17_provider(cr)
