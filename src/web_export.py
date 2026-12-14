"""Membangun payload data untuk dashboard web statis.

Satu sumber definisi metrik dengan notebook: semua angka dihitung lewat
`energy_analysis`. Skrip ini tidak menyalin CSV ke web; hanya agregat dan
deret IBT yang sudah dipadatkan (satu angka per setengah jam) untuk visualisasi.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

from energy_analysis import (
    IBT_2025_INTERVAL_MIN,
    IBT_2025_SLOTS,
    IBT_2025_START,
    IBT_CAPACITY_MW,
    MANDIRANCAN_2026_COVERAGE_END,
    PROJECT_ROOT,
    ibt_aggregate,
    ibt_quality,
    ibt_unit_summary,
    load_ibt_2025,
    load_ibt_mandirancan_2026,
    load_kit_kev,
    load_logsheet,
    load_nerca_harian,
    mandirancan_monthly_2026,
    nerda_additions,
    nerda_monthly,
    nerda_summary,
)

WEB_DATA_FILE = PROJECT_ROOT / "web" / "data" / "dashboard-data.js"
ROMAN_ORDER = {"IBT I": 1, "IBT II": 2, "IBT III": 3, "IBT IV": 4}


def _r(value, digits=2):
    if value is None or pd.isna(value):
        return None
    return round(float(value), digits)


def _json_list(series, digits=1):
    arr = np.round(np.asarray(series, dtype=float), digits)
    return [None if not np.isfinite(v) else float(v) for v in arr]


def _dispatch_series(frame: pd.DataFrame) -> dict:
    fields = ["PLTS", "PLTGU", "PLTA", "PLTP", "PLTU", "KIT", "BP", "TRANSFER", "IBT", "DMP", "RM_PCT"]
    return {field: [_r(v, 2) for v in frame[field]] for field in fields}


def _nerca_payload(nerca: pd.DataFrame) -> dict:
    monthly = nerda_monthly(nerca)
    return {
        "dates": nerca["TANGGAL"].dt.strftime("%Y-%m-%d").tolist(),
        "peak_load": [_r(v, 2) for v in nerca["BEBAN PUNCAK"]],
        "available": [_r(v, 2) for v in nerca["MAMPU PASOK"]],
        "operating_reserve": [_r(v, 2) for v in nerca["CADANGAN OPERASI"]],
        "reserve_margin_pct": [_r(v, 2) for v in nerca["RM_PCT"]],
        "operating_ratio_pct": [_r(v, 2) for v in nerca["OPERATING_RATIO_PCT"]],
        "monthly": [
            {
                "month": row.bulan,
                "label": row.label,
                "avg_peak": _r(row.avg_peak),
                "max_peak": _r(row.max_peak),
                "avg_available": _r(row.avg_available),
                "avg_rm_pct": _r(row.avg_rm_pct),
                "min_rm_pct": _r(row.min_rm_pct),
                "avg_op_ratio_pct": _r(row.avg_op_ratio_pct),
                "min_op_ratio_pct": _r(row.min_op_ratio_pct),
                "days_below_15": int(row.days_below_15),
            }
            for row in monthly.itertuples()
        ],
        "additions": nerda_additions(nerca),
        "summary": nerda_summary(nerca),
    }


def _dispatch_payload(logsheet: pd.DataFrame, kit: pd.DataFrame) -> dict:
    days = []
    for _, day in kit.groupby("day_index", sort=True):
        days.append({
            "date": day["tanggal"].iloc[0].strftime("%Y-%m-%d"),
            "label": day["day_label"].iloc[0],
            "slots": day["jam"].tolist(),
            "series": _dispatch_series(day),
        })
    return {
        "logsheet": {
            "title": "Logsheet Nerda Recap",
            "subtitle": "Snapshot satu hari operasi, resolusi 30 menit",
            "slots": logsheet["jam"].tolist(),
            "series": _dispatch_series(logsheet),
        },
        "kit": {
            "title": "Data kit KEV",
            "subtitle": "7–14 Agustus 2025, data regional",
            "days": days,
            "first_day": days[0]["date"] if days else None,
            "last_day": days[-1]["date"] if days else None,
        },
    }


def _ibt_values_grid(df: pd.DataFrame, units: list[dict]) -> list[list]:
    """Deret 30-menitan pada grid penuh 2025; slot yang tidak ada menjadi null."""
    index = ((df["Date"] - IBT_2025_START).dt.total_seconds() / (IBT_2025_INTERVAL_MIN * 60)).round().astype(int)
    if index.min() < 0 or index.max() >= IBT_2025_SLOTS:
        raise ValueError("Tanggal IBT di luar grid 2025.")
    df = df.assign(_slot=index)
    out = []
    for unit in units:
        part = df[(df["CABANG"] == unit["branch"]) & (df["IBT"] == unit["label"])]
        arr = np.full(IBT_2025_SLOTS, np.nan, dtype=float)
        arr[part["_slot"].to_numpy()] = part["mw_out"].to_numpy(dtype=float)
        out.append(_json_list(arr, digits=2))
    return out


def _ibt_payload(df: pd.DataFrame, quality: dict) -> dict:
    summary = ibt_unit_summary(df)
    branch_order = sorted(df["CABANG"].unique().tolist())
    units = []
    for branch in branch_order:
        part = summary[summary["CABANG"] == branch].copy()
        part["_order"] = part["IBT"].map(ROMAN_ORDER).fillna(99)
        part = part.sort_values(["_order", "IBT"])
        for row in part.itertuples():
            units.append({
                "id": len(units),
                "branch": branch,
                "label": row.IBT,
                "name": f"{branch.title()} {row.IBT}",
                "capacity": IBT_CAPACITY_MW,
            })
    values = _ibt_values_grid(df, units)

    by_key = summary.set_index(["CABANG", "IBT"])
    unit_summary = []
    for unit in units:
        if (unit["branch"], unit["label"]) not in by_key.index:
            continue
        row = by_key.loc[(unit["branch"], unit["label"])]
        unit_summary.append({
            "id": unit["id"],
            "branch": unit["branch"],
            "label": unit["label"],
            "name": unit["name"],
            "n": int(row["n"]),
            "mean": _r(row["mean_mw"]),
            "peak": _r(row["max_mw"]),
            "peak_at": str(row["peak_at"]),
            "min": _r(row["min_mw"]),
            "zeros": int(row["zeros"]),
            "negatives": int(row["negatives"]),
            "util_avg_pct": _r(row["util_avg_pct"]),
            "peak_loading_pct": _r(row["peak_loading_pct"]),
            "load_factor_pct": _r(row["load_factor_pct"]),
        })

    monthly = (
        df.assign(_month=df["Date"].dt.month)
        .groupby(["CABANG", "_month"])["mw_out"]
        .mean()
    )
    monthly_branch = {}
    for branch in branch_order:
        vals = []
        for month in range(1, 13):
            key = (branch, month)
            vals.append(_r(monthly.loc[key], 1) if key in monthly.index else None)
        monthly_branch[branch] = vals

    return {
        "capacity_mw": IBT_CAPACITY_MW,
        "branches": branch_order,
        "units": units,
        "start": IBT_2025_START.strftime("%Y-%m-%dT%H:%M:%S"),
        "interval_min": IBT_2025_INTERVAL_MIN,
        "slots": IBT_2025_SLOTS,
        "values": values,
        "summary": unit_summary,
        "monthly_branch": monthly_branch,
        "quality": quality,
    }


def _mandirancan_payload(df26: pd.DataFrame, df25: pd.DataFrame) -> dict:
    months = list(range(1, 6))
    in_2025 = df25[df25["Date"].dt.month.isin(months)]
    monthly25 = in_2025.groupby([in_2025["Date"].dt.month, "IBT"])["mw_out"].mean()
    monthly26 = mandirancan_monthly_2026(df26)
    values = {}
    for year in ("2025", "2026"):
        values[year] = {}
        for ibt in ("IBT I", "IBT II"):
            arr = []
            for month in months:
                if year == "2025":
                    val = monthly25.get((month, ibt), np.nan)
                else:
                    sel = monthly26[(monthly26["IBT"] == ibt) & (monthly26["bulan"] == month)]["mean"]
                    val = sel.iloc[0] if len(sel) else np.nan
                arr.append(_r(val, 1))
            values[year][ibt] = arr
    yoy = {}
    for ibt in ("IBT I", "IBT II"):
        a = in_2025[in_2025["IBT"] == ibt]["mw_out"].mean()
        b = df26[(df26["IBT"] == ibt) & df26["in_coverage"]]["mw_out"].mean()
        yoy[ibt] = {"mean_2025": _r(a, 1), "mean_2026": _r(b, 1), "change_pct": _r((b / a - 1) * 100, 1)}
    return {
        "months": ["Jan", "Feb", "Mar", "Apr", "Mei"],
        "month_numbers": months,
        "years": ["2025", "2026"],
        "ibts": ["IBT I", "IBT II"],
        "values": values,
        "yoy": yoy,
        "rows_covered": int(df26["in_coverage"].sum()),
        "coverage_end": MANDIRANCAN_2026_COVERAGE_END.strftime("%Y-%m-%d"),
        "note": (
            "Berkas 2026 bernama 'sd Mei 2026'. Baris Juni–Desember masih ada "
            "tetapi bernilai nol dan tidak dipakai untuk analisis tren."
        ),
        "monthly_2025": {
            ibt: [
                _r(in_2025[(in_2025["IBT"] == ibt) & (in_2025["Date"].dt.month == m)]["mw_out"].mean(), 1)
                for m in months
            ]
            for ibt in ("IBT I", "IBT II")
        },
    }


def _quality_rows(nerca_summary: dict, ibt_q: dict) -> list[dict]:
    rows = [
        {"dataset": "Nerda Harian 2025", "issue": "Hubungan antarkolom",
         "amount": "0 selisih", "handling": "RM, CADANGAN SISTEM, dan CADANGAN OPERASI tervalidasi terhadap komponennya."},
        {"dataset": "Logsheet", "issue": "Konsistensi DMP/RM",
         "amount": "48/48 slot", "handling": "DMP = KIT + IBT + TRANSFER dan RM = (DMP − BP)/BP cocok."},
        {"dataset": "Data kit KEV", "issue": "DMP/RM tersimpan tidak lengkap",
         "amount": "1 baris", "handling": "DMP dan RM dihitung ulang dari komponen; nilai sumber disimpan sebagai jejak audit."},
        {"dataset": "Beban IBT 2025", "issue": "Slot 00.00 tiap tanggal 1 tidak ada",
         "amount": "12 slot", "handling": "Dibiarkan kosong pada grid; tidak diimputasi."},
        {"dataset": "Beban IBT 2025", "issue": "DELTAMAS IBT III dan IV baru tersedia Juli",
         "amount": "8.826 baris/unit", "handling": "Dihitung sebagai unit parsial; kapasitas armada mengikuti unit yang melaporkan."},
        {"dataset": "Beban IBT 2025", "issue": "Bacaan mw_out kosong",
         "amount": f"{ibt_q['missing_mw']} nilai", "handling": "Tetap null; tidak diisi rata-rata."},
        {"dataset": "Beban IBT 2025", "issue": "Bacaan mw_out negatif",
         "amount": f"{ibt_q['negative_mw']:,} baris", "handling": "Dipertahankan sebagai aliran balik/outlier dan ditandai di ringkasan."},
        {"dataset": "Beban IBT 2025", "issue": "mw_out di atas kapasitas 400 MW",
         "amount": f"{len(ibt_q['over_capacity'])} baris", "handling": "Ditandai untuk verifikasi; tidak dihapus otomatis."},
        {"dataset": "Beban IBT 2025", "issue": "frekuensi 0 Hz dan PF negatif",
         "amount": f"{ibt_q['freq_zero']:,} / {ibt_q['pf_negative']:,} baris",
         "handling": "Tidak dipakai untuk metrik beban; perlu validasi sensor."},
        {"dataset": "Mandirancan 2026", "issue": "Nilai nol setelah 31 Mei 2026",
         "amount": "Juni–Desember", "handling": "Ditandai di luar cakupan; tren hanya Januari–Mei."},
        {"dataset": "Mandirancan 2026", "issue": "Nilai nol IBT I pada Januari",
         "amount": "lihat grafik bulanan", "handling": "Tetap dihitung sesuai sumber; perlu konfirmasi status operasi."},
    ]
    return rows


def build_dashboard_payload(
    nerda: pd.DataFrame | None = None,
    logsheet: pd.DataFrame | None = None,
    kit: pd.DataFrame | None = None,
    ibt: pd.DataFrame | None = None,
    mandirancan_2026: pd.DataFrame | None = None,
) -> dict:
    """Muat data bila perlu lalu kembalikan payload siap JSON."""
    nerda = nerda if nerda is not None else load_nerca_harian()
    logsheet = logsheet if logsheet is not None else load_logsheet()
    kit = kit if kit is not None else load_kit_kev()
    ibt = ibt if ibt is not None else load_ibt_2025()
    mandirancan_2026 = mandirancan_2026 if mandirancan_2026 is not None else load_ibt_mandirancan_2026()

    summary = nerda_summary(nerda)
    agg = ibt_aggregate(ibt)
    peak_row = agg.loc[agg["total_mw"].idxmax()]
    max_single = ibt.loc[ibt["mw_out"].idxmax()]
    quality = ibt_quality(ibt)
    unit_summary = ibt_unit_summary(ibt)
    top_unit = unit_summary.sort_values("mean_mw", ascending=False).iloc[0]

    headline = {
        "nerca_peak_mw": _r(summary["peak_load_mw"], 1),
        "nerca_peak_date": summary["peak_load_date"],
        "nerca_peak_month": summary["peak_load_month"],
        "nerca_avg_peak_mw": _r(summary["avg_peak_mw"], 1),
        "rm_min_pct": _r(summary["rm_min_pct"], 1),
        "rm_min_date": summary["rm_min_date"],
        "op_ratio_min_pct": _r(summary["op_ratio_min_pct"], 1),
        "op_ratio_min_date": summary["op_ratio_min_date"],
        "op_below15_days": summary["days_below_15"],
        "op_below10_days": summary["days_below_10"],
        "additions_count": summary["additions_count"],
        "additions_total_mw": _r(summary["additions_total_mw"], 1),
        "ibt_peak_mw": _r(peak_row["total_mw"], 1),
        "ibt_peak_at": pd.Timestamp(peak_row["Date"]).strftime("%Y-%m-%d %H:%M"),
        "ibt_active_at_peak": int(peak_row["active_units"]),
        "ibt_capacity_at_peak_mw": _r(peak_row["capacity_mw"], 1),
        "ibt_avg_mw": _r(agg["total_mw"].mean(), 1),
        "ibt_rows": int(len(ibt)),
        "ibt_units": int(len(unit_summary)),
        "ibt_branches": int(ibt["CABANG"].nunique()),
        "ibt_max_single_mw": _r(max_single["mw_out"], 1),
        "ibt_max_single_at": pd.Timestamp(max_single["Date"]).strftime("%Y-%m-%d %H:%M"),
        "ibt_max_single_unit": f"{max_single['CABANG'].title()} {max_single['IBT']}",
        "ibt_max_single_loading_pct": _r(max_single["mw_out"] / IBT_CAPACITY_MW * 100, 1),
        "top_unit_name": str(top_unit["CABANG"]).title() + " " + str(top_unit["IBT"]),
        "top_unit_mean_mw": _r(top_unit["mean_mw"], 1),
    }

    payload = {
        "meta": {
            "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "title": "Neraca Daya & Beban IBT 2025",
            "eyebrow": "Briefing operasi · Data 2025",
            "year": 2025,
            "nerca_period": {"start": summary["start"], "end": summary["end"]},
            "ibt_start": IBT_2025_START.strftime("%Y-%m-%dT%H:%M:%S"),
            "ibt_end": ibt["Date"].max().strftime("%Y-%m-%dT%H:%M:%S"),
            "ibt_slots": IBT_2025_SLOTS,
            "unit_capacity_mw": IBT_CAPACITY_MW,
            "sources": [
                "Nerda Harian Dataset.xlsx",
                "Logsheet.xlsx — Nerda Recap",
                "data kit kev.xlsx — Rekapan + Sheet1",
                "LOAD IBT Tahun 2025 (25 file .xlsx)",
                "Beban IBT-1/2 Mandirancan sd Mei 2026.csv",
            ],
        },
        "headline": headline,
        "nerca": _nerca_payload(nerda),
        "dispatch": _dispatch_payload(logsheet, kit),
        "ibt": _ibt_payload(ibt, quality),
        "mandirancan": _mandirancan_payload(mandirancan_2026, ibt[ibt["CABANG"] == "MANDIRANCAN"]),
        "quality": _quality_rows(summary, quality),
    }
    return payload


def write_dashboard_data(payload: dict, target: Path | None = None) -> Path:
    """Tulis payload sebagai file JS yang bisa dibuka langsung via file://."""
    target = Path(target) if target is not None else WEB_DATA_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    target.write_text("window.DASHBOARD_DATA = " + text + ";\n", encoding="utf-8")
    return target
