"""Komut satırı aracı: 888scoreonline canlı oran okuyucu.

Kullanım:
    python3 -m canli_oran --mac-no 3030270
    python3 -m canli_oran --mac-no 3030270 --sirket Crown
    python3 -m canli_oran --mac-no 3030270 --tum-sirketler
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

try:
    from .site888 import S888_SIRKET, Site888Hatasi, sirket_oranlari, tum_sirketler
except ImportError:  # python3 canli_oran veya python3 __main__.py ile çalıştırıldığında
    import os
    import sys

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from canli_oran.site888 import S888_SIRKET, Site888Hatasi, sirket_oranlari, tum_sirketler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m canli_oran",
        description="888scoreonline oran karşılaştırma sitesinden canlı oran okur (bağımsız araç)",
    )
    parser.add_argument("--mac-no", required=True, help="Maç numarası (ör. 3030270)")
    parser.add_argument("--sirket", default=S888_SIRKET, help="Bahis şirketi (varsayılan: Bet365)")
    parser.add_argument(
        "--tum-sirketler", action="store_true",
        help="Sayfadaki tüm şirketlerin oranlarını yazdırır (--sirket yok sayılır)",
    )
    args = parser.parse_args(argv)
    try:
        simdi = datetime.now(timezone.utc)
        if args.tum_sirketler:
            veri = tum_sirketler(args.mac_no, simdi=simdi)
        else:
            veri = sirket_oranlari(args.mac_no, sirket=args.sirket, simdi=simdi)
    except (Site888Hatasi, ValueError) as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(veri, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
