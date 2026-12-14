"""Rebuild cache IBT (bila perlu) dan data dashboard web.

Contoh:
    python scripts/build_data.py
    python scripts/build_data.py --force-cache
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from energy_analysis import build_ibt_2025_cache, load_ibt_2025  # noqa: E402
from web_export import WEB_DATA_FILE, build_dashboard_payload, write_dashboard_data  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force-cache", action="store_true", help="baca ulang 25 Excel IBT dan tulis ulang cache CSV")
    args = parser.parse_args()

    if args.force_cache:
        path = build_ibt_2025_cache(force=True)
        print(f"Cache IBT dibangun ulang: {path}")
    ibt = load_ibt_2025()
    payload = build_dashboard_payload(ibt=ibt)
    target = write_dashboard_data(payload)
    h = payload["headline"]
    print(f"Data web ditulis ke: {target}")
    print(f"  Beban puncak Nerda : {h['nerca_peak_mw']:,.1f} MW ({h['nerca_peak_date']})")
    print(f"  Beban puncak IBT   : {h['ibt_peak_mw']:,.1f} MW ({h['ibt_peak_at']})")
    print(f"  RM minimum         : {h['rm_min_pct']:.1f}% ({h['rm_min_date']})")
    print(f"  Hari rasio operasi <15%: {h['op_below15_days']}")


if __name__ == "__main__":
    main()
