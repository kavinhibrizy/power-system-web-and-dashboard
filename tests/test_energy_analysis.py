"""Test regresi untuk definisi metrik dan angka kunci proyek.

Jalankan dari root proyek:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import math
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from energy_analysis import (  # noqa: E402
    IBT_CAPACITY_MW,
    ibt_aggregate,
    ibt_ldc,
    ibt_quality,
    ibt_unit_summary,
    load_ibt_2025,
    load_ibt_mandirancan_2026,
    load_kit_kev,
    load_logsheet,
    load_nerca_harian,
    mandirancan_monthly_2026,
    nerda_summary,
)
from web_export import WEB_DATA_FILE  # noqa: E402


class Project1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nerca = load_nerca_harian()
        cls.logsheet = load_logsheet()
        cls.kit = load_kit_kev()

    def test_nerca_rows_and_formulas(self):
        df = self.nerca
        self.assertEqual(len(df), 365)
        self.assertEqual(df["TANGGAL"].min(), pd.Timestamp("2025-01-01"))
        self.assertEqual(df["TANGGAL"].max(), pd.Timestamp("2025-12-31"))
        self.assertTrue(np.allclose(
            df["RM"], (df["DAYA MAMPU NETTO"] - df["BEBAN PUNCAK"]) / df["BEBAN PUNCAK"], atol=1e-10
        ))
        self.assertTrue(np.allclose(df["CADANGAN SISTEM"], df["MAMPU PASOK"] - df["BEBAN PUNCAK"], atol=1e-6))
        self.assertTrue(np.allclose(df["CADANGAN OPERASI"], df["CADANGAN SISTEM"] - df["BBM"], atol=1e-6))
        self.assertTrue(df[["BEBAN PUNCAK", "MAMPU PASOK", "CADANGAN OPERASI", "RM_PCT"]].notna().all().all())

    def test_nerca_key_figures(self):
        s = nerda_summary(self.nerca)
        self.assertAlmostEqual(s["peak_load_mw"], 34341.86487, places=2)
        self.assertEqual(s["peak_load_date"], "2025-10-29")
        self.assertAlmostEqual(s["rm_min_pct"], 43.46794, places=3)
        self.assertAlmostEqual(s["op_ratio_min_pct"], 6.280225, places=3)
        self.assertEqual(s["days_below_15"], 232)
        self.assertEqual(s["days_below_10"], 34)
        self.assertEqual(s["days_below_15_rm"], 0)
        self.assertEqual(s["additions_count"], 9)
        self.assertAlmostEqual(s["additions_total_mw"], 2669.1, places=1)

    def test_logsheet_snapshot(self):
        df = self.logsheet
        self.assertEqual(df.shape[0], 48)
        self.assertEqual(df["jam"].iloc[0], "00.30")
        self.assertEqual(df["jam"].iloc[-1], "24.00")
        self.assertTrue(np.allclose(df["DMP"], df["KIT"] + df["IBT"] + df["TRANSFER"], atol=0.02))
        self.assertTrue(np.allclose(df["RM_PCT"], (df["DMP"] - df["BP"]) / df["BP"] * 100, atol=1e-9))
        self.assertAlmostEqual(df["BP"].max(), 5774.99, places=2)
        self.assertEqual(df["jam"].iloc[df["BP"].idxmax()], "00.30")
        self.assertAlmostEqual(df["RM_PCT"].min(), -12.72223, places=3)
        self.assertEqual(df["jam"].iloc[df["RM_PCT"].idxmin()], "04.00")

    def test_kit_rows_and_dpd_reconstruction(self):
        df = self.kit
        self.assertEqual(df.shape[0], 384)
        self.assertEqual(df["tanggal"].nunique(), 8)
        self.assertTrue((df.groupby("tanggal").size() == 48).all())
        self.assertTrue(set(["00.30", "24.00"]).issubset(set(df["jam"])))
        self.assertTrue(np.allclose(df["DMP"], df["KIT"] + df["IBT"] + df["TRANSFER"], atol=0.01))
        self.assertTrue(np.allclose(df["RM_PCT"], (df["DMP"] - df["BP"]) / df["BP"] * 100, atol=1e-9))

        first = df.iloc[0]
        # Nilai tersimpan dari sumber hanya ada di baris pertama dan tidak sama
        # dengan komponennya; nilai hitung ulang yang dipakai.
        self.assertAlmostEqual(first["DMP_SOURCE"], 1500.88, places=2)
        self.assertAlmostEqual(first["DMP_CALC"], 4286.43, places=2)
        self.assertAlmostEqual(first["RM_SOURCE_PCT"], -74.4778, places=3)
        self.assertAlmostEqual(first["RM_PCT"], -27.11001, places=3)
        self.assertEqual(int(df["DMP_SOURCE"].notna().sum()), 1)
        self.assertEqual(int(df["IBT"].isna().sum()), 0)

    def test_kit_daily_extremes(self):
        peak_day = self.kit.loc[self.kit["BP"].idxmax()]
        self.assertEqual(peak_day["tanggal"], pd.Timestamp("2025-08-08"))
        self.assertAlmostEqual(peak_day["BP"], 7193.74, places=2)
        self.assertAlmostEqual(self.kit["RM_PCT"].min(), -28.653996, places=3)
        self.assertEqual(self.kit.loc[self.kit["RM_PCT"].idxmin(), "tanggal"], pd.Timestamp("2025-08-13"))


class IbtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ibt = load_ibt_2025()
        cls.q = ibt_quality(cls.ibt)
        cls.summary = ibt_unit_summary(cls.ibt)
        cls.agg = ibt_aggregate(cls.ibt)
        cls.m26 = load_ibt_mandirancan_2026()

    def test_shape_and_units(self):
        self.assertEqual(self.ibt.shape[0], 420336)
        self.assertEqual(self.q["units"], 25)
        self.assertEqual(self.q["branches"], 10)
        self.assertEqual(self.q["missing_ts_count"], 12)
        self.assertEqual(self.q["missing_mw"], 1)
        self.assertEqual(self.q["negative_mw"], 1127)
        self.assertEqual(self.q["zero_mw"], 29013)
        self.assertEqual(self.q["freq_zero"], 27867)
        self.assertEqual(self.q["pf_negative"], 84526)
        self.assertEqual(len(self.q["partial_units"]), 2)
        self.assertEqual(len(self.q["over_capacity"]), 1)
        self.assertAlmostEqual(self.q["over_capacity"][0]["mw"], 449.864685, places=4)
        self.assertAlmostEqual(self.q["over_capacity"][0]["pct"], 112.466171, places=3)

    def test_unit_summary(self):
        top = self.summary.sort_values("mean_mw", ascending=False).iloc[0]
        self.assertEqual(top["CABANG"], "NEW TAMBUN")
        self.assertEqual(top["IBT"], "IBT I")
        self.assertAlmostEqual(top["mean_mw"], 236.097, places=2)
        bandung = self.summary[(self.summary["CABANG"] == "BANDUNG SELATAN") & (self.summary["IBT"] == "IBT I")].iloc[0]
        self.assertAlmostEqual(bandung["max_mw"], 382.494476, places=3)
        self.assertAlmostEqual(bandung["peak_loading_pct"], 95.6236, places=3)
        self.assertEqual(bandung["peak_at"], "2025-11-17 12:00")
        self.assertEqual(len(self.summary), 25)

    def test_aggregate_peak(self):
        idx = self.agg["total_mw"].idxmax()
        row = self.agg.loc[idx]
        self.assertEqual(row["Date"], pd.Timestamp("2025-07-03 18:00"))
        self.assertAlmostEqual(row["total_mw"], 5006.61769, places=2)
        self.assertEqual(int(row["active_units"]), 25)
        self.assertAlmostEqual(row["capacity_mw"], 10000.0, places=1)
        self.assertAlmostEqual(self.agg["total_mw"].mean(), 3680.999796, places=3)

    def test_ldc_single_unit(self):
        ldc = ibt_ldc(self.ibt, "BANDUNG SELATAN", "IBT I")
        self.assertEqual(ldc["capacity_mw"], 400.0)
        self.assertEqual(ldc["slots"], 17508)
        self.assertAlmostEqual(ldc["max_loading_pct"], 95.6236, places=2)
        self.assertAlmostEqual(ldc["x_pct_time"][0], 0.0)
        self.assertAlmostEqual(ldc["x_pct_time"][-1], 100.0)
        self.assertTrue(np.all(np.diff(ldc["sorted_mw"]) <= 1e-9))
        self.assertTrue(np.all(np.diff(ldc["sorted_loading_pct"]) <= 1e-9))
        self.assertGreater(ldc["share_time_above_90"], 0)
        self.assertEqual(ldc["share_time_above_100"], 0)
        self.assertEqual(ldc["top5"][0]["date"], "2025-11-17 12:00")

    def test_ldc_fleet(self):
        ldc = ibt_ldc(self.ibt)
        self.assertEqual(ldc["capacity_mw"], 10000.0)
        self.assertEqual(ldc["slots"], 17508)
        self.assertAlmostEqual(ldc["max_mw"], 5006.61769, places=2)
        self.assertAlmostEqual(ldc["max_loading_pct"], 50.0661769, places=3)
        self.assertEqual(ldc["share_time_above_90"], 0)
        self.assertEqual(ldc["peak_at"], pd.Timestamp("2025-07-03 18:00"))

    def test_mandirancan_coverage_and_means(self):
        self.assertEqual(self.m26.shape[0], 35016)
        self.assertEqual(int(self.m26["in_coverage"].sum()), 14486)
        self.assertTrue(self.m26.loc[self.m26["in_coverage"], "mw_out"].notna().all())
        self.assertTrue((self.m26.loc[~self.m26["in_coverage"], "mw_out"] == 0).all())
        monthly = mandirancan_monthly_2026(self.m26)
        self.assertEqual(len(monthly), 10)
        self.assertAlmostEqual(monthly[(monthly["IBT"] == "IBT I") & (monthly["bulan"] == 1)]["mean"].iloc[0], 81.9209, places=3)

        m25 = self.ibt[(self.ibt["CABANG"] == "MANDIRANCAN") & (self.ibt["Date"].dt.month <= 5)]
        for unit, expected in (("IBT I", 162.2), ("IBT II", 157.5)):
            self.assertAlmostEqual(m25[m25["IBT"] == unit]["mw_out"].mean(), expected, places=1)
        for unit, expected in (("IBT I", 128.8), ("IBT II", 137.8)):
            got = self.m26[(self.m26["IBT"] == unit) & self.m26["in_coverage"]]["mw_out"].mean()
            self.assertAlmostEqual(got, expected, places=1)

    def test_generated_web_payload_is_consistent_and_json_safe(self):
        raw = WEB_DATA_FILE.read_text(encoding="utf-8")
        payload = json.loads(raw[raw.index("=") + 1:].strip().rstrip(";"))
        (json.dumps(payload, allow_nan=False),)
        self.assertEqual(len(payload["ibt"]["units"]), 25)
        self.assertEqual(len(payload["ibt"]["values"]), 25)
        self.assertEqual(len(payload["ibt"]["values"][0]), 17520)
        self.assertAlmostEqual(payload["headline"]["nerca_peak_mw"], 34341.9, places=1)
        self.assertAlmostEqual(payload["headline"]["ibt_peak_mw"], 5006.6, places=1)
        self.assertEqual(payload["headline"]["op_below15_days"], 232)
        self.assertEqual(payload["mandirancan"]["yoy"]["IBT I"]["change_pct"], -20.6)
        self.assertEqual(payload["mandirancan"]["yoy"]["IBT II"]["change_pct"], -12.5)
        self.assertEqual(payload["mandirancan"]["rows_covered"], 14486)
        self.assertEqual(len(payload["quality"]), 11)
        self.assertTrue(math.isclose(payload["dispatch"]["logsheet"]["series"]["BP"][0], 5774.99, abs_tol=0.01))
        self.assertEqual(payload["ibt"]["capacity_mw"], IBT_CAPACITY_MW)

    def test_gitignore_excludes_csv_but_keeps_dashboard_data(self):
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("*.csv", ignore)
        self.assertIn("data/processed/", ignore)
        self.assertIn("!web/data/dashboard-data.js", ignore)


if __name__ == "__main__":
    unittest.main()
