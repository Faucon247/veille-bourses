"""Tests hors ligne du script de collecte : python -m unittest discover tests"""
import json, os, sys, tempfile, unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import collecte_bourses as cb

AUJ = date(2026, 12, 13)

ATOM_GOOGLE = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
 <entry>
  <title type="html">&lt;b&gt;Scholarship&lt;/b&gt; for MSc in Animal Science in Germany</title>
  <link href="https://www.google.com/url?rct=j&amp;sa=t&amp;url=https://example.org/animal-msc%3Futm_source%3Dx%26id%3D7&amp;ct=ga&amp;cd=1&amp;usg=AOv"/>
  <content type="html">Fully funded master for students from Africa. Deadline: 15 March 2027.</content>
 </entry>
 <entry>
  <title type="html">Bourse de &lt;b&gt;doctorat&lt;/b&gt; en droit</title>
  <link href="https://www.google.com/url?url=https://example.org/droit"/>
  <content type="html">Financement de thèse en droit public.</content>
 </entry>
 <entry>
  <title type="html">Undergraduate scholarship in poultry science</title>
  <link href="https://example.org/licence"/>
  <content type="html">Bachelor programme, deadline 1 February 2027.</content>
 </entry>
</feed>""".encode("utf-8")

RSS = """<?xml version="1.0"?><rss version="2.0"><channel>
 <item><title>Government Scholarships 2027 for international students (all fields)</title>
  <link>https://www.scholars4dev.com/123/gov/</link>
  <description>&lt;p&gt;Masters and PhD. Application deadline: January 20, 2027&lt;/p&gt;</description></item>
 <item><title>Fellowship in livestock genetics</title>
  <link>https://example.org/livestock-phd</link>
  <description>PhD fellowship at ILRI Kenya.</description></item>
</channel></rss>""".encode("utf-8")


class Analyse(unittest.TestCase):
    def test_google_alerts(self):
        r = cb.analyser_flux(ATOM_GOOGLE, "https://www.google.com/alerts/feeds/1/2", AUJ)
        self.assertEqual(len(r), 1, r)  # droit (hors domaine) et licence (niveau) exclus
        b = r[0]
        self.assertEqual(b["nom"], "Scholarship for MSc in Animal Science in Germany")
        self.assertEqual(b["lien"], "https://example.org/animal-msc?id=7")
        self.assertEqual(b["cloture"], "2027-03-15")
        self.assertEqual(b["domaine"], "Production animale")
        self.assertEqual(b["niveau"], "Master")
        self.assertEqual(b["pays"], "Allemagne")
        self.assertEqual(b["eligibilite_maroc"], "Probable")

    def test_rss(self):
        r = cb.analyser_flux(RSS, "https://www.scholars4dev.com/feed/", AUJ)
        self.assertEqual([b["domaine"] for b in r], ["Tous domaines", "Production animale"])
        self.assertEqual(r[0]["niveau"], "Master / Doctorat")
        self.assertEqual(r[0]["cloture"], "2027-01-20")
        self.assertEqual(r[1]["cloture"], "")

    def test_date_passee_ignoree(self):
        self.assertEqual(cb.cloture("Deadline: 1 March 2026", AUJ), "")
        self.assertEqual(cb.cloture("date limite : 31 février 2027 puis 2 mars 2027", AUJ), "2027-03-02")

    def test_statut_auto(self):
        self.assertEqual(cb.statut_auto("2027-01-10", "2027-02-20", AUJ), "a_venir")
        self.assertEqual(cb.statut_auto("2026-10-01", "2027-01-15", AUJ), "ouverte")
        self.assertEqual(cb.statut_auto("", "2026-10-26", AUJ), "fermee")
        self.assertEqual(cb.statut_auto("", "", AUJ), "inconnu")


class Fusion(unittest.TestCase):
    def test_cumul_et_purge(self):
        r = cb.analyser_flux(RSS, "https://www.scholars4dev.com/feed/", AUJ)
        jour1 = cb.fusionner([], r, AUJ)
        self.assertEqual(len(jour1), 2)
        # Le lendemain, le flux ne contient plus rien : on garde tout.
        jour2 = cb.fusionner(jour1, [], date(2026, 12, 14))
        self.assertEqual(len(jour2), 2)
        # 100 jours plus tard : l'entrée sans date est purgée, l'autre aussi (clôture + 30 j dépassée).
        self.assertEqual(cb.fusionner(jour2, [], date(2027, 3, 23)), [])

    def test_doublon_par_titre(self):
        r = cb.analyser_flux(RSS, "x", AUJ)
        autre = dict(r[0], id="autre", lien="https://ailleurs.org/meme")
        self.assertEqual(len(cb.fusionner(cb.fusionner([], r, AUJ), [autre], AUJ)), 2)

    def test_recurrente_projetee(self):
        rec = [{"nom": "X", "lien": "https://x.org", "ouverture": "2026-09-01", "cloture": "2026-10-26",
                "verifie": True, "domaine": "Tous domaines", "notes": "n"}]
        b = cb.recurrentes(rec, AUJ)[0]
        self.assertEqual((b["ouverture"], b["cloture"], b["verifie"]), ("2027-09-01", "2027-10-26", False))


    def test_recurrente_biennale(self):
        rec = [{"nom": "Y", "lien": "https://y.org", "ouverture": "2026-02-01", "cloture": "2026-05-10",
                "verifie": True, "domaine": "Production animale", "tous_les_n_ans": 2}]
        b = cb.recurrentes(rec, AUJ)[0]
        self.assertEqual((b["ouverture"], b["cloture"], b["score"]), ("2028-02-01", "2028-05-10", 3))

    def test_recurrentes_json_valide(self):
        data = json.loads((Path(__file__).resolve().parent.parent / "recurrentes.json").read_text(encoding="utf-8"))
        for r in data:
            self.assertTrue(r["nom"] and r["lien"].startswith("https://"), r)
            for k in ("ouverture", "cloture"):
                if r.get(k): date.fromisoformat(r[k])


class Programme(unittest.TestCase):
    def test_main_hors_ligne(self):
        racine = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as d:
            os.chdir(d)
            Path("feeds.txt").write_text("https://a/feed\nhttps://b/feed\n")
            Path("recurrentes.json").write_text((racine / "recurrentes.json").read_text(encoding="utf-8"), encoding="utf-8")
            with mock.patch.object(cb, "telecharger", side_effect=[ATOM_GOOGLE, RSS]):
                cb.main(AUJ)
            data = json.loads(Path("bourses.json").read_text(encoding="utf-8"))
            self.assertTrue(any(b["type"] == "recurrente" for b in data))
            self.assertEqual(sum(b["type"] == "veille" for b in data), 3)
            # Si aucun flux ne répond, le fichier existant n'est pas écrasé.
            avant = Path("bourses.json").read_text()
            with mock.patch.object(cb, "telecharger", side_effect=OSError("réseau")):
                with self.assertRaises(SystemExit):
                    cb.main(AUJ)
            self.assertEqual(Path("bourses.json").read_text(), avant)
            os.chdir(racine)


if __name__ == "__main__":
    unittest.main()
