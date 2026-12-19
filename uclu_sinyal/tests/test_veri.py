import csv
import io
import json
import tempfile
import unittest
from pathlib import Path

from uclu_sinyal.ozellikler import ZORUNLU_ALANLAR
from uclu_sinyal.veri import (
    VeriHatasi,
    anlik_goruntuleri_yukle,
    kayitlari_yukle,
    ozet,
)


def _kayit(mid="M1", **ek):
    kayit = {
        "match_id": mid,
        "kickoff": "2026-01-01T19:00:00+03:00",
        "home_team": "Ev",
        "away_team": "Dep",
    }
    kayit.update(ek)
    return kayit


def _csv_yaz(satirlar):
    buf = io.StringIO()
    yazici = csv.writer(buf)
    for satir in satirlar:
        yazici.writerow(satir)
    return buf.getvalue()


def _xlsx_yaz(yol, satirlar):
    from openpyxl import Workbook

    kitap = Workbook()
    sayfa = kitap.active
    for satir in satirlar:
        sayfa.append(satir)
    kitap.save(yol)
    return yol


class VeriJSONTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dizin = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _yaz(self, ad, icerik):
        yol = self.dizin / ad
        yol.write_text(icerik, encoding="utf-8")
        return yol

    def test_json_liste_koku(self):
        yol = self._yaz("k.json", json.dumps([_kayit("M1"), _kayit("M2")]))
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(len(kayitlar), 2)
        self.assertEqual([k["match_id"] for k in kayitlar], ["M1", "M2"])
        self.assertEqual(kayitlar[0]["home_team"], "Ev")

    def test_json_sozluk_koku_anahtarlar(self):
        for anahtar in ("kayitlar", "records", "matches", "maclar"):
            yol = self._yaz(f"{anahtar}.json", json.dumps({anahtar: [_kayit("M1")]}))
            kayitlar = kayitlari_yukle(yol)
            self.assertEqual(len(kayitlar), 1)
            self.assertEqual(kayitlar[0]["match_id"], "M1")

    def test_json_tek_sozluk(self):
        yol = self._yaz("tek.json", json.dumps(_kayit("M1")))
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(len(kayitlar), 1)
        self.assertEqual(kayitlar[0]["match_id"], "M1")

    def test_jsonl(self):
        yol = self._yaz("k.jsonl", "\n".join(json.dumps(_kayit(f"M{i}")) for i in range(3)) + "\n")
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(len(kayitlar), 3)

    def test_dizin_tarama(self):
        self._yaz("a.json", json.dumps([_kayit("M1")]))
        self._yaz("b.jsonl", json.dumps(_kayit("M2")) + "\n")
        kayitlar = kayitlari_yukle(self.dizin)
        self.assertEqual(sorted(k["match_id"] for k in kayitlar), ["M1", "M2"])

    def test_ozet(self):
        kayitlar = [_kayit("M1", veri_turu="TEST", results={"MS_1X2": "HOME"})]
        yol = self._yaz("k.json", json.dumps(kayitlar))
        yuklenen = kayitlari_yukle(yol)
        o = ozet(yuklenen)
        self.assertEqual(o["kayit_sayisi"], 1)
        self.assertEqual(o["veri_turleri"], {"TEST": 1})
        self.assertEqual(o["pazarlar"], ["MS_1X2"])


class VeriCSVTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dizin = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _yaz(self, ad, icerik):
        yol = self.dizin / ad
        yol.write_text(icerik, encoding="utf-8")
        return yol

    def test_csv_temel(self):
        icerik = _csv_yaz([
            ["match_id", "kickoff", "home_team", "away_team"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep"],
        ])
        yol = self._yaz("k.csv", icerik)
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(len(kayitlar), 1)
        self.assertEqual(kayitlar[0]["match_id"], "M1")

    def test_csv_json_alan(self):
        features = {ad: 1.0 for ad in ZORUNLU_ALANLAR}
        icerik = _csv_yaz([
            ["match_id", "kickoff", "home_team", "away_team", "features"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", json.dumps(features)],
        ])
        yol = self._yaz("k.csv", icerik)
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(kayitlar[0]["features"], features)

    def test_csv_json_suffix(self):
        icerik = _csv_yaz([
            ["match_id", "kickoff", "home_team", "away_team", "features_json"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", json.dumps({ad: 1.0 for ad in ZORUNLU_ALANLAR})],
        ])
        yol = self._yaz("k.csv", icerik)
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(set(kayitlar[0]["features"]), set(ZORUNLU_ALANLAR))
        self.assertNotIn("features_json", kayitlar[0])

    def test_csv_results_ve_shots(self):
        shots = [{"takim": "HOME", "xg": 0.2}]
        icerik = _csv_yaz([
            ["match_id", "kickoff", "home_team", "away_team", "results", "shots"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", json.dumps({"MS_1X2": "HOME"}), json.dumps(shots)],
        ])
        yol = self._yaz("k.csv", icerik)
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(kayitlar[0]["results"], {"MS_1X2": "HOME"})
        self.assertEqual(kayitlar[0]["shots"], shots)

    def test_csv_bos_satir_atlanir(self):
        icerik = _csv_yaz([
            ["match_id", "kickoff", "home_team", "away_team"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep"],
            [],
        ])
        yol = self._yaz("k.csv", icerik)
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(len(kayitlar), 1)


class VeriXLSXTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dizin = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _yaz(self, ad, satirlar):
        return _xlsx_yaz(self.dizin / ad, satirlar)

    def test_xlsx_temel(self):
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep"],
            ["M2", "2026-01-02T19:00:00+03:00", "Ev2", "Dep2"],
        ])
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual([k["match_id"] for k in kayitlar], ["M1", "M2"])
        self.assertEqual(kayitlar[0]["home_team"], "Ev")

    def test_xlsx_json_alan(self):
        features = {ad: 1.0 for ad in ZORUNLU_ALANLAR}
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team", "features"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", json.dumps(features)],
        ])
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(kayitlar[0]["features"], features)

    def test_xlsx_json_suffix_results_ve_shots(self):
        shots = [{"takim": "HOME", "xg": 0.2}]
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team", "results_json", "shots_json"],
            [
                "M1",
                "2026-01-01T19:00:00+03:00",
                "Ev",
                "Dep",
                json.dumps({"MS_1X2": "HOME"}),
                json.dumps(shots),
            ],
        ])
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(kayitlar[0]["results"], {"MS_1X2": "HOME"})
        self.assertEqual(kayitlar[0]["shots"], shots)
        self.assertNotIn("results_json", kayitlar[0])

    def test_xlsx_bos_satir_ve_bos_hucre_atlanir(self):
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team", "veri_turu"],
            [None, None, None, None, None],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", None],
        ])
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(len(kayitlar), 1)
        self.assertNotIn("veri_turu", kayitlar[0])

    def test_xlsx_baslik_bosluklari_temizlenir(self):
        yol = self._yaz("k.xlsx", [
            [" match_id ", "kickoff", "home_team", "away_team"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep"],
        ])
        kayitlar = kayitlari_yukle(yol)
        self.assertEqual(kayitlar[0]["match_id"], "M1")

    def test_xlsx_dizin_tarama(self):
        self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep"],
        ])
        kayitlar = kayitlari_yukle(self.dizin)
        self.assertEqual([k["match_id"] for k in kayitlar], ["M1"])

    def test_xlsx_ozet(self):
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team", "veri_turu"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", "ARSIV"],
        ])
        o = ozet(kayitlari_yukle(yol))
        self.assertEqual(o["kayit_sayisi"], 1)
        self.assertEqual(o["veri_turleri"], {"ARSIV": 1})

    def test_xlsx_anlik_goruntu(self):
        yol = self._yaz("a.xlsx", [
            ["source", "match_id", "market"],
            ["bet365", "M1", "MS_1X2"],
        ])
        sonuc = anlik_goruntuleri_yukle(yol)
        self.assertEqual(len(sonuc), 1)
        self.assertEqual(sonuc[0]["source"], "bet365")

    def test_xlsx_bozuk_dosya(self):
        yol = self.dizin / "bozuk.xlsx"
        yol.write_text("bu bir xlsx değil", encoding="utf-8")
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_xlsx_gecersiz_json_alan(self):
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team", "features"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", "{bozuk"],
        ])
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_xlsx_bos_sayfa(self):
        yol = self._yaz("bos.xlsx", [])
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_xlsx_kickoff_saat_dilimsiz(self):
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team"],
            ["M1", "2026-01-01T19:00:00", "Ev", "Dep"],
        ])
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_xlsx_match_id_eksik(self):
        yol = self._yaz("k.xlsx", [
            ["match_id", "kickoff", "home_team", "away_team"],
            [None, "2026-01-01T19:00:00+03:00", "Ev", "Dep"],
        ])
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)


class VeriGecersizTestleri(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dizin = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _yaz(self, ad, icerik):
        yol = self.dizin / ad
        yol.write_text(icerik, encoding="utf-8")
        return yol

    def test_yol_yok(self):
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(self.dizin / "yok.json")

    def test_desteklenmeyen_uzanti(self):
        yol = self._yaz("k.txt", "x")
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_bos_dosya_listesi(self):
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(self.dizin)

    def test_json_koku_gecersiz(self):
        yol = self._yaz("k.json", "42")
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_json_gecersiz_sozdizimi(self):
        yol = self._yaz("k.json", "{bozuk")
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_json_oge_sozluk_degil(self):
        yol = self._yaz("k.json", json.dumps([1, 2]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_jsonl_satir_sozluk_degil(self):
        yol = self._yaz("k.jsonl", "42\n")
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_jsonl_gecersiz_satir(self):
        yol = self._yaz("k.jsonl", "{bozuk\n")
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_match_id_eksik(self):
        yol = self._yaz("k.json", json.dumps([{"kickoff": "2026-01-01T19:00:00+03:00", "home_team": "A", "away_team": "B"}]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_kickoff_saat_dilimsiz(self):
        yol = self._yaz("k.json", json.dumps([_kayit("M1", kickoff="2026-01-01T19:00:00")]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_home_team_eksik(self):
        kayit = _kayit("M1")
        del kayit["home_team"]
        yol = self._yaz("k.json", json.dumps([kayit]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_yinelenen_match_id(self):
        yol = self._yaz("k.json", json.dumps([_kayit("M1"), _kayit("M1")]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_features_eksik_zorunlu(self):
        kayit = _kayit("M1", features={"home_elo": 1.0})
        yol = self._yaz("k.json", json.dumps([kayit]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_results_gecersiz_pazar(self):
        kayit = _kayit("M1", results={"BILINMEYEN": "HOME"})
        yol = self._yaz("k.json", json.dumps([kayit]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_results_gecersiz_sonuc(self):
        kayit = _kayit("M1", results={"MS_1X2": "BERABERLIK"})
        yol = self._yaz("k.json", json.dumps([kayit]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_shot_takim_gecersiz(self):
        kayit = _kayit("M1", shots=[{"takim": "ORTA", "xg": 0.2}])
        yol = self._yaz("k.json", json.dumps([kayit]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_shot_xg_aralik_disi(self):
        kayit = _kayit("M1", shots=[{"takim": "HOME", "xg": 1.5}])
        yol = self._yaz("k.json", json.dumps([kayit]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_shot_geometri_eksik(self):
        kayit = _kayit("M1", shots=[{"takim": "HOME"}])
        yol = self._yaz("k.json", json.dumps([kayit]))
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_csv_json_gecersiz(self):
        icerik = _csv_yaz([
            ["match_id", "kickoff", "home_team", "away_team", "features"],
            ["M1", "2026-01-01T19:00:00+03:00", "Ev", "Dep", "{bozuk"],
        ])
        yol = self._yaz("k.csv", icerik)
        with self.assertRaises(VeriHatasi):
            kayitlari_yukle(yol)

    def test_anlik_gecersiz_kaynak(self):
        snap = {"source": "bet365", "match_id": "M1", "market": "MS_1X2"}
        yol = self._yaz("a.json", json.dumps([snap]))
        with self.assertRaises(VeriHatasi):
            anlik_goruntuleri_yukle(yol, kaynak="polymarket")

    def test_anlik_gecersiz_pazar(self):
        snap = {"source": "bet365", "match_id": "M1", "market": "BILINMEYEN"}
        yol = self._yaz("a.json", json.dumps([snap]))
        with self.assertRaises(VeriHatasi):
            anlik_goruntuleri_yukle(yol)

    def test_anlik_match_id_eksik(self):
        snap = {"source": "bet365", "market": "MS_1X2"}
        yol = self._yaz("a.json", json.dumps([snap]))
        with self.assertRaises(VeriHatasi):
            anlik_goruntuleri_yukle(yol)

    def test_anlik_yukleme_basarili(self):
        snap = {"source": "bet365", "match_id": "M1", "market": "MS_1X2"}
        yol = self._yaz("a.json", json.dumps([snap]))
        sonuc = anlik_goruntuleri_yukle(yol)
        self.assertEqual(len(sonuc), 1)


if __name__ == "__main__":
    unittest.main()
