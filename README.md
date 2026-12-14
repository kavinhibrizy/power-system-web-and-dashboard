# Analisis Ketenagalistrikan — Neraca Daya & Beban IBT 2025

Folder ini adalah gabungan **Project 1** (Neraca Daya Harian, Logsheet, data kit KEV) dan **Project 2** (profil beban dan kurva durasi beban IBT 2025, pembanding Mandirancan 2026).

Isinya:

- satu notebook analisis yang sudah dirapikan: [`notebooks/analisis_ketenagalistrikan.ipynb`](notebooks/analisis_ketenagalistrikan.ipynb);
- dashboard web statis dua bahasa (ID/EN) yang menampilkan hasil notebook secara interaktif: [`web/index.html`](web/index.html);
- modul analisis bersama, pipeline pembangun data web, dan test;
- data mentah yang dikelompokkan menurut sumber.

## Angka kunci

| Temuan | Nilai |
|---|---|
| Beban puncak Nerda Harian 2025 | **34.341,9 MW** pada 29 Oktober 2025 |
| Reserve margin akuntansi terendah | **43,5%** pada 24 September 2025 |
| Rasio cadangan operasi terhadap mampu pasok di bawah 15% | **232 hari**; minimum 6,3% |
| Beban gabungan 25 IBT tertinggi | **5.006,6 MW** pada 3 Juli 2025 pukul 18.00 — 50,1% dari 10.000 MW |
| Beban gabungan IBT rata-rata | **3.681,0 MW** |
| Unit dengan rata-rata beban tertinggi | New Tambun IBT I, 236,1 MW |
| Bacaan IBT di atas kapasitas 400 MW | 1 baris: Sukatani IBT II 449,9 MW (112,5%) — perlu verifikasi |
| Mandirancan Jan–Mei | IBT I: 162,2 → 128,8 MW; IBT II: 157,5 → 137,8 MW |

## Struktur folder

```text
analisis-ketenagalistrikan/
├── notebooks/
│   └── analisis_ketenagalistrikan.ipynb   # notebook tunggal gabungan (sudah dieksekusi)
├── src/
│   ├── energy_analysis.py                 # load, validasi, metrik, LDC
│   └── web_export.py                      # payload untuk dashboard web
├── scripts/
│   └── build_data.py                      # bangun cache IBT + data web
├── tests/
│   └── test_energy_analysis.py            # test regresi definisi & angka kunci
├── web/
│   ├── index.html
│   ├── assets/
│   │   ├── app.js
│   │   ├── i18n.js                        # kamus dua bahasa (ID/EN)
│   │   ├── styles.css
│   │   ├── favicon.svg
│   │   └── vendor/plotly.min.js           # Plotly.js 3.6.0, jadi web tetap jalan offline
│   └── data/dashboard-data.js             # data web (dibangun dari notebook)
├── data/
│   ├── raw/
│   │   ├── neraca-harian/                 # dataset, contoh, template Nerda Harian
│   │   ├── operasi-harian/                # Logsheet.xlsx, data kit kev.xlsx
│   │   ├── ibt-2025/                      # 25 file Excel LOAD IBT Tahun 2025
│   │   └── ibt-mandirancan-2026/          # 3 CSV sumber 2026 (diabaikan Git)
│   └── processed/                         # cache CSV; dibuat otomatis, diabaikan Git
├── .github/workflows/pages.yml            # deploy otomatis web/ ke GitHub Pages
├── .gitignore
└── requirements.txt
```

## Cara pakai

### 1. Lihat dashboard web

Buka [`web/index.html`](web/index.html) langsung di browser. Data sudah tertanam di `web/data/dashboard-data.js` dan Plotly.js sudah disertakan lokal, jadi tidak butuh internet atau server.

Dashboard mendukung **dua bahasa**. Gunakan tombol **ID / EN** di sidebar (atau tambahkan `?lang=en` / `?lang=id` pada URL). Preferensi bahasa disimpan di browser, dan seluruh teks statis, label grafik, tanggal, format angka, serta tabel ikut berganti bahasa.

Tema warna mengikuti palet PLN: dark teal `#125D72`, cyan `#14A2BA`, light blue `#E7F6F9`, yellow `#EFE62F`, dan light grey `#D9D9D9`, dengan kartu putih sebagai permukaan data.

Jika ingin menjalankan lewat server lokal:

```bash
python -m http.server 8000 --directory web
# buka http://localhost:8000
```

Yang bisa dilakukan di web:

- **01 Neraca daya** — lihat kurva beban puncak tahunan, ganti metrik cadangan (rasio operasi vs reserve margin), dan telusuri penambahan pembangkit.
- **02 Intraday** — pilih Logsheet atau Data kit KEV per tanggal, atur rentang jam, aktif/nonaktifkan garis parameter, dan klik grafik untuk melihat rincian satu slot.
- **03 Beban IBT** — pilih cabang, unit, dan tanggal untuk profil harian; uji LDC per bulan/tahun; ganti metrik peringkat unit.
- **04 Mandirancan** — bandingkan Januari–Mei 2025 vs 2026 dengan penanda cakupan data.
- **05 Catatan data** — semua isu kualitas dan definisi kunci.

### 2. Jalankan notebook

Aktifkan environment yang punya `pandas`, `openpyxl`, `plotly`, dan kernel Jupyter, lalu buka `notebooks/analisis_ketenagalistrikan.ipynb`. Notebook bisa dijalankan dari folder `notebooks/` maupun dari root proyek.

```bash
pip install -r requirements.txt
jupyter lab   # lalu buka notebooks/analisis_ketenagalistrikan.ipynb
```

Isi notebook mengikuti urutan:

1. lingkungan kerja dan cakupan data;
2. neraca daya harian 2025;
3. dispatcher intraday Logsheet dan data kit KEV;
4. profil beban IBT 2025, LDC, dan Mandirancan 2026;
5. kesimpulan;
6. ekspor ulang data untuk web.

Seluruh sel **markdown** notebook ditulis dalam bahasa Inggris; kode, nama kolom sumber, dan keluaran perhitungan tetap dipertahankan sesuai data aslinya.

### 3. Bangun ulang data web dan cache

```bash
python scripts/build_data.py
# baca ulang 25 Excel IBT (lebih lama, sekitar 1–2 menit):
python scripts/build_data.py --force-cache
```

Langkah ini:

- membaca 25 Excel IBT dari `data/raw/ibt-2025/`;
- menulis cache `data/processed/ibt_2025_gabungan.csv` bila belum ada;
- menghitung ulang seluruh metrik dan menulis `web/data/dashboard-data.js`.

Jika data sumber berubah, jalankan ulang notebook (sel terakhir juga memperbarui data web) atau cukup `scripts/build_data.py`.

### 4. Jalankan test

```bash
python -m unittest discover -s tests -v
```

Test memeriksa definisi RM, konsistensi Logsheet, rekonstruksi data kit, kualitas data IBT, angka puncak, LDC, dan cakupan Mandirancan.

## Data sumber → lokasi baru

| Sumber asli | Lokasi di folder ini |
|---|---|
| `Project 1/pln.ipynb` | digabung dan digantikan oleh `notebooks/analisis_ketenagalistrikan.ipynb` |
| `Project 1/Nerda Harian Dataset.xlsx`, `Contoh Nerda Harian.xlsx`, `Nerda Harian Template.xlsx` | `data/raw/neraca-harian/` |
| `Project 1/Logsheet.xlsx`, `Project 1/data kit kev.xlsx` | `data/raw/operasi-harian/` |
| `Project 2/LOAD IBT Tahun 2025/*.xlsx` | `data/raw/ibt-2025/` (25 file) |
| `Project 2/Beban IBT-1/2 Mandirancan sd Mei 2026.csv`, `IBT_MANDIRANCAN_GABUNGAN_HORIZONTAL.csv` | `data/raw/ibt-mandirancan-2026/` |
| `Project 2/IBT_GABUNGAN_2025.csv` | tidak disalin; dibangun ulang sebagai `data/processed/ibt_2025_gabungan.csv` |
| `Project 2/ibt_ldc.ipynb`, `ibt_load_profile*.ipynb`, `ibt_ldc_template.ipynb` | digabung dan digantikan oleh notebook tunggal |
| `Project 2/merge_ibt_mandirancan.py` | fungsinya disatukan ke `src/energy_analysis.py` dan pipeline `scripts/` |

Folder `Project 1` dan `Project 2` yang asli **tidak diubah atau dihapus**; keduanya tetap menjadi arsip. Arsip zip dan notebook lama sengaja tidak disalin agar folder gabungan tidak berisi duplikat.

## Apa yang diperbaiki dari notebook lama

| Masalah di notebook lama | Perbaikan |
|---|---|
| Empat notebook Project 2 + satu notebook Project 1 saling menyalin kode dan hasil | Satu notebook naratif; logika data dipindah ke modul yang sama dengan pipeline web |
| Sel terakhir `pln.ipynb` menghitung `CADANGAN OPERASI/MAMPU PASOK` lalu melabelinya "Reserve Margin", padahal kolom `RM` sumber adalah `(Daya Mampu Netto − Beban Puncak)/Beban Puncak` | Kedua metrik dipisah dengan nama, definisi, dan grafik masing-masing |
| LDC mengelompokkan data IBT per tanggal (menjumlahkan 48 nilai setengah jam) lalu membaginya dengan 90 MW dan memakai sumbu bulan | LDC memakai nilai setengah jam; kapasitas 400 MW per IBT sesuai data; unit parsial dan kapasitas armada ditangani eksplisit |
| Template memakai kapasitas 90 MW, sedangkan kolom `KAPASITAS` sumber 400 MW | Satu konstanta `IBT_CAPACITY_MW = 400.0`; asumsi dapat diubah di satu tempat |
| Label "Pembangkit" dipakai untuk cabang IBT | Diganti "Cabang"/"IBT" |
| `data kit kev.xlsx` punya DMP/RM tersimpan yang hanya terisi 1 baris dan tidak konsisten | DMP dan RM dihitung ulang dari komponen; nilai sumber disimpan sebagai jejak audit |
| Membaca ulang 25 Excel setiap kali notebook dibuka | Cache CSV di `data/processed/`; dibuat otomatis dari Excel, tidak di-commit |
| Validasi dan isu kualitas data tersebar/tidak terdokumentasi | Test otomatis dan tabel kualitas data di notebook/web |
| Tanggal dan label waktu tidak konsisten (`0.30` vs `00.30`, `24.00` vs `00.00`) | Label diseragamkan; tanggal ganda dipisahkan dari waktu aktual |
| Grafik hanya ada di notebook | Dashboard web statis dengan filter interaktif dan narasi yang sama |

## Catatan metode dan batasan

- **Satuan:** MW untuk daya. Kolom turunan persentase memakai skala 0–100.
- **Reserve margin (RM):** `(DAYA MAMPU NETTO − BEBAN PUNCAK) / BEBAN PUNCAK`. Nilai ini tervalidasi untuk seluruh 365 baris.
- **Rasio cadangan operasi:** `CADANGAN OPERASI / MAMPU PASOK`. Garis 15% pada grafik adalah penanda baca, bukan klaim batas regulasi.
- **DMP:** `KIT + IBT + TRANSFER`.
- **Beban puncak IBT gabungan:** jumlah `mw_out` seluruh unit yang melaporkan pada slot yang sama.
- **Kapasitas IBT:** 400 MW per unit mengikuti kolom `KAPASITAS` data sumber. Ini bukan hasil estimasi. Jika asumsi lapangan berbeda, ubah `IBT_CAPACITY_MW` di `src/energy_analysis.py` lalu build ulang. Persentase pembebanan akan berubah proporsional.
- **LDC:** nilai setengah jam diurutkan menurun. Untuk agregat, kapasitas acuan = jumlah unit aktif terbanyak pada periode × 400 MW.
- **Logsheet dan data kit** adalah potongan operasi regional; BP/DMP-nya tidak sebanding langsung dengan Nerda Harian yang berlingkup sistem.
- **Mandirancan 2026:** berkas berjudul "sd Mei 2026" tetapi berisi baris sampai 31 Desember 2026 dengan nilai nol setelah 31 Mei. Hanya Januari–Mei yang dianalisis.

## Kualitas data

| Isu | Jumlah | Penanganan |
|---|---|---|
| Slot 00.00 tanggal 1 tidak ada di data IBT | 12 slot | Dibaca sebagai null pada grid; tidak diimputasi |
| DELTAMAS IBT III dan IV baru muncul Juli 2025 | 8.826 baris per unit | Ditandai unit parsial; kapasitas mengikuti unit yang melaporkan |
| `mw_out` kosong | 1 nilai | Dibiarkan null |
| `mw_out` negatif | 1.127 baris | Dipertahankan sebagai aliran balik/outlier dan ditandai |
| `mw_out` di atas 400 MW | 1 baris | Ditandai untuk verifikasi; tidak dihapus |
| Frekuensi 0 Hz / PF negatif | 27.867 / 84.526 baris | Tidak dipakai untuk metrik beban; perlu validasi sensor |
| DMP/RM data kit | 1 baris terisi | Dihitung ulang dari komponen |
| Nilai nol Mandirancan 2026 setelah 31 Mei | Juni–Desember | Di luar cakupan, tidak dipakai |

Rincian lengkap ada di bagian 05 dashboard dan di notebook.

## Git dan GitHub

`.gitignore` mengabaikan **semua `*.csv`**, `*.zip`, dan `data/processed/`. Jadi:

- CSV sumber Mandirancan 2026 dan cache CSV IBT tidak akan masuk GitHub;
- data dashboard `web/data/dashboard-data.js` tetap ikut karena itu artefak yang ditampilkan;
- file Excel mentah di `data/raw/` masih dilacak Git. Totalnya puluhan MB; kalau ingin repo lebih ringan, pindahkan `data/raw/*.xlsx` ke Git LFS atau penyimpanan terpisah.

Konsekuensinya, clone baru tidak membawa CSV sumber 2026. Notebook dan `scripts/build_data.py` membutuhkan berkas itu di `data/raw/ibt-mandirancan-2026/` untuk menghitung ulang bagian Mandirancan. Dashboard tetap berfungsi karena `dashboard-data.js` sudah berisi hasil olahannya.

Untuk mulai memakai repo baru:

```bash
git init
git add .
git commit -m "Gabungkan analisis neraca daya dan beban IBT 2025"
```

Workflow [`.github/workflows/pages.yml`](.github/workflows/pages.yml) menerbitkan isi `web/` ke GitHub Pages setiap kali branch `main` (atau `master`) berubah. Aktifkan sekali di **Settings → Pages → Source: GitHub Actions**.

## Alat dan versi

Divalidasi dengan Python 3.13, pandas 3.0.5, plotly 6.8.0, dan Plotly.js 3.6.0. Web memakai pustaka lokal, tanpa CDN dan tanpa langkah build.
