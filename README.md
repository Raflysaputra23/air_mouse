# Air Mouse

Aplikasi desktop Windows untuk mengendalikan kursor mouse melalui webcam menggunakan MediaPipe Tasks (`HandLandmarker`), One-Euro Filter 2D, dan Win32 `SendInput`.

## Fitur Utama

- **Pelacakan Cepat & Ringan:** Default mode 1 tangan (`maksTangan = 1`), *adaptive idle throttling* saat tidak ada tangan atau `PAUSE`, buffer kamera/RGB reusable, dan deduplikasi `SendInput`.
- **Kursor Halus & Stabil:** One-Euro Filter 2D skala piksel, *soft deadzone*, dan kompensasi gerak kecil sebelum cubit agar klik tepat sasaran.
- **Gestur Lengkap:** Gerak kursor, diam otomatis saat mengepal/postur non-kursor, klik kiri, *double click*, *drag & drop*, klik kanan, *scroll* kontinu dua jari, serta *pause/resume* telapak terbuka.
- **Mode Latar Belakang Nyaman:** Shortcut 1-klik tanpa terminal (`pythonw.exe`), hotkey global `Ctrl+Alt+M`, serta indikator status mini mengambang di atas-tengah layar yang otomatis memudar saat stabil.

## Prasyarat

- **Windows 10 atau Windows 11 (64-bit)** dengan webcam aktif.
- Koneksi internet saat instalasi pertama untuk menyiapkan runtime Python/dependensi dan mengunduh otomatis model resmi MediaPipe (`models/hand_landmarker.task`).

## Instalasi Cepat (Siap Pakai)

### Cara 1 — Instalasi 1-Klik via `install.bat` (Disarankan)

1. Unduh proyek ini (`git clone` atau klik **Code -> Download ZIP** di GitHub lalu ekstrak).
2. Klik ganda file **`install.bat`** di folder proyek.
3. Skrip akan otomatis:
   - Memasang [uv](https://docs.astral.sh/uv/) (jika belum terpasang) dan Python 3.12 terisolasi.
   - Menginstall semua dependensi di `.venv`.
   - Mengunduh model `models/hand_landmarker.task` agar peluncuran pertama langsung instan.
   - Membuat shortcut **`Air Mouse`** di **Desktop**, **Start Menu**, dan folder proyek (lengkap dengan hotkey **`Ctrl+Alt+M`**).

> **Catatan:** Untuk mencopot shortcut dan `.venv` kapan saja tanpa menghapus kode atau `config.json`, jalankan **`uninstall.bat`**.

### Cara 2 — Manual via `uv`

```powershell
uv sync --no-dev
uv run air-mouse-shortcut
```

Untuk menjalankan langsung lewat terminal:

```powershell
uv run air-mouse
```

### Cara 3 — Manual via Python 3.12 + `pip`

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
python -m air_mouse.buat_shortcut
air-mouse
```

## Cara Menjalankan & Mematikan

- **Tanpa Terminal (1-Klik):** Klik shortcut **`Air Mouse`** di Desktop / Start Menu (atau klik kanan shortcut -> **Pin to taskbar** untuk akses 1-klik) maupun tekan **`Ctrl+Alt+M`**. Klik shortcut atau tekan `Ctrl+Alt+M` / `F10` lagi untuk mematikan aplikasi dengan aman.
- **Lewat Terminal (Opsi CLI):**

```powershell
uv run air-mouse --help
uv run air-mouse --config config.json --kamera 0
uv run air-mouse --tanpa-hud
```

- `--config <path>`: menentukan path file konfigurasi JSON (default: `config.json`; jika tidak ada, aplikasi memakai pengaturan bawaan).
- `--kamera <indeks>`: menimpa `indexKamera` pada konfigurasi (berguna jika perangkat memiliki lebih dari satu webcam).
- `--tanpa-hud`: langsung berjalan dengan indikator mini status tanpa membuka jendela preview HUD di awal (tetap bisa dimunculkan lagi dengan `F9`).

## Daftar Gestur

| Gestur | Posisi Tangan | Aksi Mouse |
|---|---|---|
| Gerak Kursor (`GERAK`) | Hanya jari telunjuk lurus penuh; tengah, manis, kelingking terlipat | Memindahkan kursor di dalam batas *active zone* |
| Diam (`DIAM`) | Menggenggam seluruh jari (mengepal penuh), posisi selain gestur aktif, atau telapak terbuka `< 1.5 detik` | Kursor ditahan diam tanpa klik atau drag |
| Klik Kiri | Menunjuk dulu, lalu cubit cepat ujung jempol dan telunjuk (`>= 20 ms`), lepas `< 450 ms` | Klik kiri sekali pada titik bidik sebelum jari turun |
| Double Click (`DBL-CLICK`) | Dua kali cubit kiri dalam `<= 500 ms` dan radius `<= 90 px` | Klik kiri ganda dengan mengunci posisi klik pertama |
| Drag & Drop (`DRAG`) | Cubit jempol dan telunjuk lalu tahan `>= 450 ms`, lepas atau kepal untuk drop | Menahan klik kiri selama digerakkan lalu melepas |
| Klik Kanan (`CUBIT_KANAN`) | Angkat telunjuk + jari tengah, lalu cubit jempol dan jari tengah (`>= 60 ms`) | Klik kanan sekali per cubitan |
| Scroll (`SCROLL`) | Angkat telunjuk + jari tengah (titik netral), lalu geser sedikit ke atas/bawah | Scroll kontinu sesuai jarak dari titik netral |
| Pause / Resume (`PAUSE`) | Angkat telapak tangan tegak ke atas dengan 5 jari terbuka `>= 1.5 detik` | Menjeda sementara atau mengaktifkan kembali kontrol mouse |

Untuk mencapai taskbar, cukup turunkan ujung jari sampai garis bawah kotak area aktif, tidak perlu ditundukkan tajam. Klik dan drag baru sengaja diabaikan saat telunjuk menunduk tajam, karena di posisi itu kamera melihat jempol dan telunjuk seolah bersentuhan.

Klik kiri hanya aktif bila tangan baru saja dalam posisi menunjuk (`GERAK`), sehingga tangan santai atau tangan yang baru masuk kamera tidak memicu klik. Setelah mengepal atau `PAUSE`, tunjuk sebentar sebelum mencubit lagi.

Jika tangan keluar dari kamera atau mengepal saat drag aktif, tombol klik kiri otomatis dilepas setelah sekitar `0.1` detik (kedipan deteksi yang lebih singkat diabaikan). `PAUSE` lewat `F8` dan penutupan program melepasnya seketika.

## Shortcut Keyboard

### Global Hotkey (bekerja saat jendela lain aktif)

- `Ctrl+Alt+M`: Nyalakan atau matikan Air Mouse (melalui shortcut Windows)
- `F8`: Pause atau Resume kontrol mouse
- `F9`: Tampilkan atau sembunyikan jendela `Air Mouse HUD`
- `F10`: Keluar dari aplikasi

### Shortcut Lokal (saat jendela `Air Mouse HUD` fokus)

- `H`: Sembunyikan jendela HUD ke mini status
- `Q` atau `Esc` (atau tombol tutup `X`): Keluar dari aplikasi

## Konfigurasi Opsional (`config.json`)

Salin [`config.example.json`](config.example.json) menjadi `config.json` di folder proyek jika ingin menyesuaikan sensitivitas, area aktif, atau mode kinerja. Field yang tidak ditulis akan otomatis memakai nilai bawaan:

```json
{
  "indexKamera": 0,
  "lebarFrame": 640,
  "tinggiFrame": 480,
  "targetFps": 30,
  "mirrorHorizontal": true,
  "areaAktif": {
    "marginKiri": 0.18,
    "marginKanan": 0.18,
    "marginAtas": 0.08,
    "marginBawah": 0.32
  },
  "minCutoff": 0.55,
  "beta": 0.007,
  "deadzoneKursorPx": 3.5,
  "ambangPreCubit": 0.29,
  "ambangCubitMasuk": 0.23,
  "ambangCubitKeluar": 0.28,
  "ambangDragKeluar": 0.29,
  "ambangKlikKananMasuk": 0.25,
  "ambangKlikKananKeluar": 0.32,
  "durasiDragMs": 450,
  "durasiKonfirmasiLepasDragMs": 40,
  "durasiKonfirmasiCubitMs": 20,
  "durasiKonfirmasiKlikKananMs": 60,
  "durasiKonfirmasiTunjukMs": 60,
  "masaBerlakuTunjukMs": 500,
  "masaBerlakuDuaJariMs": 2000,
  "durasiToleransiKedipMs": 100,
  "durasiKonfirmasiScrollMs": 60,
  "jedaDoubleClickMs": 500,
  "radiusDoubleClickPx": 90,
  "durasiPauseTelapakMs": 1500,
  "cooldownPauseMs": 1000,
  "batasFrameLepasKunciTangan": 5,
  "deadzoneScroll": 0.045,
  "sensitivitasScroll": 1800.0,
  "rentangScrollPenuh": 0.16,
  "invertScroll": false,
  "pakaiSemuaMonitor": false,
  "lebarHud": 360,
  "tinggiHud": 270,
  "tampilHudAwal": true,
  "tampilMiniStatus": true,
  "durasiPudarMiniStatusMs": 2500,
  "maksTangan": 1,
  "jedaMasukIdleMs": 1500,
  "intervalInferensiIdleMs": 85
}
```

Catatan penting konfigurasi:

- `marginKiri + marginKanan < 1.0` dan `marginAtas + marginBawah < 1.0`.
- `ambangCubitMasuk < ambangCubitKeluar <= ambangPreCubit`, `ambangCubitKeluar <= ambangDragKeluar`, dan `ambangKlikKananMasuk < ambangKlikKananKeluar`.
- `durasiKonfirmasiTunjukMs` dan `masaBerlakuTunjukMs`: lama menunjuk sebelum klik kiri aktif, dan berapa lama izin itu berlaku.
- `masaBerlakuDuaJariMs`: berapa lama klik kanan tetap diizinkan setelah telunjuk dan jari tengah terakhir terangkat bersama.
- `durasiToleransiKedipMs`: lama tangan hilang atau terbaca mengepal yang masih ditoleransi saat mencubit atau drag.
- `durasiKonfirmasiScrollMs`: lama postur dua jari bertahan sebelum scroll aktif.
- Set `"maksTangan": 2` jika ingin mengaktifkan penguncian otomatis ke tangan pertama saat ada lebih dari satu orang di depan kamera (`1` lebih ringan untuk pemakaian solo).
- Set `"intervalInferensiIdleMs": 0` jika ingin menonaktifkan penghematan FPS saat idle/pause.
- Set `"invertScroll": true` untuk membalik arah scroll dua jari.

## Troubleshooting Singkat

- **Kamera tidak terbuka / salah kamera:** Jalankan dengan `--kamera 1` (atau ubah `"indexKamera"` di `config.json`) dan pastikan webcam tidak sedang dikunci aplikasi lain seperti Zoom/OBS.
- **Muncul peringatan `ADMIN / UIPI`:** Kursor tidak bisa mengklik jendela yang dijalankan sebagai *Administrator* karena isolasi keamanan Windows (UIPI) — jalankan jendela target secara normal atau jalankan terminal sebagai Administrator bila memang diperlukan.
- **Setelah memindahkan atau mengganti nama folder proyek:** Jalankan ulang `install.bat` agar `.venv` dan seluruh shortcut Windows otomatis menyesuaikan folder baru (jika sebelumnya di-pin ke Taskbar, lakukan *Unpin* lalu *Pin to taskbar* ulang).
- **Ingin menghapus instalasi:** Jalankan `uninstall.bat` di folder proyek untuk membersihkan shortcut dan `.venv`.

## Mengukur Akurasi Gestur

```powershell
uv run air-mouse-rekam
uv run air-mouse-evaluasi rekaman/<nama-berkas>.jsonl
```

Tutup Air Mouse lebih dulu karena keduanya memakai kamera yang sama. `air-mouse-rekam` memandu 11 sesi gestur tanpa menggerakkan mouse dan menyimpan koordinat titik tangan ke folder `rekaman/`, tanpa gambar atau video. Tambahkan `--paket kamera` untuk merekam 8 sesi khusus dengan tangan condong ke arah kamera, atau `--paket taskbar` untuk 5 sesi menunjuk ke taskbar dan scroll condong. `air-mouse-evaluasi` memutar ulang rekaman itu dan menghitung aksi yang salah atau terlewat di tiap sesi.

## Pengujian Otomatis

```powershell
uv run pytest -v
```

## Lisensi & Hak Cipta

Copyright (c) 2026 **M. Rafly Saputra**.

Proyek ini dirilis di bawah lisensi [MIT License](LICENSE).
