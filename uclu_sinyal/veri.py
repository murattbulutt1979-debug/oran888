"""Yerel gerçek veri yükleme ve şema doğrulama.

Bu modül ağdan veri çekmez. Yerel JSON, JSONL, CSV ve XLSX dosyalarından
maç kayıtları ile Bet365/Polymarket anlık görüntüleri okur ve şemayı doğrular.
Sahte sağlayıcı veya sahte veri eklemez.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import __version__
from .dogrulama import kickoff_zamani
from .ozellikler import ZORUNLU_ALANLAR
from .pazar import PAZARLAR
from .xg import TAKIMLAR, XGVeriHatasi, sut_geometrisi


class VeriHatasi(ValueError):
    """Yerel veri dosyası veya şeması geçersiz."""


KAYIT_UZANTILARI = (".json", ".jsonl", ".csv", ".xlsx")
JSON_ALANLAR = ("features", "results", "shots")


def _json_oku_yol(yol: Path) -> Any:
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VeriHatasi(f"JSON okunamadı: {yol}: {exc}") from exc


def _jsonl_oku_yol(yol: Path) -> list[dict[str, Any]]:
    sonuc: list[dict[str, Any]] = []
    try:
        with yol.open("r", encoding="utf-8") as fh:
            for satir_no, satir in enumerate(fh, start=1):
                satir = satir.strip()
                if not satir:
                    continue
                try:
                    obj = json.loads(satir)
                except json.JSONDecodeError as exc:
                    raise VeriHatasi(f"JSONL satır {satir_no} geçersiz: {yol}: {exc}") from exc
                if not isinstance(obj, dict):
                    raise VeriHatasi(f"JSONL satır {satir_no} sözlük değil: {yol}")
                sonuc.append(obj)
    except OSError as exc:
        raise VeriHatasi(f"Dosya okunamadı: {yol}: {exc}") from exc
    return sonuc


def _satir_kaydi(satir: Mapping[str, Any], satir_no: int, etiket: str) -> dict[str, Any] | None:
    """Bir CSV/XLSX satırını kayda çevirir; boş satırda None döner."""
    kayit: dict[str, Any] = {}
    for anahtar, deger in satir.items():
        if anahtar is None:
            continue
        anahtar = str(anahtar).strip()
        if not anahtar or deger is None or str(deger).strip() == "":
            continue
        kayit[anahtar] = deger
    if not kayit:
        return None
    for alan in list(kayit):
        hedef = alan[:-5] if alan.endswith("_json") else alan
        if hedef in JSON_ALANLAR and isinstance(kayit.get(alan), str):
            try:
                kayit[hedef] = json.loads(kayit.pop(alan))
            except json.JSONDecodeError as exc:
                raise VeriHatasi(f"{etiket} satır {satir_no} {alan} JSON değil: {exc}") from exc
    return kayit


def _csv_oku_yol(yol: Path) -> list[dict[str, Any]]:
    sonuc: list[dict[str, Any]] = []
    try:
        with yol.open("r", encoding="utf-8", newline="") as fh:
            okuyucu = csv.DictReader(fh)
            for satir_no, satir in enumerate(okuyucu, start=2):
                kayit = _satir_kaydi(satir, satir_no, "CSV")
                if kayit is not None:
                    sonuc.append(kayit)
    except OSError as exc:
        raise VeriHatasi(f"CSV okunamadı: {yol}: {exc}") from exc
    return sonuc


def _xlsx_oku_yol(yol: Path) -> list[dict[str, Any]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise VeriHatasi("XLSX okumak için openpyxl gerekli: pip install openpyxl") from exc
    try:
        kitap = load_workbook(yol, read_only=True, data_only=True)
    except Exception as exc:
        raise VeriHatasi(f"XLSX okunamadı: {yol}: {exc}") from exc
    try:
        sayfalar = kitap.worksheets
        satirlar = sayfalar[0].iter_rows(values_only=True) if sayfalar else ()
        baslik_satiri = next(iter(satirlar), None)
        if baslik_satiri is None:
            return []
        basliklar = ["" if h is None else str(h).strip() for h in baslik_satiri]
        sonuc: list[dict[str, Any]] = []
        for satir_no, degerler in enumerate(satirlar, start=2):
            satir = {baslik: deger for baslik, deger in zip(basliklar, degerler) if baslik}
            kayit = _satir_kaydi(satir, satir_no, "XLSX")
            if kayit is not None:
                sonuc.append(kayit)
        return sonuc
    except VeriHatasi:
        raise
    except Exception as exc:
        raise VeriHatasi(f"XLSX okunamadı: {yol}: {exc}") from exc
    finally:
        kitap.close()


def _dosya_kayitlari(yol: Path) -> list[dict[str, Any]]:
    uzanti = yol.suffix.lower()
    if uzanti == ".json":
        obj = _json_oku_yol(yol)
        if isinstance(obj, list):
            kayitlar = []
            for i, o in enumerate(obj):
                if not isinstance(o, dict):
                    raise VeriHatasi(f"JSON öğe {i} sözlük değil: {yol}")
                kayitlar.append(o)
            return kayitlar
        if isinstance(obj, dict):
            for anahtar in ("kayitlar", "records", "matches", "maclar"):
                if isinstance(obj.get(anahtar), list):
                    kayitlar = []
                    for i, o in enumerate(obj[anahtar]):
                        if not isinstance(o, dict):
                            raise VeriHatasi(f"JSON öğe {i} sözlük değil: {yol}")
                        kayitlar.append(o)
                    return kayitlar
            return [obj]
        raise VeriHatasi(f"JSON kökü liste veya sözlük olmalı: {yol}")
    if uzanti == ".jsonl":
        return _jsonl_oku_yol(yol)
    if uzanti == ".csv":
        return _csv_oku_yol(yol)
    if uzanti == ".xlsx":
        return _xlsx_oku_yol(yol)
    raise VeriHatasi(f"Desteklenmeyen dosya uzantısı: {yol}")


def _shot_dogrula(shot: Any, kayit_no: Any, sira: int) -> None:
    if not isinstance(shot, Mapping):
        raise VeriHatasi(f"Kayıt {kayit_no}: şut {sira} sözlük değil")
    takim_ham = shot.get("takim", shot.get("team"))
    if takim_ham is None:
        raise VeriHatasi(f"Kayıt {kayit_no}: şut {sira} takim/team yok")
    takim = str(takim_ham).strip().upper()
    eslesme = {"EV": "HOME", "EVSAHIBI": "HOME", "DEPLASMAN": "AWAY", "DEP": "AWAY"}
    takim = eslesme.get(takim, takim)
    if takim not in TAKIMLAR:
        raise VeriHatasi(f"Kayıt {kayit_no}: şut {sira} takımı HOME/AWAY olmalı")
    gol = shot.get("gol", shot.get("goal"))
    if gol is not None and (not isinstance(gol, (bool, int, float)) or float(gol) not in (0.0, 1.0)):
        raise VeriHatasi(f"Kayıt {kayit_no}: şut {sira} gol 0/1 olmalı")
    if shot.get("xg") is not None:
        try:
            xg = float(shot.get("xg"))
        except (TypeError, ValueError) as exc:
            raise VeriHatasi(f"Kayıt {kayit_no}: şut {sira} xg sayı değil") from exc
        if not 0.0 <= xg <= 1.0:
            raise VeriHatasi(f"Kayıt {kayit_no}: şut {sira} xg 0-1 dışında")
        return
    try:
        sut_geometrisi(shot)
    except XGVeriHatasi as exc:
        raise VeriHatasi(f"Kayıt {kayit_no}: şut {sira} geometrisi geçersiz: {exc}") from exc


def kayit_dogrula(kayit: Any, *, kayit_no: Any = None) -> dict[str, Any]:
    """Tek maç kaydını doğrular ve normalize edilmiş kopyasını döndürür."""
    if not isinstance(kayit, Mapping):
        raise VeriHatasi(f"Kayıt {kayit_no}: sözlük değil")
    kid = kayit.get("match_id")
    if not isinstance(kid, str) or not kid.strip():
        raise VeriHatasi(f"Kayıt {kayit_no}: match_id zorunlu ve boş olamaz")
    kid = kid.strip()
    try:
        kickoff = kickoff_zamani(kayit)
    except Exception as exc:
        raise VeriHatasi(f"Kayıt {kid}: geçersiz kickoff: {exc}") from exc
    ev = kayit.get("home_team", kayit.get("ev_sahibi"))
    dep = kayit.get("away_team", kayit.get("deplasman"))
    if not isinstance(ev, str) or not ev.strip():
        raise VeriHatasi(f"Kayıt {kid}: home_team zorunlu")
    if not isinstance(dep, str) or not dep.strip():
        raise VeriHatasi(f"Kayıt {kid}: away_team zorunlu")

    features = kayit.get("features")
    if features is not None:
        if not isinstance(features, Mapping):
            raise VeriHatasi(f"Kayıt {kid}: features sözlük olmalı")
        eksik = [ad for ad in ZORUNLU_ALANLAR if ad not in features or features.get(ad) is None]
        if eksik:
            raise VeriHatasi(f"Kayıt {kid}: zorunlu özellikler eksik: {', '.join(eksik)}")

    results = kayit.get("results")
    if results is not None:
        if not isinstance(results, Mapping):
            raise VeriHatasi(f"Kayıt {kid}: results sözlük olmalı")
        for market, sonuc in results.items():
            if market not in PAZARLAR:
                raise VeriHatasi(f"Kayıt {kid}: bilinmeyen pazar {market}")
            if sonuc not in PAZARLAR[market]:
                raise VeriHatasi(f"Kayıt {kid}: {market} için geçersiz sonuç {sonuc}")

    shots = kayit.get("shots", kayit.get("sutlar"))
    if shots is not None:
        if not isinstance(shots, Sequence) or isinstance(shots, (str, bytes)):
            raise VeriHatasi(f"Kayıt {kid}: shots liste olmalı")
        for sira, shot in enumerate(shots, start=1):
            _shot_dogrula(shot, kid, sira)

    vt = kayit.get("veri_turu", kayit.get("data_type"))
    if vt is not None and not isinstance(vt, str):
        raise VeriHatasi(f"Kayıt {kid}: veri_turu metin olmalı")

    sonuc = dict(kayit)
    sonuc["match_id"] = kid
    sonuc["kickoff"] = kickoff.isoformat()
    sonuc["home_team"] = ev.strip()
    sonuc["away_team"] = dep.strip()
    return sonuc


def anlik_goruntu_dogrula(snapshot: Any, *, beklenen_kaynak: str | None = None) -> dict[str, Any]:
    """Bet365 veya Polymarket anlık görüntüsünü temel düzeyde doğrular."""
    if not isinstance(snapshot, Mapping):
        raise VeriHatasi("Anlık görüntü sözlük olmalı")
    kaynak = str(snapshot.get("source", "")).strip().lower()
    if beklenen_kaynak is not None and kaynak != beklenen_kaynak:
        raise VeriHatasi(f"Anlık görüntü kaynağı {beklenen_kaynak} olmalı; gelen {kaynak}")
    if kaynak not in ("bet365", "polymarket"):
        raise VeriHatasi(f"Anlık görüntü kaynağı bet365 veya polymarket olmalı; gelen {snapshot.get('source')}")
    match_id = snapshot.get("match_id")
    if not isinstance(match_id, str) or not match_id.strip():
        raise VeriHatasi("Anlık görüntü match_id zorunlu")
    market = snapshot.get("market")
    if not isinstance(market, str) or market not in PAZARLAR:
        raise VeriHatasi(f"Anlık görüntü geçersiz pazar: {market}")
    return dict(snapshot)


def _dosya_listesi(yol: str | Path) -> tuple[list[Path], Path]:
    hedef = Path(yol)
    if not hedef.exists():
        raise VeriHatasi(f"Yol bulunamadı: {hedef}")
    if hedef.is_dir():
        dosyalar: list[Path] = []
        for uzanti in KAYIT_UZANTILARI:
            dosyalar.extend(hedef.rglob(f"*{uzanti}"))
        dosyalar = sorted(set(dosyalar))
    else:
        dosyalar = [hedef]
    if not dosyalar:
        raise VeriHatasi(f"Desteklenen veri dosyası bulunamadı: {hedef}")
    return dosyalar, hedef


def _yukle(yol, dogrula, bos_mesaj):
    dosyalar, hedef = _dosya_listesi(yol)
    sonuc: list[dict[str, Any]] = []
    for dosya in dosyalar:
        for ham in _dosya_kayitlari(dosya):
            try:
                sonuc.append(dogrula(ham))
            except VeriHatasi as exc:
                raise VeriHatasi(f"{dosya}: {exc}") from exc
    if not sonuc:
        raise VeriHatasi(bos_mesaj.format(hedef=hedef))
    return sonuc


def kayitlari_yukle(yol: str | Path) -> list[dict[str, Any]]:
    """Dosya veya dizinden maç kayıtlarını okur ve doğrular."""
    sonuc = _yukle(yol, kayit_dogrula, "Hiç maç kaydı okunamadı: {hedef}")
    gorulen: set[str] = set()
    for kayit in sonuc:
        mid = kayit["match_id"]
        if mid in gorulen:
            raise VeriHatasi(f"Yinelenen match_id: {mid}")
        gorulen.add(mid)
    return sonuc


def anlik_goruntuleri_yukle(yol: str | Path, *, kaynak: str | None = None) -> list[dict[str, Any]]:
    """Dosya veya dizinden anlık görüntüleri okur ve doğrular."""
    def dogrula(ham):
        return anlik_goruntu_dogrula(ham, beklenen_kaynak=kaynak)

    return _yukle(yol, dogrula, "Hiç anlık görüntü okunamadı: {hedef}")


def ozet(kayitlar: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Yüklenen kayıtların kısa özeti."""
    veri_turleri: dict[str, int] = {}
    pazarlar: set[str] = set()
    for kayit in kayitlar:
        vt = str(kayit.get("veri_turu", kayit.get("data_type", "BILINMIYOR")))
        veri_turleri[vt] = veri_turleri.get(vt, 0) + 1
        results = kayit.get("results")
        if isinstance(results, dict):
            pazarlar.update(results.keys())
    return {
        "paket": "oran888-uclu-sinyal",
        "surum": __version__,
        "kayit_sayisi": len(kayitlar),
        "veri_turleri": veri_turleri,
        "pazarlar": sorted(pazarlar),
        "ilk_kickoff": min((str(k.get("kickoff")) for k in kayitlar if k.get("kickoff")), default=None),
        "son_kickoff": max((str(k.get("kickoff")) for k in kayitlar if k.get("kickoff")), default=None),
    }
