"""Fungsi bersama untuk membaca, memvalidasi, dan menganalisis data proyek.

Modul ini dipakai oleh notebook maupun pipeline ekspor web supaya definisi
metrik tidak berbeda antara keduanya.

Satuan:
- daya pada data IBT dan operasi harian: MW
- persentase pada kolom turunan: 0--100 (bukan fraksi)
- RM pada file Nerda Harian asli berupa fraksi; di sini diubah ke persen.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

NERCA_FILE = RAW_DIR / "neraca-harian" / "Nerda Harian Dataset.xlsx"
LOGSHEET_FILE = RAW_DIR / "operasi-harian" / "Logsheet.xlsx"
KIT_FILE = RAW_DIR / "operasi-harian" / "data kit kev.xlsx"
IBT_2025_DIR = RAW_DIR / "ibt-2025"
IBT_2025_CACHE = PROCESSED_DIR / "ibt_2025_gabungan.csv"
IBT_2026_DIR = RAW_DIR / "ibt-mandirancan-2026"

IBT_CAPACITY_MW = 400.0  # kapasitas per IBT pada kolom KAPASITAS data sumber
IBT_2025_START = pd.Timestamp("2025-01-01 00:00:00")
IBT_2025_INTERVAL_MIN = 30
IBT_2025_SLOTS = 365 * 48  # grid penuh; data sumber kehilangan 00.00 tiap tgl 1
MANDIRANCAN_2026_COVERAGE_END = pd.Timestamp("2026-05-31 23:59:59")

SOURCE_ORDER = ["PLTU", "PLTP", "PLTA", "PLTGU", "PLTS"]
SOURCE_LABELS = {
    "PLTU": "PLTU",
    "PLTP": "PLTP",
    "PLTA": "PLTA",
    "PLTGU": "PLTGU",
    "PLTS": "PLTS",
    "KIT": "KIT",
    "BP": "BP",
    "IBT": "IBT",
    "TRANSFER": "TRANSFER",
    "DMP": "Total DMP",
}
MONTHS_ID = [
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
MONTHS_SHORT_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
TOTAL_DMP_LABEL = "Total DMP (KIT+IBT+TRANSFER)"


# ---------------------------------------------------------------------------
# Utilitas kecil
# ---------------------------------------------------------------------------

def _round(value: float | int | None, digits: int = 2) -> float | None:
    if value is None or pd.isna(value):
        return None
    return round(float(value), digits)


def _list_or_none(values, digits: int = 1) -> list[float | None]:
    """Konversi array/series ke list JSON-safe; NaN menjadi None."""
    arr = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
    arr = np.round(arr, digits)
    return [None if not np.isfinite(v) else float(v) for v in arr]


def _read_json_safe_float(value) -> float | None:
    return None if pd.isna(value) else float(value)


def month_labels(period: pd.PeriodIndex) -> list[str]:
    return [MONTHS_SHORT_ID[p.month - 1] for p in period]


# ---------------------------------------------------------------------------
# Project 1 - Neraca Daya Harian
# ---------------------------------------------------------------------------

def load_nerca_harian(path: Path | None = None) -> pd.DataFrame:
    """Membaca Nerda Harian 2025 dan menambahkan metrik turunan yang tervalidasi.

    Kolom sumber `RM` adalah rasio (CADANGAN / BEBAN PUNCAK), bukan persen.
    Di sini tersedia `RM_PCT` serta `OPERATING_RATIO_PCT` = CADANGAN OPERASI /
    MAMPU PASOK. Dua metrik itu berbeda dan tidak boleh dicampur.
    """
    path = Path(path) if path else NERCA_FILE
    df = pd.read_excel(path)
    df["TANGGAL"] = pd.to_datetime(df["TANGGAL"])
    df = df.sort_values("TANGGAL").reset_index(drop=True)

    # Validasi definisi yang dipakai pada berkas sumber.
    rm_calc = (df["DAYA MAMPU NETTO"] - df["BEBAN PUNCAK"]) / df["BEBAN PUNCAK"]
    cad_sys_calc = df["MAMPU PASOK"] - df["BEBAN PUNCAK"]
    cad_op_calc = df["CADANGAN SISTEM"] - df["BBM"]

    if not np.allclose(df["RM"], rm_calc, atol=1e-9):
        raise ValueError("Kolom RM sumber tidak sama dengan (Daya Mampu Netto - Beban Puncak) / Beban Puncak.")
    if not np.allclose(df["CADANGAN SISTEM"], cad_sys_calc, atol=1e-6):
        raise ValueError("CADANGAN SISTEM tidak sama dengan MAMPU PASOK - BEBAN PUNCAK.")
    if not np.allclose(df["CADANGAN OPERASI"], cad_op_calc, atol=1e-6):
        raise ValueError("CADANGAN OPERASI tidak sama dengan CADANGAN SISTEM - BBM.")

    df["RM_PCT"] = df["RM"] * 100.0
    df["OPERATING_RATIO_PCT"] = df["CADANGAN OPERASI"] / df["MAMPU PASOK"] * 100.0
    df["OPERATING_TO_PEAK_PCT"] = df["CADANGAN OPERASI"] / df["BEBAN PUNCAK"] * 100.0
    df["AVAILABLE_TO_PEAK_PCT"] = df["MAMPU PASOK"] / df["BEBAN PUNCAK"] * 100.0
    df["BULAN"] = df["TANGGAL"].dt.to_period("M")
    return df


def nerda_monthly(df: pd.DataFrame) -> pd.DataFrame:
    """Ringkasan bulanan Nerda Harian (rata-rata/rata-rata tertinggi)."""
    g = df.groupby("BULAN", sort=True)
    out = g.agg(
        avg_peak=("BEBAN PUNCAK", "mean"),
        max_peak=("BEBAN PUNCAK", "max"),
        avg_available=("MAMPU PASOK", "mean"),
        avg_rm_pct=("RM_PCT", "mean"),
        min_rm_pct=("RM_PCT", "min"),
        avg_op_ratio_pct=("OPERATING_RATIO_PCT", "mean"),
        min_op_ratio_pct=("OPERATING_RATIO_PCT", "min"),
        days=("TANGGAL", "size"),
        days_below_15=("OPERATING_RATIO_PCT", lambda s: int((s < 15).sum())),
    ).reset_index()
    out["bulan"] = out["BULAN"].astype(str)
    out["label"] = month_labels(out["BULAN"])
    return out


def nerda_summary(df: pd.DataFrame) -> dict:
    """Angka kunci Nerda Harian untuk narasi/headline."""
    peak_idx = df["BEBAN PUNCAK"].idxmax()
    rm_idx = df["RM_PCT"].idxmin()
    op_idx = df["OPERATING_RATIO_PCT"].idxmin()
    additions = df[df["KETERANGAN"].notna()].copy()
    return {
        "rows": int(len(df)),
        "start": df["TANGGAL"].min().strftime("%Y-%m-%d"),
        "end": df["TANGGAL"].max().strftime("%Y-%m-%d"),
        "peak_load_mw": float(df.loc[peak_idx, "BEBAN PUNCAK"]),
        "peak_load_date": df.loc[peak_idx, "TANGGAL"].strftime("%Y-%m-%d"),
        "peak_load_month": MONTHS_ID[df.loc[peak_idx, "TANGGAL"].month - 1],
        "peak_available_mw": float(df.loc[peak_idx, "MAMPU PASOK"]),
        "peak_operating_reserve_mw": float(df.loc[peak_idx, "CADANGAN OPERASI"]),
        "avg_peak_mw": float(df["BEBAN PUNCAK"].mean()),
        "rm_min_pct": float(df.loc[rm_idx, "RM_PCT"]),
        "rm_min_date": df.loc[rm_idx, "TANGGAL"].strftime("%Y-%m-%d"),
        "rm_avg_pct": float(df["RM_PCT"].mean()),
        "op_ratio_min_pct": float(df.loc[op_idx, "OPERATING_RATIO_PCT"]),
        "op_ratio_min_date": df.loc[op_idx, "TANGGAL"].strftime("%Y-%m-%d"),
        "op_ratio_avg_pct": float(df["OPERATING_RATIO_PCT"].mean()),
        "days_below_15": int((df["OPERATING_RATIO_PCT"] < 15).sum()),
        "days_below_10": int((df["OPERATING_RATIO_PCT"] < 10).sum()),
        "days_below_15_rm": int((df["RM_PCT"] < 15).sum()),
        "additions_count": int(len(additions)),
        "additions_total_mw": float(additions["TAMBAHAN PEMBANGKIT"].sum()),
    }


def nerda_additions(df: pd.DataFrame) -> list[dict]:
    """Daftar penambahan pembangkit 2025; keterangan dibersihkan menjadi satu baris."""
    out = []
    for _, row in df[df["KETERANGAN"].notna()].iterrows():
        note = " ".join(str(row["KETERANGAN"]).replace("\n", " ").split())
        out.append({
            "date": row["TANGGAL"].strftime("%Y-%m-%d"),
            "mw": float(row["TAMBAHAN PEMBANGKIT"]),
            "label": note,
        })
    return out


# ---------------------------------------------------------------------------
# Project 1 - Data operasi intraday
# ---------------------------------------------------------------------------

def _time_label(value) -> str:
    if isinstance(value, dt.datetime):
        return "24.00"
    if isinstance(value, dt.time):
        if value.hour == 0 and value.minute == 0:
            return "24.00"
        return f"{value.hour:02d}.{value.minute:02d}"
    return str(value)


def _parse_slot_text(text: str) -> tuple[pd.Timestamp, str, pd.Timestamp]:
    """Memecah '07-08-2025 00.30' menjadi (tanggal catatan, label jam, waktu aktual).

    Label 24.00 berarti akhir hari catatan, sehingga waktu aktualnya 00.00 hari
    berikutnya. Tanggal catatan tetap dipakai untuk mengelompokkan hari kerja.
    """
    date_part, time_part = str(text).strip().split(" ")
    record_date = pd.to_datetime(date_part, format="%d-%m-%Y")
    hour, minute = (int(x) for x in time_part.split("."))
    actual = record_date + pd.Timedelta(hours=hour, minutes=minute)
    return record_date, time_part, actual


def load_logsheet(path: Path | None = None) -> pd.DataFrame:
    """Membaca satu snapshot Nerda Recap (48 slot setengah jam).

    Mengembalikan data per slot dengan kolom baku:
    slot, jam, PLTS, PLTGU, PLTA, PLTP, PLTU, KIT, BP, TRANSFER, IBT, DMP,
    RM_PCT, DMP_CALC, RM_CALC_PCT.
    """
    path = Path(path) if path else LOGSHEET_FILE
    raw = pd.read_excel(path, sheet_name="Nerda Recap")
    raw["Parameter"] = raw["Parameter"].astype(str).str.strip()
    raw = raw.set_index("Parameter")
    labels = [_time_label(c) for c in raw.columns]
    raw.columns = labels

    rows = []
    for label in labels:
        col = raw[label].astype(float)
        rows.append({
            "jam": label,
            "PLTS": col["PLTS"],
            "PLTGU": col["PLTGU"],
            "PLTA": col["PLTA"],
            "PLTP": col["PLTP"],
            "PLTU": col["PLTU"],
            "KIT": col["KIT"],
            "BP": col["BP"],
            "TRANSFER": col["TRANSFER"],
            "IBT": col["IBT"],
            "DMP": col[TOTAL_DMP_LABEL],
            "RM_SOURCE": col["RM"],
        })
    out = pd.DataFrame(rows)
    out.insert(0, "slot", range(len(out)))
    out["DMP_CALC"] = out["KIT"] + out["IBT"] + out["TRANSFER"]
    out["RM_CALC_PCT"] = (out["DMP_CALC"] - out["BP"]) / out["BP"] * 100.0
    out["RM_SOURCE_PCT"] = out["RM_SOURCE"] * 100.0
    # Snapshot sumber konsisten; simpan hasil hitung sebagai kolom kanonik.
    if not np.allclose(out["DMP"], out["DMP_CALC"], atol=0.02):
        raise ValueError("DMP Logsheet tidak sama dengan KIT + IBT + TRANSFER.")
    if not np.allclose(out["RM_SOURCE_PCT"], out["RM_CALC_PCT"], atol=0.05):
        raise ValueError("RM Logsheet tidak sama dengan (DMP - BP) / BP.")
    out["DMP"] = out["DMP_CALC"]
    out["RM_PCT"] = out["RM_CALC_PCT"]
    return out.drop(columns=["RM_SOURCE", "RM_SOURCE_PCT"])


def load_kit_kev(path: Path | None = None) -> pd.DataFrame:
    """Membaca data kit KEV 7--14 Agustus 2025 dan merekonstruksi kolom hilang.

    * IBT diambil dari sheet `Sheet1` karena sheet `Rekapan` kosong untuk IBT.
    * DMP = KIT + IBT + TRANSFER; RM = (DMP - BP) / BP * 100.
    * Nilai DMP/RM tersimpan di sumber hanya muncul di baris pertama dan tidak
      konsisten dengan komponennya. Nilai tersebut disimpan sebagai
      `DMP_SOURCE`/`RM_SOURCE_PCT` untuk jejak audit, bukan dipakai sebagai
      nilai kanonik.
    """
    path = Path(path) if path else KIT_FILE
    raw = pd.read_excel(path, sheet_name="Rekapan")
    ibt = pd.read_excel(path, sheet_name="Sheet1")
    if len(raw) != len(ibt) or "IBT" not in ibt.columns:
        raise ValueError("Sheet1 data kit tidak sinkron dengan Rekapan.")
    raw = raw.copy()
    raw["Tanggal"] = raw["Tanggal"].astype(str).str.strip()
    raw["IBT"] = ibt["IBT"].to_numpy()

    parsed = raw["Tanggal"].map(_parse_slot_text)
    raw["record_date"] = [x[0] for x in parsed]
    raw["jam"] = [x[1] for x in parsed]
    raw["waktu"] = [x[2] for x in parsed]
    raw["DMP_CALC"] = raw["KIT"] + raw["IBT"] + raw["TRANSFER"]
    raw["RM_CALC_PCT"] = (raw["DMP_CALC"] - raw["BP"]) / raw["BP"] * 100.0

    out = raw.rename(columns={
        "Tanggal": "label_sumber",
        "record_date": "tanggal",
        "waktu": "waktu_aktual",
        "DMP": "DMP_SOURCE",
        "RM": "RM_SOURCE",
    })
    out["day_index"] = out.groupby("tanggal", sort=True).ngroup()
    out["slot"] = out.groupby("tanggal", sort=True).cumcount()
    out["RM_SOURCE_PCT"] = out["RM_SOURCE"] * 100.0
    out["DMP"] = out["DMP_CALC"]
    out["RM_PCT"] = out["RM_CALC_PCT"]
    out["day_label"] = out["tanggal"].map(lambda d: f"{d.day} Agu 2025")
    return out


# ---------------------------------------------------------------------------
# Project 2 - IBT 2025
# ---------------------------------------------------------------------------

def _parse_ibt_date(value) -> pd.Timestamp:
    if isinstance(value, (pd.Timestamp, dt.datetime)):
        return pd.Timestamp(value)
    text = str(value).strip()
    # Data asli mencampur datetime hasil parsing Excel dan string dd/mm/yyyy.
    for fmt in ("%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return pd.to_datetime(text, format=fmt)
        except (ValueError, TypeError):
            pass
    return pd.to_datetime(text, dayfirst=True, format="mixed")


def build_ibt_2025_cache(force: bool = False) -> Path:
    """Menggabungkan 25 file Excel IBT 2025 menjadi satu CSV cache.

    Cache berada di data/processed dan diabaikan Git (aturan *.csv). Jika cache
    sudah ada, fungsi tidak membaca ulang seluruh Excel kecuali `force=True`.
    """
    if IBT_2025_CACHE.exists() and not force:
        return IBT_2025_CACHE
    files = sorted(IBT_2025_DIR.glob("*.xlsx"))
    if not files:
        raise FileNotFoundError(f"Tidak ada file Excel di {IBT_2025_DIR}")
    frames = []
    for file in files:
        name = file.stem
        if " IBT " not in name:
            raise ValueError(f"Nama file tidak punya penanda ' IBT ': {file.name}")
        cabang, nomor = name.rsplit(" IBT ", 1)
        df = pd.read_excel(file)
        df.insert(0, "CABANG", cabang.strip())
        df.insert(1, "IBT", f"IBT {nomor.strip()}")
        df.insert(2, "NAMA_LENGKAP", name.strip())
        df["Date"] = df["Date"].map(_parse_ibt_date)
        frames.append(df)
    all_df = pd.concat(frames, ignore_index=True)
    all_df["KAPASITAS"] = IBT_CAPACITY_MW
    all_df = all_df.sort_values(["CABANG", "IBT", "Date"]).reset_index(drop=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    all_df.to_csv(IBT_2025_CACHE, index=False, date_format="%Y-%m-%d %H:%M:%S")
    return IBT_2025_CACHE


def load_ibt_2025(prefer_cache: bool = True, path: Path | None = None) -> pd.DataFrame:
    """Memuat tabel IBT 2025 gabungan; bangun cache dari Excel bila perlu."""
    if path is not None:
        file = Path(path)
    elif prefer_cache and IBT_2025_CACHE.exists():
        file = IBT_2025_CACHE
    else:
        file = build_ibt_2025_cache()
    df = pd.read_csv(file, parse_dates=["Date"])
    df["CABANG"] = df["CABANG"].astype(str).str.strip()
    df["IBT"] = df["IBT"].astype(str).str.strip()
    df["Date"] = pd.to_datetime(df["Date"])
    # Data dibaca ulang dari CSV agar Date konsisten; urutan dipertahankan.
    return df


def ibt_quality(df: pd.DataFrame) -> dict:
    """Ringkasan isu kualitas data IBT 2025."""
    per_unit = df.groupby(["CABANG", "IBT"]).agg(
        n=("mw_out", "size"),
        start=("Date", "min"),
        end=("Date", "max"),
    ).reset_index()
    partial = per_unit[per_unit["n"] < per_unit["n"].max()]
    over_cap = df[df["mw_out"] > IBT_CAPACITY_MW]
    neg = df[df["mw_out"] < 0]
    # 00.00 tanggal 1 tidak ada di data sumber (bukan baris dengan NaN).
    full_grid = pd.date_range("2025-01-01 00:00", "2025-12-31 23:30", freq="30min")
    missing_ts = sorted(set(full_grid) - set(df["Date"].unique()))
    return {
        "rows": int(len(df)),
        "units": int(df.groupby(["CABANG", "IBT"]).ngroups),
        "branches": int(df["CABANG"].nunique()),
        "start": df["Date"].min().strftime("%Y-%m-%d %H:%M"),
        "end": df["Date"].max().strftime("%Y-%m-%d %H:%M"),
        "missing_ts": [t.strftime("%Y-%m-%d %H:%M") for t in missing_ts],
        "missing_ts_count": int(len(missing_ts)),
        "missing_mw": int(df["mw_out"].isna().sum()),
        "negative_mw": int(neg.shape[0]),
        "zero_mw": int((df["mw_out"] == 0).sum()),
        "over_capacity": [
            {
                "cabang": r.CABANG, "ibt": r.IBT,
                "date": r.Date.strftime("%Y-%m-%d %H:%M"),
                "mw": float(r.mw_out),
                "pct": float(r.mw_out / IBT_CAPACITY_MW * 100),
            }
            for r in over_cap.itertuples()
        ],
        "partial_units": [
            {"cabang": r.CABANG, "ibt": r.IBT, "rows": int(r.n),
             "start": r.start.strftime("%Y-%m-%d"), "end": r.end.strftime("%Y-%m-%d")}
            for r in partial.itertuples()
        ],
        "freq_zero": int((df["freq"] == 0).sum()) if "freq" in df else None,
        "freq_out_of_band": int(((df["freq"] < 49.5) | (df["freq"] > 50.5)).sum()) if "freq" in df else None,
        "pf_negative": int((df["pf"] < 0).sum()) if "pf" in df else None,
    }


def ibt_unit_summary(df: pd.DataFrame, capacity: float = IBT_CAPACITY_MW) -> pd.DataFrame:
    """Ringkasan per IBT (bukan per cabang)."""
    grouped = df.groupby(["CABANG", "IBT"], sort=True)
    out = grouped.agg(
        n=("mw_out", "size"),
        mean_mw=("mw_out", "mean"),
        max_mw=("mw_out", "max"),
        min_mw=("mw_out", "min"),
        zeros=("mw_out", lambda s: int((s == 0).sum())),
        negatives=("mw_out", lambda s: int((s < 0).sum())),
        missing_mw=("mw_out", lambda s: int(s.isna().sum())),
    )
    peak_idx = grouped["mw_out"].idxmax()
    peak_dates = (
        df.loc[peak_idx, ["CABANG", "IBT", "Date"]]
        .set_index(["CABANG", "IBT"])["Date"]
    )
    out["peak_at"] = peak_dates.reindex(out.index).to_numpy()
    out["peak_at"] = pd.to_datetime(out["peak_at"]).dt.strftime("%Y-%m-%d %H:%M")
    out = out.reset_index()
    out["capacity_mw"] = capacity
    out["util_avg_pct"] = out["mean_mw"] / capacity * 100.0
    out["peak_loading_pct"] = out["max_mw"] / capacity * 100.0
    out["load_factor_pct"] = out["mean_mw"] / out["max_mw"] * 100.0
    return out.sort_values(["CABANG", "IBT"]).reset_index(drop=True)


def ibt_aggregate(df: pd.DataFrame) -> pd.DataFrame:
    """Beban armada IBT per timestamp (jumlah unit yang melaporkan nilai)."""
    out = df.groupby("Date").agg(
        total_mw=("mw_out", "sum"),
        active_units=("mw_out", "count"),
        mean_unit_mw=("mw_out", "mean"),
    )
    out = out.reset_index().sort_values("Date").reset_index(drop=True)
    out["capacity_mw"] = out["active_units"] * IBT_CAPACITY_MW
    return out


def ibt_ldc(df: pd.DataFrame, cabang: str | None = None, ibt: str | None = None,
            start: str | None = None, end: str | None = None) -> dict:
    """Kurva durasi beban yang benar: dari nilai setengah jam, bukan jumlah per hari.

    Untuk satu IBT kapasitas = 400 MW. Untuk agregat, kapasitas armada adalah
    kapasitas aktif terbesar yang muncul pada periode terpilih (jumlah unit
    yang melaporkan x 400 MW), sehingga kurva MW dan % pembebanan tetap
    monoton setelah diurutkan.
    """
    data = df
    if cabang:
        data = data[data["CABANG"] == cabang]
    if ibt:
        data = data[data["IBT"] == ibt]
    if start:
        data = data[data["Date"] >= pd.Timestamp(start)]
    if end:
        data = data[data["Date"] <= pd.Timestamp(end)]
    if data.empty:
        raise ValueError("Tidak ada data untuk filter LDC.")

    if ibt:
        series = data.set_index("Date")["mw_out"].dropna().astype(float)
        capacity_series = pd.Series(IBT_CAPACITY_MW, index=series.index)
        name = f"{cabang} {ibt}".strip()
    else:
        agg = data.groupby("Date")["mw_out"].agg(["sum", "count"])
        agg = agg[agg["count"] > 0]
        series = agg["sum"].astype(float)
        capacity_series = agg["count"].astype(float) * IBT_CAPACITY_MW
        name = f"{cabang or 'Semua cabang'} ({'semua IBT' if not cabang else 'agregat cabang'})"
    load = series.sort_values(ascending=False)
    capacity = float(capacity_series.max())
    loading = (series / capacity * 100.0).sort_values(ascending=False)
    x = np.linspace(0, 100, len(series)) if len(series) > 1 else np.array([0.0])
    peak_slot = load.index[0]
    return {
        "name": name,
        "x_pct_time": x,
        "sorted_mw": load.to_numpy(),
        "sorted_loading_pct": loading.to_numpy(),
        "max_mw": float(load.iloc[0]),
        "peak_at": peak_slot,
        "min_mw": float(load.iloc[-1]),
        "max_loading_pct": float(loading.iloc[0]),
        "mean_loading_pct": float((series / capacity * 100.0).mean()),
        "capacity_mw": capacity,
        "slots": int(len(series)),
        "share_time_above_90": float((loading > 90).mean() * 100.0),
        "share_time_above_100": float((loading > 100).mean() * 100.0),
        "top5": [
            {
                "date": idx.strftime("%Y-%m-%d %H:%M"),
                "mw": float(load.loc[idx]),
                "loading_pct": float(loading.loc[idx]),
            }
            for idx in loading.head(5).index
        ],
    }


def load_ibt_mandirancan_2026() -> pd.DataFrame:
    """Membaca dua berkas Mandirancan 2026 dan menandai cakupan yang valid.

    Berkas bernama 'sd Mei 2026', tetapi berisi baris sampai 31 Desember 2026
    dengan nilai nol setelah 31 Mei. Bagian setelah 31 Mei ditandai
    `in_coverage=False` dan tidak dipakai untuk analisis tren.
    """
    rows = []
    for number in (1, 2):
        path = IBT_2026_DIR / f"Beban IBT-{number} Mandirancan sd Mei 2026.csv"
        if not path.exists():
            raise FileNotFoundError(
                f"Berkas CSV 2026 tidak ditemukan: {path}. "
                "CSV diabaikan Git; salin kembali berkas sumbernya ke data/raw/ibt-mandirancan-2026/."
            )
        df = pd.read_csv(path, encoding="utf-8-sig")
        df["Date"] = pd.to_datetime(df["tanggal"], dayfirst=True)
        df["IBT"] = f"IBT {'I' if number == 1 else 'II'}"
        df = df.rename(columns={"kolom_mw": "mw_out", "kapasitas": "capacity_mw"})
        rows.append(df[["Date", "IBT", "mw_out", "capacity_mw"]])
    out = pd.concat(rows, ignore_index=True)
    out["in_coverage"] = out["Date"] <= MANDIRANCAN_2026_COVERAGE_END
    return out.sort_values(["IBT", "Date"]).reset_index(drop=True)


def mandirancan_monthly_2026(df: pd.DataFrame) -> pd.DataFrame:
    """Rata-rata bulanan Mandirancan 2026, hanya bulan yang tercakup."""
    valid = df[df["in_coverage"]].copy()
    valid["bulan"] = valid["Date"].dt.month
    return valid.groupby(["IBT", "bulan"])["mw_out"].agg(["mean", "max", "count"]).reset_index()


def load_ibt_mandirancan_2026_horizontal() -> pd.DataFrame:
    """Versi horizontal 2026 (dari berkas gabungan di data mentah)."""
    path = IBT_2026_DIR / "IBT_MANDIRANCAN_GABUNGAN_HORIZONTAL.csv"
    df = pd.read_csv(path, parse_dates=["Date"])
    return df


# ---------------------------------------------------------------------------
# Ringkasan gabungan
# ---------------------------------------------------------------------------

def dataset_inventory() -> pd.DataFrame:
    """Daftar berkas/ dataset utama untuk tabel cakupan pada notebook."""
    return pd.DataFrame([
        {"dataset": "Nerda Harian 2025", "berkas": "Nerda Harian Dataset.xlsx",
         "periode": "1 Jan - 31 Des 2025", "resolusi": "harian", "baris": 365,
         "unit": "MW, sistem"},
        {"dataset": "Logsheet Nerda Recap", "berkas": "Logsheet.xlsx",
         "periode": "1 hari snapshot", "resolusi": "30 menit", "baris": 48,
         "unit": "MW, sistem"},
        {"dataset": "Data kit KEV", "berkas": "data kit kev.xlsx",
         "periode": "7 - 14 Agu 2025", "resolusi": "30 menit", "baris": 384,
         "unit": "MW, regional"},
        {"dataset": "Beban IBT 2025", "berkas": "ibt-2025/*.xlsx (25 unit)",
         "periode": "1 Jan - 31 Des 2025", "resolusi": "30 menit", "baris": 420336,
         "unit": "MW, per IBT"},
        {"dataset": "Mandirancan 2026", "berkas": "Beban IBT-1/2 ... sd Mei 2026.csv",
         "periode": "1 Jan - 31 Mei 2026", "resolusi": "30 menit", "baris": 14486,
         "unit": "MW, per IBT"},
    ])
