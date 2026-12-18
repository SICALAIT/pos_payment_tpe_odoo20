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
        "oca_terminal_post_migrate", MIGRATION_PATH
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged("post_install", "-at_install")
class TestOcaTerminalMigration(CommonPosTest):
    def _create_method(self):
        return self.env["pos.payment.method"].create(
            {
                "name": "TPE v18",
                "journal_id": self.company_data["default_journal_bank"].id,
                "type": "bank",
                "payment_method_type": "none",
            }
        )

    def test_post_migrate_maps_v18_column(self):
        cr = self.env.cr
        cr.execute(
            "ALTER TABLE pos_payment_method ADD COLUMN use_payment_terminal varchar"
        )
        method = self._create_method()
        cr.execute(
            "UPDATE pos_payment_method SET use_payment_terminal = %s WHERE id = %s",
            ("oca_payment_terminal", method.id),
        )
        migration = _load_migration()
        self.assertEqual(migration._map_v18_provider(cr), 1)
        method.invalidate_recordset()
        self.env["pos.payment.method"].invalidate_model()
        self.assertEqual(method.payment_provider, "oca_payment_terminal")
        self.assertEqual(method.payment_method_type, "terminal")

    def test_post_migrate_without_column(self):
        migration = _load_migration()
        self.assertEqual(migration._map_v18_provider(self.env.cr), 0)

    def test_migrate_warns_when_v18_column_is_missing(self):
        """An upgrade without the v18 column (dropped by the upgrade platform)
        converts nothing: the administrator must be told to configure the
        payment methods by hand."""
        migration = _load_migration()
        with self.assertLogs(migration._logger.name, level="WARNING") as logs:
            migration.migrate(self.env.cr, "18.0.1.0.0")
        self.assertEqual(len(logs.records), 1)
        self.assertIn("use_payment_terminal", logs.output[0])
        self.assertIn("manually", logs.output[0])

    def test_migrate_without_version_is_silent(self):
        migration = _load_migration()
        with self.assertNoLogs(migration._logger.name, level="WARNING"):
            migration.migrate(self.env.cr, None)
