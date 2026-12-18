import logging

from odoo.tools.sql import column_exists

_logger = logging.getLogger(__name__)


def _map_v18_provider(cr):
    """Map v18 ``use_payment_terminal = 'oca_payment_terminal'`` payment methods
    to the v20 ``payment_provider`` / ``payment_method_type`` fields.

    Return the number of updated rows (0 on a fresh install, where the legacy
    column does not exist).
    """
    if not column_exists(cr, "pos_payment_method", "use_payment_terminal"):
        return 0
    cr.execute(
        """
        UPDATE pos_payment_method
           SET payment_provider = 'oca_payment_terminal',
               payment_method_type = 'terminal'
         WHERE use_payment_terminal = 'oca_payment_terminal'
        """
    )
    _logger.info(
        "pos_payment_terminal: %s payment method(s) migrated from v18",
        cr.rowcount,
    )
    return cr.rowcount


def migrate(cr, version):
    if version and not column_exists(cr, "pos_payment_method", "use_payment_terminal"):
        # Upgrade of an installed module whose v18 column is gone (e.g. dropped
        # by the Odoo upgrade platform): nothing can be converted.
        _logger.warning(
            "pos_payment_terminal: upgrade from %s without the v18 column "
            "pos_payment_method.use_payment_terminal: no payment method was "
            "converted. Configure the card payment methods manually: "
            "Integration = Terminal, Integrate with = OCA Payment Terminal, "
            "then the Payment Mode and the Terminal Identifier.",
            version,
        )
        return
    _map_v18_provider(cr)
