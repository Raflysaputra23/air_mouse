# Air Mouse

Aplikasi desktop Windows untuk mengendalikan kursor mouse melalui webcam menggunakan MediaPipe Tasks (`HandLandmarker`), One-Euro Filter 2D, dan Win32 `SendInput`.

## Prasyarat

- Windows 10 atau Windows 11 (64-bit) dengan webcam aktif.
- [uv](https://docs.astral.sh/uv/) terpasang pada sistem (Python 3.12 diatur melalui `.python-version`).
- Koneksi internet saat pemakaian pertama untuk mengunduh otomatis model resmi MediaPipe ke `models/hand_landmarker.task` jika file model belum ada.

## Instalasi dan Menjalankan

Sinkronkan dependensi proyek terlebih dahulu:

```powershell
uv sync
```

Jalankan aplikasi dengan konfigurasi bawaan:

```powershell
uv run air-mouse
```

### Opsi CLI

```powershell
uv run air-mouse --help
uv run air-mouse --config config.json --kamera 0
uv run air-mouse --tanpa-hud
```

- `--config <path>`: menentukan path file konfigurasi JSON (default: `config.json`; jika file tidak ditemukan, aplikasi memakai pengaturan bawaan).
- `--kamera <indeks>`: menimpa `indexKamera` pada konfigurasi (berguna jika laptop memiliki lebih dari satu kamera).
- `--tanpa-hud`: memulai aplikasi tanpa menampilkan jendela preview HUD di awal (tetap bisa dimunculkan lagi dengan `F9`).

### Shortcut Toggle 1-Klik & `Ctrl+Alt+M` (Tanpa Terminal)

Aplikasi dapat dipasang sebagai shortcut Windows `Air Mouse.lnk` (di Desktop, Start Menu, dan folder proyek) yang berjalan tanpa jendela konsol memakai `pythonw.exe` langsung dalam mode mini status:

- **Nyalakan / Matikan:** klik shortcut `Air Mouse` (atau pin ke **Taskbar** Windows untuk akses 1-klik) maupun tekan **`Ctrl+Alt+M`**. Klik/tekan lagi atau tekan `F10` untuk mematikan dengan aman.
- **Pasang ulang shortcut:** jalankan `uv run air-mouse-shortcut` (tambahkan `--tanpa-desktop` / `--tanpa-start-menu` / `--hotkey CTRL+ALT+M` bila perlu).

## Daftar Gestur

| Gestur | Posisi Tangan | Aksi Mouse |
|---|---|---|
| Gerak Kursor (`GERAK`) | Hanya jari telunjuk lurus penuh; tengah, manis, kelingking terlipat | Memindahkan kursor di dalam batas *active zone* |
| Diam (`DIAM`) | Posisi lain di luar gestur aktif, termasuk menggenggam seluruh jari tanpa ada yang terangkat, jari tengah/manis/kelingking saja terangkat, atau telapak terbuka < 1.5 detik | Kursor ditahan diam (aman untuk membenahi posisi tangan tanpa klik atau drag) |
| Klik Kiri | Cubit cepat ujung jempol dan telunjuk (`>= 20 ms`), lepas `< 360 ms` | Klik kiri sekali (kursor otomatis ditahan dan ditarik ke titik bidik tepat sebelum jari turun mencubit) |
| Double Click (`DBL-CLICK`) | Dua kali cubit kiri dalam `<= 400 ms` dan radius `<= 45 px` | Klik kiri kedua mengunci titik klik pertama |
| Drag & Drop (`DRAG`) | Cubit jempol dan telunjuk lalu tahan `>= 360 ms`, lepas untuk drop | Menahan klik kiri selama digerakkan lalu melepas |
| Klik Kanan (`CUBIT_KANAN`) | Angkat telunjuk + jari tengah, lalu cubit jempol dan jari tengah (`>= 60 ms`) | Klik kanan satu kali per cubitan |
| Scroll (`SCROLL`) | Angkat telunjuk + jari tengah (jadi titik netral), lalu geser sedikit dan tahan di atas/bawah titik netral | Scroll kontinu ke atas atau bawah sesuai jarak dari titik netral |
| Pause / Resume (`PAUSE`) | Angkat telapak tangan tegak ke atas dengan seluruh 5 jari lurus terbuka `>= 1.5 detik` | Menghentikan sementara atau mengaktifkan kembali kontrol mouse |

Aplikasi otomatis mengunci ke **1 tangan pertama** yang masuk frame; tangan kedua yang masuk akan diabaikan sampai tangan pertama keluar dari frame selama beberapa frame. Jika tangan keluar dari kamera, aplikasi masuk `PAUSE`, atau program ditutup saat drag aktif, tombol klik kiri dilepas otomatis agar tidak tertahan di Windows.

## Shortcut Keyboard

### Global Hotkey (bekerja saat jendela lain aktif)

- `F8`: Pause atau Resume kontrol mouse
- `F9`: Tampilkan atau sembunyikan jendela `Air Mouse HUD`
- `F10`: Keluar dari aplikasi

### Shortcut Lokal (saat jendela `Air Mouse HUD` fokus)

- `H`: Sembunyikan jendela HUD
- `Q` atau `Esc` (atau tombol tutup `X`): Keluar dari aplikasi

## Konfigurasi Opsional (`config.json`)

Buat file `config.json` di folder proyek jika ingin menyesuaikan sensitivitas atau batas area gerak tangan. Field yang tidak dicantumkan akan memakai nilai bawaan.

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
    "marginAtas": 0.15,
    "marginBawah": 0.25
  },
  "minCutoff": 0.55,
  "beta": 0.007,
  "deadzoneKursorPx": 3.5,
  "ambangPreCubit": 0.33,
  "ambangCubitMasuk": 0.26,
  "ambangCubitKeluar": 0.31,
  "ambangDragKeluar": 0.33,
  "ambangKlikKananMasuk": 0.26,
  "ambangKlikKananKeluar": 0.34,
  "durasiDragMs": 360,
  "durasiKonfirmasiLepasDragMs": 40,
  "durasiKonfirmasiCubitMs": 20,
  "durasiKonfirmasiKlikKananMs": 60,
  "jedaDoubleClickMs": 400,
  "radiusDoubleClickPx": 45,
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
  "durasiPudarMiniStatusMs": 2500
}
```

Catatan penting saat mengubah `config.json`:

- `marginKiri + marginKanan` dan `marginAtas + marginBawah` harus kurang dari `1.0`.
- `ambangCubitMasuk < ambangCubitKeluar <= ambangPreCubit`, `ambangCubitKeluar <= ambangDragKeluar`, dan `ambangKlikKananMasuk < ambangKlikKananKeluar` harus tetap terpenuhi jika ambang histeresis ikut diubah.
- Ubah `"invertScroll": true` jika ingin membalik arah scroll dua jari.
- Saat jendela preview HUD disembunyikan (`F9`, `h`, atau minimize), mini status di atas-tengah layar otomatis aktif dan memudar halus setelah stabil (diatur lewat `tampilMiniStatus` dan `durasiPudarMiniStatusMs`).

## Pengujian Otomatis

```powershell
uv run pytest -v
```
