# Copyright 2026 GS Conseil
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import shutil
import unittest

import odoo.tests


def _hoot_hash(test_string):
    """Même algorithme que web/tests/test_js.py (identifiant de suite hoot)."""
    value = 0
    for char in test_string:
        value = ((value << 5) - value + ord(char)) & 0xFFFFFFFF
    return f"{value:08x}"


def _unit_test_error_checker(message):
    return "[HOOT]" not in message


@odoo.tests.tagged("post_install", "-at_install")
class TestPosPaymentTerminalHoot(odoo.tests.HttpCase):
    @odoo.tests.no_retry
    def test_hoot_suite(self):
        if not (shutil.which("google-chrome") or shutil.which("chromium")):
            raise unittest.SkipTest("Chrome is not available")
        suite_id = _hoot_hash("@pos_payment_terminal")
        self.browser_js(
            f"/web/tests?headless&loglevel=2&preset=desktop&timeout=15000&id={suite_id}",
            "",
            "",
            login="admin",
            timeout=1800,
            success_signal="[HOOT] Test suite succeeded",
            error_checker=_unit_test_error_checker,
        )
