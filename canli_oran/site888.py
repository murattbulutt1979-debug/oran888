"""888scoreonline oran karşılaştırma sitesinden canlı oran okuma.

Sayfa: ``http://fb.888scoreonline.net/oddscomp.aspx?id=<maç no>``.
Site yalnız HTTP çalışır. Sayfa gzip sıkıştırılmış HTML döndürür ve oranlar
HTML tablolarındadır. Her oran hücresinde üstteki değer açılış (ilk) oranı,
``<span>`` içindeki değer güncel orandır.

Maç numarası NowGoal numarasıyla aynıdır. Maçın başlayıp başlamadığı bu
sayfada yazmaz; durum NowGoal maç sayfasındaki ``state`` alanından okunur
(``0`` = başlamadı). Durum okunamazsa oran maç öncesi sayılmaz.

1X2 oranları ondalıktır. Alt/Üst oranları Hong Kong oranıdır (ondalık =
değer + 1). Desteklenen pazarlar: ``MS_1X2`` ve çizgi tam 2.5 ise ``AU_2_5``.
Bu proje yalnız standart kütüphaneyi kullanır.
"""

from __future__ import annotations

import gzip
import html as html_mod
import math
import re
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

S888_TABAN = "http://fb.888scoreonline.net"
S888_YOL = "/oddscomp.aspx"
NOWGOAL_MAC_TABAN = "https://live.nowgoal.life/over-under-odds"
S888_SIRKET = "Bet365"
DESTEKLENEN_PAZARLAR = ("MS_1X2", "AU_2_5")

_HAVA_BASLIKLARI = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "tr,en;q=0.8",
}

_ISTEKCI = Callable[[str], str]


class Site888Hatasi(ValueError):
    """Site sayfası okunamadı veya beklenen biçimde değil."""


def _mac_no_dogrula(match_id: Any) -> str:
    metin = str(match_id).strip()
    if not metin.isdigit():
        raise Site888Hatasi(f"maç numarası sayı olmalı: {match_id!r}")
    return metin


def sayfa_url(match_id: str | int, *, taban: str = S888_TABAN) -> str:
    mid = _mac_no_dogrula(match_id)
    return f"{taban}{S888_YOL}?{urlencode({'id': mid})}"


def durum_url(match_id: str | int, *, taban: str = NOWGOAL_MAC_TABAN) -> str:
    mid = _mac_no_dogrula(match_id)
    return f"{taban.rstrip('/')}/{mid}"


def _istek_metni(url: str, *, zaman_asimi: float = 20.0) -> str:
    basliklar = dict(_HAVA_BASLIKLARI)
    basliklar["Referer"] = S888_TABAN + "/"
    istek = Request(url, headers=basliklar)
    try:
        with urlopen(istek, timeout=zaman_asimi) as yanit:
            ham = yanit.read()
    except (URLError, OSError, TimeoutError) as exc:
        raise Site888Hatasi(f"Siteye ulaşılamadı: {url}: {exc}") from exc
    # Sunucu istek başlığından bağımsız olarak gzip gönderebiliyor.
    if ham[:2] == b"\x1f\x8b":
        try:
            ham = gzip.decompress(ham)
        except OSError as exc:
            raise Site888Hatasi(f"Gzip yanıtı açılamadı: {url}: {exc}") from exc
    return ham.decode("utf-8", errors="replace")


def _temizle(parca: str) -> str:
    metin = re.sub(r"<[^>]+>", " ", parca)
    metin = html_mod.unescape(metin).replace("\xa0", " ")
    return re.sub(r"\s+", " ", metin).strip()


def _sayi(metin: str) -> float | None:
    metin = metin.strip().replace(",", ".")
    if not metin:
        return None
    try:
        deger = float(metin)
    except ValueError:
        return None
    if not math.isfinite(deger):
        return None
    return deger


def _baslik_coz(html: str) -> dict[str, str | None]:
    eslesme = re.search(
        r"<tr[^>]*class=['\"]scoretitle['\"][^>]*>\s*<td[^>]*>(.*?)</td>",
        html, re.S | re.I,
    )
    if not eslesme:
        return {"lig": None, "baslama_metni": None, "ev_sahibi": None, "deplasman": None}
    metin = _temizle(eslesme.group(1))
    kaliplar = (
        r"^\[(?P<lig>[^\]]+)\]\s+(?P<zaman>\d{2}-\d{2}-\d{4}\s+\d{2}:\d{2})\s+(?P<ev>.+?)\s+VS\s+(?P<dep>.+?)\s*$",
        r"^(?P<lig>.*?)\s+(?P<zaman>\d{2}-\d{2}-\d{4}\s+\d{2}:\d{2})\s+(?P<ev>.+?)\s+VS\s+(?P<dep>.+?)\s*$",
    )
    for kalip in kaliplar:
        m = re.match(kalip, metin, re.I)
        if m:
            ev = re.sub(r"\s*\(H\)\s*$", "", m.group("ev"), flags=re.I).strip()
            return {
                "lig": (m.group("lig") or "").strip(" []") or None,
                "baslama_metni": m.group("zaman"),
                "ev_sahibi": ev or None,
                "deplasman": m.group("dep").strip() or None,
            }
    return {"lig": None, "baslama_metni": None, "ev_sahibi": None, "deplasman": None, "ham_baslik": metin}


def _hucre_coz(td_html: str) -> tuple[str | None, str | None]:
    """Bir oran hücresini (ilk, güncel) metin çiftine çevirir."""
    parcalar = re.split(r"<br\s*/?>", td_html, maxsplit=1, flags=re.I)
    ilk = _temizle(parcalar[0])
    if len(parcalar) > 1:
        m = re.search(r"<span[^>]*>(.*?)</span>", parcalar[1], re.S | re.I)
        guncel = _temizle(m.group(1) if m else parcalar[1])
    else:
        guncel = ilk
    if not ilk and not guncel:
        return None
    return (ilk or guncel, guncel or ilk)


def _uc_sayi(cell_metinleri: list[tuple[str | None, str | None]]) -> tuple[dict[str, float] | None, dict[str, float] | None]:
    """1X2 hücrelerini açılış ve güncel ondalık oranlara çevirir."""
    if len(cell_metinleri) != 3:
        return None, None
    anahtarlar = ("HOME", "DRAW", "AWAY")
    acilis: dict[str, float] = {}
    guncel: dict[str, float] = {}
    for anahtar, (ilk, son) in zip(anahtarlar, cell_metinleri):
        i = _sayi(ilk or "")
        g = _sayi(son or "")
        if i is None or g is None or i <= 1.0 or g <= 1.0:
            break
        acilis[anahtar] = i
        guncel[anahtar] = g
    if len(acilis) != 3 or len(guncel) != 3:
        return None, None
    return acilis, guncel


def _alt_ust_2_5(cell_metinleri: list[tuple[str | None, str | None]]) -> tuple[dict[str, float] | None, dict[str, float] | None]:
    """Alt/Üst hücrelerini (üst, çizgi, alt) 2.5 çizgisi için ondalığa çevirir."""
    if len(cell_metinleri) != 3:
        return None, None
    (ust_i, ust_g), (cizgi_i, cizgi_g), (alt_i, alt_g) = cell_metinleri
    cizgi_ilk = _sayi(cizgi_i or "")
    cizgi_guncel = _sayi(cizgi_g or "")
    if cizgi_guncel is None or abs(cizgi_guncel - 2.5) > 1e-9:
        return None, None
    u = _sayi(ust_g or "")
    a = _sayi(alt_g or "")
    if u is None or a is None or u <= 0.0 or a <= 0.0:
        guncel = None
    else:
        aday = {"OVER": u + 1.0, "UNDER": a + 1.0}
        guncel = aday if all(v > 1.0 for v in aday.values()) else None
    acilis = None
    if cizgi_ilk is not None and abs(cizgi_ilk - 2.5) <= 1e-9:
        ui = _sayi(ust_i or "")
        ai = _sayi(alt_i or "")
        if ui is not None and ai is not None and ui > 0.0 and ai > 0.0:
            aday_i = {"OVER": ui + 1.0, "UNDER": ai + 1.0}
            if all(v > 1.0 for v in aday_i.values()):
                acilis = aday_i
    return acilis, guncel


def _sirket_satirlari(html: str) -> list[dict[str, Any]]:
    satirlar: list[dict[str, Any]] = []
    for m in re.finditer(r"<tr[^>]*class=['\"]b[12]['\"][^>]*>(.*?)</tr>", html, re.S | re.I):
        hucreler = re.findall(r"<td[^>]*>(.*?)</td>", m.group(1), re.S | re.I)
        if len(hucreler) < 11:
            continue
        sirket_ham = _temizle(hucreler[0])
        if not sirket_ham:
            continue
        canli = bool(re.search(r"\bLive\b", sirket_ham, re.I))
        sirket = re.sub(r"\s+Live\s*$", "", sirket_ham, flags=re.I).strip()
        if not sirket:
            continue
        # Sütunlar: şirket, 1X2 (3), iade yüzdesi (1), handikap (3), alt/üst (3).
        hucre_metinleri = [_hucre_coz(h) for h in hucreler[1:11]]
        if any(h is None for h in hucre_metinleri):
            continue
        degerler = [h for h in hucre_metinleri if h is not None]
        ms_acilis, ms_guncel = _uc_sayi(degerler[0:3])
        au_acilis, au_guncel = _alt_ust_2_5(degerler[7:10])
        satirlar.append({
            "sirket": sirket,
            "canli_isareti": canli,
            "MS_1X2": {"acilis": ms_acilis, "guncel": ms_guncel} if ms_guncel is not None else None,
            "AU_2_5": {"acilis": au_acilis, "guncel": au_guncel} if au_guncel is not None else None,
        })
    return satirlar


def mac_durumu(
    match_id: str | int,
    *,
    zaman_asimi: float = 20.0,
    istekci: _ISTEKCI | None = None,
) -> dict[str, Any]:
    """Maç durumunu NowGoal maç sayfasındaki ``state`` alanından okur."""
    mid = _mac_no_dogrula(match_id)
    cek = istekci or _istek_metni
    try:
        html = cek(durum_url(mid))
    except Site888Hatasi:
        return {"state": None, "aciklama": "BILINMIYOR", "prematch": False}
    m = re.search(r"state:\s*parseInt\(\s*['\"](-?\d+)['\"]\s*\)", html) or re.search(
        r"\bstate\s*[:=]\s*(-?\d+)", html
    )
    state = int(m.group(1)) if m else None
    if state == 0:
        aciklama, prematch = "BASLAMADI", True
    elif state == -1:
        aciklama, prematch = "BITTI", False
    elif state is None:
        aciklama, prematch = "BILINMIYOR", False
    else:
        aciklama, prematch = "OYUNDA_VEYA_BASLADI", False
    return {"state": state, "aciklama": aciklama, "prematch": prematch}


def sirket_oranlari(
    match_id: str | int,
    *,
    sirket: str = S888_SIRKET,
    taban: str = S888_TABAN,
    zaman_asimi: float = 20.0,
    istekci: _ISTEKCI | None = None,
    simdi: datetime | None = None,
) -> dict[str, Any]:
    """Site sayfasından bir şirketin açılış ve güncel oranlarını okur."""
    an = simdi or datetime.now(timezone.utc)
    if an.tzinfo is None:
        raise ValueError("simdi saat dilimli olmalı")
    an = an.astimezone(timezone.utc)
    mid = _mac_no_dogrula(match_id)
    cek = istekci or _istek_metni
    url = sayfa_url(mid, taban=taban)
    html = cek(url)
    if not isinstance(html, str) or not html.strip():
        raise Site888Hatasi("888scoreonline sayfası boş döndü")
    satirlar = _sirket_satirlari(html)
    baslik = _baslik_coz(html)

    hedef = sirket.strip().lower()
    bulunan = next((s for s in satirlar if s["sirket"].lower() == hedef), None)
    durum = mac_durumu(mid, zaman_asimi=zaman_asimi, istekci=istekci)
    pazarlar: dict[str, Any] = {
        "MS_1X2": bulunan["MS_1X2"] if bulunan else None,
        "AU_2_5": bulunan["AU_2_5"] if bulunan else None,
    }
    return {
        "kaynak": "888scoreonline",
        "site": taban,
        "source_ref": url,
        "match_id": mid,
        "sirket": sirket,
        "cekim_zamani": an.isoformat(),
        "lig": baslik.get("lig"),
        "baslama_metni": baslik.get("baslama_metni"),
        "ev_sahibi": baslik.get("ev_sahibi"),
        "deplasman": baslik.get("deplasman"),
        "mac_durumu": durum,
        "sirket_bulundu": bulunan is not None,
        "sirket_sayisi": len(satirlar),
        "canli_isareti": bool(bulunan and bulunan.get("canli_isareti")),
        "pazarlar": pazarlar,
    }


def tum_sirketler(
    match_id: str | int,
    *,
    taban: str = S888_TABAN,
    zaman_asimi: float = 20.0,
    istekci: _ISTEKCI | None = None,
    simdi: datetime | None = None,
) -> dict[str, Any]:
    """Sayfadaki tüm şirketlerin 1X2 ve 2.5 alt/üst oranlarını döndürür."""
    an = simdi or datetime.now(timezone.utc)
    if an.tzinfo is None:
        raise ValueError("simdi saat dilimli olmalı")
    an = an.astimezone(timezone.utc)
    mid = _mac_no_dogrula(match_id)
    cek = istekci or _istek_metni
    url = sayfa_url(mid, taban=taban)
    html = cek(url)
    if not isinstance(html, str) or not html.strip():
        raise Site888Hatasi("888scoreonline sayfası boş döndü")
    satirlar = _sirket_satirlari(html)
    baslik = _baslik_coz(html)
    durum = mac_durumu(mid, zaman_asimi=zaman_asimi, istekci=istekci)
    return {
        "kaynak": "888scoreonline",
        "site": taban,
        "source_ref": url,
        "match_id": mid,
        "cekim_zamani": an.isoformat(),
        "lig": baslik.get("lig"),
        "baslama_metni": baslik.get("baslama_metni"),
        "ev_sahibi": baslik.get("ev_sahibi"),
        "deplasman": baslik.get("deplasman"),
        "mac_durumu": durum,
        "sirket_sayisi": len(satirlar),
        "sirketler": satirlar,
    }
