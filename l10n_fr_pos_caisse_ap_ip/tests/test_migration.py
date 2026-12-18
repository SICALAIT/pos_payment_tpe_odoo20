import importlib.util
from pathlib import Path

from odoo.tests import tagged

from odoo.addons.point_of_sale.tests.common import CommonPosTest

MIGRATION_PATH = (
    Path(__file__).resolve().parent.parent
    / "migrations"
    / "20.0.1.0.0"
    / "post-migrate.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "fr_caisse_ap_post_migrate", MIGRATION_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged("post_install", "-at_install")
class TestCaisseApMigration(CommonPosTest):
    def test_post_migrate_maps_v17_column(self):
        cr = self.env.cr
        cr.execute(
            "ALTER TABLE pos_payment_method "
            "ADD COLUMN IF NOT EXISTS use_payment_terminal varchar"
        )
        method = self.env["pos.payment.method"].create(
            {
                "name": "TPE v17",
                "journal_id": self.company_data["default_journal_bank"].id,
                "type": "bank",
                "payment_method_type": "none",
            }
        )
        cr.execute(
            "UPDATE pos_payment_method SET use_payment_terminal = %s WHERE id = %s",
            ("fr-caisse_ap_ip", method.id),
        )
        migration = _load_migration()
        self.assertEqual(migration._map_v17_provider(cr), 1)
        method.invalidate_recordset()
        self.env["pos.payment.method"].invalidate_model()
        self.assertEqual(method.payment_provider, "fr-caisse_ap_ip")
        self.assertEqual(method.payment_method_type, "terminal")

    def test_post_migrate_without_column(self):
        migration = _load_migration()
        self.assertEqual(migration._map_v17_provider(self.env.cr), 0)

    def test_migrate_warns_without_column(self):
        migration = _load_migration()
        with self.assertLogs(migration._logger.name, "WARNING") as logs:
            migration.migrate(self.env.cr, "17.0.1.0.0")
        self.assertIn("no payment method was converted", logs.output[0])
