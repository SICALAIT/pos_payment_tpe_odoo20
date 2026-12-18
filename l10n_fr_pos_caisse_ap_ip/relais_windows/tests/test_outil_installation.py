import os
import sys
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import outil_installation as outil  # noqa: E402
import relais_caisse_ap as relais  # noqa: E402

NS = "{http://schemas.microsoft.com/windows/2004/02/mit/task}"


class TestOrigines(unittest.TestCase):
    def test_normalise(self):
        for saisie, attendu in (
            ("https://sicalait.odoo.com", ["https://sicalait.odoo.com"]),
            ("  https://Sicalait.odoo.com/odoo/pos?x=1 ", ["https://sicalait.odoo.com"]),
            ("sicalait.odoo.com", ["https://sicalait.odoo.com"]),
            ("172.17.240.172:8069", ["http://172.17.240.172:8069"]),
            ("http://172.17.240.172:8069/web", ["http://172.17.240.172:8069"]),
            ("https://a.fr:443, http://b.fr:80", ["https://a.fr", "http://b.fr"]),
            ("https://a.fr;https://b.fr https://a.fr", ["https://a.fr", "https://b.fr"]),
            ("https://*.odoo.com", ["https://*.odoo.com"]),
        ):
            with self.subTest(saisie):
                self.assertEqual(outil.normaliser_origines(saisie), attendu)

    def test_refuse(self):
        for saisie in ("", "  ", "*", "https://*", "https://*.com", "ftp://a.fr",
                       "https://", "https://a b@c", "https://a.fr:99999", "https://a%.fr", "https:", "https:/", "a.fr:"):
            with self.subTest(saisie), self.assertRaises(outil.ErreurInstallation):
                outil.normaliser_origines(saisie)


class TestFichiers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.ini = os.path.join(self.dir, "relais_caisse_ap.ini")

    def test_config_creee(self):
        outil.ecrire_config(self.ini, ["https://a.fr", "http://172.17.240.172:8069"])
        config = relais.load_config(self.ini)
        self.assertEqual(config.origins, ["https://a.fr", "http://172.17.240.172:8069"])
        self.assertEqual(config.port, 8099)
        self.assertEqual(len(config.networks), 3)

    def test_config_existante_garde_les_autres_reglages(self):
        with open(self.ini, "w", encoding="utf-8-sig") as f:
            f.write("; mon commentaire\n[relais]\nport = 9123\n"
                    "origines_autorisees = https://vieux.fr,\n   https://vieux2.fr\n"
                    "delai_max_tpe = 90\n")
        outil.ecrire_config(self.ini, ["https://neuf.fr"])
        config = relais.load_config(self.ini)
        self.assertEqual(config.origins, ["https://neuf.fr"])
        self.assertEqual((config.port, config.max_delay), (9123, 90))
        with open(self.ini, encoding="utf-8") as f:
            self.assertIn("; mon commentaire", f.read())

    def test_config_existante_sans_la_ligne(self):
        with open(self.ini, "w") as f:
            f.write("[relais]\nport = 9123\n")
        outil.ecrire_config(self.ini, ["https://neuf.fr"])
        config = relais.load_config(self.ini)
        self.assertEqual((config.port, config.origins), (9123, ["https://neuf.fr"]))

    def test_tache(self):
        chemin = os.path.join(self.dir, "tache.xml")
        outil.ecrire_tache(chemin, r"C:\Program Files\R & D\python")
        with open(chemin, "rb") as f:
            contenu = f.read()
        self.assertTrue(contenu.startswith(b"\xff\xfe"))  # schtasks wants UTF-16
        racine = ET.fromstring(contenu)
        self.assertEqual(racine.findtext(".//%sUserId" % NS), "S-1-5-18")
        self.assertEqual(racine.findtext(".//%sSettings/%sExecutionTimeLimit" % (NS, NS)), "PT0S")
        self.assertEqual(racine.findtext(".//%sMultipleInstancesPolicy" % NS), "IgnoreNew")
        self.assertIsNotNone(racine.find(".//%sBootTrigger" % NS))
        self.assertEqual(racine.findtext(".//%sRepetition/%sInterval" % (NS, NS)), "PT5M")
        # Order imposed by the Microsoft schema (MS-TSCH 2.5.3.1).
        self.assertEqual(
            [element.tag.replace(NS, "") for element in racine.find(".//%sTimeTrigger" % NS)],
            ["Enabled", "StartBoundary", "Repetition"],
        )
        self.assertEqual(
            racine.findtext(".//%sCommand" % NS),
            r"C:\Program Files\R & D\python\python\pythonw.exe",
        )
        self.assertEqual(
            racine.findtext(".//%sArguments" % NS),
            r'"C:\Program Files\R & D\python\relais_caisse_ap.py"',
        )


class TestVerifier(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        config = relais.Config()
        config.port = 0
        config.log_path = os.path.join(self.dir, "relais_caisse_ap.log")
        self.server = relais.make_server(config)
        self.port = self.server.server_address[1]
        self.ini = os.path.join(self.dir, "relais_caisse_ap.ini")
        with open(self.ini, "w") as f:
            f.write("[relais]\nport = %d\norigines_autorisees = https://a.fr\n" % self.port)

    def test_relais_demarre(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.assertIn("http://localhost:%d" % self.port, outil.verifier(self.ini, 5))

    def test_relais_absent_montre_le_journal(self):
        self.server.server_close()
        with open(os.path.join(self.dir, "relais_caisse_ap.log"), "a") as f:
            f.write("2026 cannot start: essai\n")
        with self.assertRaises(outil.ErreurInstallation) as ctx:
            outil.verifier(self.ini, 1)
        self.assertIn("cannot start: essai", str(ctx.exception))

    def test_autre_version_sur_le_port(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        with self.assertRaises(outil.ErreurInstallation) as ctx:
            outil.verifier(self.ini, 1, version="0.9")
        self.assertIn("ancien relais", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
