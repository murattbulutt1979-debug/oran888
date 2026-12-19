"""canli_oran testleri (ağ isteği yapılmaz)."""

import unittest
from datetime import datetime, timezone

from canli_oran.site888 import (
    Site888Hatasi,
    mac_durumu,
    sayfa_url,
    sirket_oranlari,
    tum_sirketler,
)

UTC = timezone.utc
SIMDI = datetime(2026, 12, 19, 14, 0, tzinfo=UTC)
MAC_NO = "3030270"

# 19.12.2026 tarihinde fb.888scoreonline.net/oddscomp.aspx?id=3030270
# sayfasından alınan gerçek yapı (değerler gerçektir).
S888_HTML = """
<TABLE class=oddstable>
<TR align=center class='scoretitle'><TD height='25' colspan=13>[Turkey 1. Lig]&nbsp;&nbsp;12-20-2026 00:00&nbsp;&nbsp;Karagumruk(H) &nbsp; <font color=yellow>VS</font> &nbsp; Bodrumspor</TD></TR>
<TR align=center class='Leaguestitle' height=25><TD width='15%'><b>Company</b></TD><TD colspan='4'><b>1x2 Odds</b></TD><TD colspan='3'><b>Handicap Odds</b></TD><TD colspan='3'><b>Over/Under Odds</b></TD></TR>
<TR align=center class='b1'><TD width='12%' height=25>Bet365</TD>
<TD width='8%'>1.80<br><span class=up>1.95</span></TD>
<TD width='8%'>3.40<br><span class=down>3.30</span></TD>
<TD width='8%'>4.00<br><span class=down>3.50</span></TD>
<TD width='9%'>90.8%</TD>
<TD width='8%'>0.83<br><span class=down>0.78</span></TD>
<TD width='8%'>0.5<br><span class=down>0/0.5</span></TD>
<TD width='8%'>0.98<br><span class=up>1.03</span></TD>
<TD width='8%'>0.95<br><span class=down>0.85</span></TD>
<TD width='8%'>2.5<br><span class=>2.5</span></TD>
<TD width='8%'>0.85<br><span class=up>0.95</span></TD></TR>
<TR align=center class='b2'><TD width='12%' height=25>Crown <font color=red>Live</font></TD>
<TD width='8%'>1.82<br><span class=up>2.04</span></TD>
<TD width='8%'>3.50<br><span class=down>3.40</span></TD>
<TD width='8%'>3.75<br><span class=down>2.97</span></TD>
<TD width='9%'>89.2%</TD>
<TD width='8%'>0.82<br><span class=down>0.80</span></TD>
<TD width='8%'>0.5<br><span class=down>0/0.5</span></TD>
<TD width='8%'>1.00<br><span class=up>1.02</span></TD>
<TD width='8%'>0.95<br><span class=down>0.80</span></TD>
<TD width='8%'>2.5<br><span class=>2.5</span></TD>
<TD width='8%'>0.85<br><span class=up>1.00</span></TD></TR>
</TABLE>
"""

S888_HTML_225 = S888_HTML.replace("2.5<br><span class=>2.5</span>", "2.25<br><span class=>2.25</span>")

NG_DURUM = "<script>var _matchInfo = { sId: parseInt('3030270'), state: parseInt('{state}'), };</script>"


def _istekci(state: str = "0", html: str = S888_HTML):
    def cek(url):
        if "oddscomp.aspx" in url:
            return html
        return NG_DURUM.replace("{state}", state)
    return cek


class CanliOranTestleri(unittest.TestCase):
    def test_sayfa_url_ve_mac_no_dogrulama(self):
        self.assertEqual(sayfa_url("3030270"), "http://fb.888scoreonline.net/oddscomp.aspx?id=3030270")
        with self.assertRaises(Site888Hatasi):
            sirket_oranlari("abc", istekci=_istekci())
        with self.assertRaises(Site888Hatasi):
            sirket_oranlari("", istekci=_istekci())

    def test_baslik_ve_gercek_oranlar(self):
        ozet = sirket_oranlari(MAC_NO, istekci=_istekci(), simdi=SIMDI)
        self.assertEqual(ozet["kaynak"], "888scoreonline")
        self.assertEqual(ozet["site"], "http://fb.888scoreonline.net")
        self.assertEqual(ozet["source_ref"], "http://fb.888scoreonline.net/oddscomp.aspx?id=3030270")
        self.assertEqual(ozet["lig"], "Turkey 1. Lig")
        self.assertEqual(ozet["baslama_metni"], "12-20-2026 00:00")
        self.assertEqual(ozet["ev_sahibi"], "Karagumruk")
        self.assertEqual(ozet["deplasman"], "Bodrumspor")
        self.assertTrue(ozet["sirket_bulundu"])
        self.assertEqual(ozet["sirket_sayisi"], 2)
        self.assertFalse(ozet["canli_isareti"])
        self.assertEqual(ozet["mac_durumu"], {"state": 0, "aciklama": "BASLAMADI", "prematch": True})

        ms = ozet["pazarlar"]["MS_1X2"]
        self.assertEqual(ms["acilis"], {"HOME": 1.80, "DRAW": 3.40, "AWAY": 4.00})
        self.assertEqual(ms["guncel"], {"HOME": 1.95, "DRAW": 3.30, "AWAY": 3.50})

        # Alt/Üst Hong Kong oranıdır; ondalık = değer + 1.
        au = ozet["pazarlar"]["AU_2_5"]
        self.assertEqual(au["acilis"], {"OVER": 1.95, "UNDER": 1.85})
        self.assertEqual(au["guncel"], {"OVER": 1.85, "UNDER": 1.95})

    def test_crown_ve_canli_isareti(self):
        ozet = sirket_oranlari(MAC_NO, sirket="Crown", istekci=_istekci(), simdi=SIMDI)
        self.assertTrue(ozet["sirket_bulundu"])
        self.assertTrue(ozet["canli_isareti"])
        self.assertEqual(ozet["sirket"], "Crown")
        self.assertEqual(ozet["pazarlar"]["MS_1X2"]["guncel"], {"HOME": 2.04, "DRAW": 3.40, "AWAY": 2.97})

    def test_cizgi_2_5_degilse_alt_ust_verilmez(self):
        ozet = sirket_oranlari(MAC_NO, istekci=_istekci(html=S888_HTML_225), simdi=SIMDI)
        self.assertIsNone(ozet["pazarlar"]["AU_2_5"])

    def test_mac_durumu(self):
        durum = mac_durumu(MAC_NO, istekci=_istekci(state="0"))
        self.assertTrue(durum["prematch"])
        for state, aciklama in (("-1", "BITTI"), ("3", "OYUNDA_VEYA_BASLADI")):
            durum = mac_durumu(MAC_NO, istekci=_istekci(state=state))
            self.assertFalse(durum["prematch"])
            self.assertEqual(durum["aciklama"], aciklama)

    def test_durum_okunamazsa_prematch_sayilmaz(self):
        def cek(url):
            if "oddscomp.aspx" in url:
                return S888_HTML
            return "<html>durum yok</html>"
        ozet = sirket_oranlari(MAC_NO, istekci=cek, simdi=SIMDI)
        self.assertIsNone(ozet["mac_durumu"]["state"])
        self.assertFalse(ozet["mac_durumu"]["prematch"])

    def test_olmayan_sirket_ve_bos_sayfa(self):
        ozet = sirket_oranlari(MAC_NO, sirket="YokBoyleSirket", istekci=_istekci(), simdi=SIMDI)
        self.assertFalse(ozet["sirket_bulundu"])
        self.assertIsNone(ozet["pazarlar"]["MS_1X2"])
        with self.assertRaises(Site888Hatasi):
            sirket_oranlari(MAC_NO, istekci=lambda url: "")
        with self.assertRaises(Site888Hatasi):
            sirket_oranlari(MAC_NO, istekci=lambda url: "   ")

    def test_tum_sirketler(self):
        veri = tum_sirketler(MAC_NO, istekci=_istekci(), simdi=SIMDI)
        self.assertEqual(veri["sirket_sayisi"], 2)
        adlar = [s["sirket"] for s in veri["sirketler"]]
        self.assertEqual(adlar, ["Bet365", "Crown"])
        self.assertEqual(veri["sirketler"][0]["MS_1X2"]["guncel"]["HOME"], 1.95)
        self.assertTrue(veri["sirketler"][1]["canli_isareti"])

    def test_saat_dilimi_zorunlu(self):
        with self.assertRaises(ValueError):
            sirket_oranlari(MAC_NO, simdi=datetime(2026, 12, 19, 14, 0), istekci=_istekci())
        with self.assertRaises(ValueError):
            tum_sirketler(MAC_NO, simdi=datetime(2026, 12, 19, 14, 0), istekci=_istekci())


if __name__ == "__main__":
    unittest.main()
