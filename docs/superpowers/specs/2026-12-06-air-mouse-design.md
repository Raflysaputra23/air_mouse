# Dokumen Desain: Air Mouse Windows Berbasis Webcam

**Tanggal:** 2026-12-06  
**Pengguna / Pemilik Proyek:** M. Rafly Saputra  
**Pendekatan Terpilih:** Pendekatan 1 — Aplikasi Python Modular Ringan (`MediaPipe Tasks` + `Win32 ctypes` + `OpenCV HUD`)

---

## 1. Tujuan & Alasan (*Intent & Why*)

- **Pengguna & Perangkat Target:** M. Rafly Saputra (Full-stack Web Developer) pada laptop Windows 11 (`Intel N100` 4C/4T, `Intel UHD Graphics` tanpa GPU terpisah, `RAM 8 GB`, webcam `Hy FHD B200`).
- **Tujuan:** Mengendalikan kursor Windows secara langsung, real-time, akurat, dan nyaman lewat gerakan jari di depan webcam laptop (gerak kursor, klik kiri, *double click*, klik kanan, *drag & drop*, dan *scroll*) tanpa menyentuh mouse atau touchpad.
- **Alasan:** Menghadirkan pengalaman kendali komputer ala sentuh udara yang benar-benar enak dipakai sehari-hari (bukan demo patah-patah atau gampang salah klik), dengan arsitektur modular yang mudah diperluas untuk fitur dan gestur tambahan di masa depan.

---

## 2. Goals, Non-Goals, dan Anti-Goals

### Goals
1. **Gerak Kursor Real-Time & Akurat:** Melacak ujung jari telunjuk pada monitor utama Windows 11 (termasuk layar dengan *DPI scaling*), memakai **active zone** di tengah frame kamera agar tangan tetap rileks dan tetap bisa menjangkau seluruh sudut layar.
2. **Paket Gestur Mouse Lengkap:**
   - **Gerak Kursor (`GERAK`):** Jari telunjuk terangkat (jari tengah, manis, dan kelingking terlipat; tidak sedang mencubit).
   - **Klik Kiri (`KLIK_KIRI`):** Cubit cepat ujung jempol (landmark 4) + ujung telunjuk (landmark 8).
   - **Double Click (`DOUBLE_CLICK`):** Dua kali cubit cepat jempol + telunjuk dalam jendela `<= 400 ms`. Jika cubitan kedua dimulai dalam jendela waktu tersebut dan posisi kursor masih dalam radius toleransi `<= 45 px` dari titik klik pertama, kursor mengunci ke titik klik pertama agar pasti terbaca Windows (`SM_CXDOUBLECLK`/`SM_CYDOUBLECLK`) sebagai *double click*; HUD menampilkan status `DBL-CLICK`.
   - **Drag & Drop (`DRAG`):** Cubit jempol + telunjuk lalu tahan `>= 240 ms` → kirim `LEFTDOWN` dan gerakkan kursor mengikuti tangan → kirim `LEFTUP` saat cubitan dilepas.
   - **Klik Kanan (`KLIK_KANAN`):** Cubit cepat jempol (landmark 4) + ujung jari tengah (landmark 12) saat tidak sedang mencubit telunjuk; satu kali pemicu per cubitan (harus lepas dulu sebelum bisa klik kanan lagi).
   - **Scroll (`SCROLL`):** Angkat telunjuk + jari tengah bersamaan (manis & kelingking terlipat, tidak mencubit) lalu gerakkan vertikal naik/turun.
   - **Pause / Resume (`PAUSE`):** Tahan kepal tangan (keempat jari non-jempol terlipat) selama `>= 750 ms` (dengan *cooldown* `1000 ms`), **atau** tekan global hotkey `F8`.
3. **Kenyamanan & Anti-Salah-Klik:**
   - **One-Euro Filter 2D:** Halus/anti-getar saat tangan bergerak pelan untuk membidik tombol kecil, tetap responsif tanpa lag saat tangan digerakkan cepat.
   - **Freeze-on-Pinch:** Begitu jarak jempol–telunjuk masuk zona *pre-pinch* (`SIAP_CUBIT`), posisi kursor ditahan sampai klik selesai (kecuali berlanjut ke `DRAG`), sehingga klik tidak meleset ke bawah saat jari menempel.
   - **Normalisasi & Histeresis:** Seluruh ambang jarak jari dinormalisasi terhadap `skalaTelapak` (jarak Euclidean 2D landmark 0 `WRIST` ke landmark 9 `MIDDLE_FINGER_MCP`) agar konsisten di berbagai jarak tangan dari kamera, dengan ambang masuk lebih ketat daripada ambang keluar untuk mencegah *chattering*.
   - **Safety Release:** Saat tangan hilang dari frame kamera, masuk mode `PAUSE`, terjadi error, atau aplikasi ditutup, seluruh tombol mouse yang sedang ditahan (misalnya saat `DRAG`) **wajib otomatis dilepas** (`LEFTUP`).
4. **Jendela Preview Mini OpenCV (`always-on-top`):** Tampil ringkas di pojok layar dengan tampilan mirror horizontal, kotak *active zone*, 21 landmark + garis sendi jari, indikator garis cubit, FPS, badge status gestur, serta legenda shortcut. Bisa disembunyikan/ditampilkan kapan saja.
5. **Ringan di Intel N100 + RAM 8 GB:** Target 20–30 FPS stabil pada input kamera `640×480`, penggunaan RAM `< 200 MB`.
6. **Arsitektur Modular:** Pemisahan tegas antara pembacaan kamera, pelacakan tangan, mesin gestur (FSM murni yang mudah di-unit-test), kontrol mouse Win32, hotkey global, HUD, dan konfigurasi.

### Non-Goals (Di Luar Scope v1)
- Deteksi dua tangan bersamaan (v1 fokus 1 tangan aktif agar ringan di Intel N100 dan tidak membingungkan kursor).
- Panel GUI slider/pengaturan (`PySide6`/`CustomTkinter`) atau ikon System Tray (dapat ditambahkan di iterasi berikutnya di atas fondasi modul v1).
- Kontrol lintas multi-monitor (v1 fokus pada **monitor utama** Windows).
- Kontrol pada jendela Administrator/UAC atau game *fullscreen exclusive* ber-anti-cheat (dibatasi secara alami oleh Windows UIPI untuk proses non-admin).
- Gestur non-mouse (atur volume, alt-tab, screenshot, zoom).

### Anti-Goals
- Kursor bergetar terus (*jitter*) saat membidik tombol kecil.
- Kursor meleset setiap kali jari mencubit untuk klik kiri.
- Klik tidak sengaja saat tangan santai, lewat di depan kamera, atau saat sedang mengetik.
- FPS turun di bawah 15 FPS di Intel N100.
- Tombol mouse nyangkut tertahan (`LEFTDOWN` tanpa `LEFTUP`) saat tangan hilang atau aplikasi ditutup.

---

## 3. Batasan Teknis & Aturan Proyek (*Constraints*)

- **Hardware & OS:** Windows 11 Home Single Language, Intel N100 (4 core / 4 thread), Intel UHD Graphics (CPU-only), RAM 8 GB, webcam `Hy FHD B200`.
- **Python & Dependency Management:** Mesin memiliki `Python 3.14.10` dan `uv`. Proyek menggunakan **`uv` dengan Python 3.12** (`.python-version = 3.12`, `.venv` lokal) agar mendapat *prebuilt wheel* `mediapipe` dan `opencv-python` secara instan tanpa kompilasi C++.
- **MediaPipe Tasks API (Wajib):** MediaPipe `>= 0.10.31` telah menghapus `mp.solutions`. Proyek wajib memakai **`mediapipe.tasks.python.vision.HandLandmarker`** dengan `RunningMode.VIDEO` (timestamp monotonik dalam milidetik) dan model resmi `hand_landmarker.task` (`float16`) yang disimpan di `models/hand_landmarker.task` (dilengkapi utilitas unduh otomatis bila belum ada).
- **Kontrol Mouse Win32 Native:** Memakai `ctypes` ke `user32.dll` (`SendInput` + `SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)` dengan fallback `SetProcessDPIAware()`). Tidak memakai `pyautogui` agar bebas overhead dan jeda bawaan `0.1` detik.
- **Global Hotkey Aman Saat Mengetik *(Keputusan Kami)*:**
  - Tombol huruf tunggal (`H`, `Q`) tidak dijadikan *global hotkey* karena akan bentrok saat Rafly mengetik di aplikasi lain. Sebagai gantinya, global hotkey memakai tombol fungsi: **`F8`** = Pause/Resume, **`F9`** = Tampilkan/Sembunyikan preview HUD, **`F10`** = Keluar aplikasi.
  - Saat jendela preview OpenCV sedang aktif/fokus, tombol lokal `H` (sembunyikan) dan `Esc`/`Q` (keluar) tetap didukung sebagai shortcut tambahan.
  - Implementasi global hotkey memakai Win32 `RegisterHotKey` pada thread/message-loop ringan (dengan fallback polling `GetAsyncKeyState` jika kombinasi tombol sudah dipakai aplikasi lain), tanpa butuh hak Administrator.
- **Aturan Penulisan Kode Global (Wajib Dipatuhi Saat Implementasi):**
  - Komentar kode **tidak boleh** berbahasa Inggris.
  - Jangan menulis komentar terlalu panjang atau tidak perlu; berikan komentar hanya pada bagian penting menggunakan **bahasa Indonesia** yang singkat dan jelas (contoh: `# ini fungsi smoothing kursor`).
  - Penamaan variabel, array, fungsi, dan identifier menggunakan **campuran bahasa Indonesia dan Inggris** yang mudah dibaca (contoh: `hitungJarakJari`, `posisiKursor`, `cekGesturCubit`, `configAplikasi`).

---

## 4. Pendekatan yang Dipertimbangkan (*Approaches*)

| Pendekatan | Ringkasan | Trade-off | Status |
|---|---|---|---|
| **Pendekatan 1: Python Modular Ringan (`MediaPipe Tasks` + `Win32 ctypes` + `OpenCV HUD`)** | Deteksi 21 landmark di CPU via MediaPipe Tasks, kontrol mouse langsung Win32 `SendInput`, preview mini OpenCV. | Pengaturan masih via `config.json`/hotkey (belum ada slider GUI), tapi paling ringan (`< 200 MB` RAM, 20–30 FPS di N100), latensi sub-ms, dan sangat mudah dikembangkan. | **Dipilih** |
| **Pendekatan 2: Desktop GUI Penuh (`PySide6`/`CustomTkinter` + System Tray)** | Mesin tracking sama, dibungkus panel slider visual dan ikon tray sejak awal. | Overhead UI dan RAM lebih besar sebelum rasa kursor terbukti nyaman; GUI bisa ditambahkan nanti di atas fondasi Pendekatan 1. | Ditolak untuk v1 |
| **Pendekatan 3: Hybrid Python + Web Dashboard Browser** | Tracking di Python, preview & kontrol lewat browser via WebSocket. | Boros RAM di laptop 8 GB karena browser harus terus terbuka dan streaming frame membebani CPU N100. | Ditolak |
| **Alternatif YOLO CPU** | Menggunakan model pose/keypoint YOLO di CPU. | Terlalu lambat di Intel N100 (~3–8 FPS) dan tidak dirancang khusus untuk presisi 21 sendi jari. | Ditolak |

---

## 5. Arsitektur & Detail Desain Teknis

### Diagram Aliran Data

```text
Webcam (640x480, Thread Terpisah)
   │ frame terbaru (mirror)
   ▼
Pelacak Tangan (MediaPipe Tasks HandLandmarker, VIDEO mode)
   │ DataTangan (21 landmark + skalaTelapak)
   ▼
Filter Halus (One-Euro Filter + Active Zone Mapping)
   │ koordinat layar (x, y)
   ▼
Mesin Gestur (FSM Murni + Freeze-on-Pinch + Histeresis)
   │ daftar PerintahAksi
   ▼
Kontrol Mouse Win32 (ctypes SendInput + Safety Release)
   └── paralel ke ──▶ Tampilan HUD Mini OpenCV + Hotkey Global (F8/F9/F10)
```

### Struktur Modul (`src/air_mouse/`)

1. **`src/air_mouse/config.py`**
   - Dataclass `ConfigAplikasi` beserta loader opsional `config.json` di root proyek (jika tidak ada atau field tidak lengkap, pakai nilai default yang aman).
   - Parameter default:
     - **Kamera:** `indexKamera=0`, `lebarFrame=640`, `tinggiFrame=480`, `targetFps=30`, `mirrorHorizontal=True`.
     - **Active Zone (proporsi frame ternormalisasi):** `marginKiri=0.18`, `marginKanan=0.18`, `marginAtas=0.15`, `marginBawah=0.25`.
     - **One-Euro Filter:** `minCutoff=1.2`, `beta=0.04`, `dCutoff=1.0`.
     - **Ambang Gestur (ternormalisasi terhadap `skalaTelapak`):**
       - `ambangPreCubit=0.48`
       - `ambangCubitMasuk=0.32`, `ambangCubitKeluar=0.42`
       - `ambangKlikKananMasuk=0.32`, `ambangKlikKananKeluar=0.42`
       - `durasiDragMs=240`
       - `jedaDoubleClickMs=400`
       - `durasiKepalPauseMs=750`, `cooldownPauseMs=1000`
       - `deadzoneScroll=0.012`, `sensitivitasScroll=900`, `invertScroll=False`
     - **HUD:** `lebarHud=360`, `tinggiHud=270`, `tampilHudAwal=True`.

2. **`src/air_mouse/kamera.py`**
   - Pembaca webcam berbasis *daemon thread* dengan slot frame tunggal terbaru (*latest-frame slot* yang dilindungi lock) agar antrean frame tidak menumpuk dan menyebabkan latensi.
   - Menggunakan backend `cv2.CAP_DSHOW` di Windows agar inisialisasi cepat dan stabil untuk webcam `Hy FHD B200`.
   - Menyediakan penanganan error yang jelas apabila kamera gagal dibuka, sedang dipakai aplikasi lain, atau terputus di tengah jalan.

3. **`src/air_mouse/pelacak_tangan.py`**
   - Wrapper `HandLandmarker` (`RunningMode.VIDEO`, `num_hands=1`, `min_hand_detection_confidence=0.6`, `min_hand_presence_confidence=0.6`, `min_tracking_confidence=0.6`).
   - Menjamin timestamp ke `detect_for_video` selalu naik secara monotonik (`int`, milidetik).
   - Helper `pastikanModelTersedia()` untuk mengecek `models/hand_landmarker.task` dan mengunduh otomatis dari URL resmi Google MediaPipe jika belum ada.
   - Menghasilkan struktur data `DataTangan`: 21 landmark ternormalisasi `(x, y, z)`, status terdeteksi, `skalaTelapak` (jarak Euclidean 2D landmark `0` ke landmark `9`, dengan guard nilai minimum `> 1e-4`), serta indikator jari lurus/terlipat.

4. **`src/air_mouse/filter_halus.py`**
   - Implementasi **One-Euro Filter** 2D independen untuk sumbu X dan Y dengan input timestamp detik (`dt > 0`).
   - Fungsi `petakanKeLayar(xNorm, yNorm, activeZone, lebarLayar, tinggiLayar)` yang memetakan koordinat di dalam kotak *active zone* ke rentang layar `[0, lebarLayar - 1]` dan `[0, tinggiLayar - 1]` dengan *clamping* ketat.
   - Menyediakan `reset()` yang dipanggil ketika tangan baru masuk kembali setelah hilang (`TIDAK_ADA_TANGAN`) atau keluar dari `PAUSE`, sehingga kursor tidak "melompat" akibat riwayat filter lama.

5. **`src/air_mouse/mesin_gestur.py`**
   - *Finite State Machine* (FSM) deterministik murni **tanpa ketergantungan OpenCV atau Win32** agar mudah diuji unit test.
   - **Daftar State:** `TIDAK_ADA_TANGAN`, `PAUSE`, `GERAK`, `SIAP_CUBIT`, `CUBIT_KIRI_TAHAN`, `DRAG`, `CUBIT_KANAN`, `SCROLL`.
   - **Daftar Perintah Output (`PerintahAksi`):** `PindahKursor(x, y)`, `KlikKiri`, `MulaiDrag`, `LepasDrag`, `KlikKanan`, `ScrollVertikal(delta)`, dan informasi status untuk HUD (termasuk penanda sementara `DBL-CLICK` ketika dua `KlikKiri` terjadi dalam `<= 400 ms`).
   - **Aturan Prioritas Evaluasi Tiap Frame:**
     1. Jika `PAUSE` aktif → hanya memantau gestur kepal tangan `>= 750 ms` (memperhatikan `cooldownPauseMs`) untuk kembali aktif; tidak mengeluarkan perintah mouse apa pun.
     2. Jika tangan tidak terdeteksi → bila sebelumnya `DRAG`, keluarkan `LepasDrag`; reset anchor scroll & riwayat klik; pindah ke `TIDAK_ADA_TANGAN`.
     3. Jika state saat ini `DRAG` → kirim `PindahKursor` selama `jarakJempolTelunjuk < ambangCubitKeluar`; begitu `>= ambangCubitKeluar`, keluarkan `LepasDrag` dan kembali ke `GERAK`. *(Kepal-`PAUSE` ditahan selama `DRAG` aktif agar drag berdurasi `>= 750 ms` tidak terputus tidak sengaja; hotkey `F8` tetap bisa mem-pause kapan saja.)*
     4. Jika state saat ini `CUBIT_KIRI_TAHAN` → pertahankan kursor di titik *anchor* (freeze); jika `jarakJempolTelunjuk >= ambangCubitKeluar` sebelum `durasiDragMs`, keluarkan `KlikKiri` (cek jendela `jedaDoubleClickMs` untuk badge HUD `DBL-CLICK` serta simpan `posisiKlikTerakhir` & `waktuKlikTerakhir`) lalu kembali ke `GERAK`; jika durasi mencapai `durasiDragMs` selagi masih mencubit, keluarkan `MulaiDrag` dan masuk ke `DRAG`.
     5. Jika state saat ini `CUBIT_KANAN` → tahan state sampai `jarakJempolTengah >= ambangKlikKananKeluar` sebelum kembali ke `GERAK` (mencegah klik kanan berulang dalam satu cubitan).
     6. Jika kepal tangan (4 jari non-jempol terlipat) ditahan `>= 750 ms` dan melewati cooldown (saat tidak sedang `DRAG` atau `CUBIT_KIRI_TAHAN`) → masuk ke `PAUSE`.
     7. Jika `jarakJempolTelunjuk <= ambangCubitMasuk` → gunakan titik `posisiKlikTerakhir` bila masuk dalam jendela `<= jedaDoubleClickMs` dan jarak ke kursor saat ini `<= 45 px` (keluarkan `PindahKursor` ke titik tersebut agar *double click* tepat di piksel klik pertama), jika tidak gunakan titik *anchor* dari sebelum `SIAP_CUBIT` atau posisi saat ini; lalu masuk ke `CUBIT_KIRI_TAHAN`.
     8. Jika telunjuk dan jari tengah lurus sementara jari manis dan kelingking terlipat (dan tidak sedang mencubit jempol–telunjuk / jempol–tengah) → masuk/pertahankan `SCROLL` *(dievaluasi sebelum `SIAP_CUBIT` agar saat jari tengah baru terangkat untuk scroll tidak nyangkut di *freeze* `SIAP_CUBIT`)*. Hitung delta Y rata-rata landmark `8` & `12` terhadap `anchorScrollY` (diinisialisasi saat masuk `SCROLL`, dan hanya diperbarui ketika perintah scroll dikirim agar *scroll* pelan tetap terakumulasi); bila `|deltaY| > deadzoneScroll`, kirim `ScrollVertikal` (default `invertScroll=False`: gerak jari ke atas = scroll ke atas) dan perbarui `anchorScrollY`.
     9. Jika `jarakJempolTelunjuk <= ambangPreCubit` (dan tidak memenuhi postur `SCROLL`) → simpan titik *anchor* saat baru masuk (atau pakai `posisiKlikTerakhir` bila masuk jendela *double click* `<= jedaDoubleClickMs` dan `<= 45 px`, serta keluarkan `PindahKursor` ke titik tersebut) dan masuk ke `SIAP_CUBIT` (kursor di-freeze).
     10. Jika `jarakJempolTengah <= ambangKlikKananMasuk` dan telunjuk tidak ikut menekuk ke jempol → keluarkan `KlikKanan` dan masuk ke `CUBIT_KANAN`.
     11. Selain itu jika telunjuk lurus → masuk/pertahankan `GERAK` dan keluarkan `PindahKursor` ke posisi hasil filter.

6. **`src/air_mouse/kontrol_mouse.py`**
   - Eksekutor input mouse Win32 memakai `ctypes` (`user32.SendInput`).
   - Memanggil `SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)` (dengan fallback `SetProcessDPIAware()`) pada awal inisialisasi, lalu membaca resolusi monitor utama via `GetSystemMetrics(0)` dan `GetSystemMetrics(1)`.
   - Mengonversi koordinat piksel monitor utama ke koordinat absolut Win32 (`0..65535`) dengan pembulatan yang presisi.
   - Melacak status `sedangDrag` serta menyediakan method `lepasSemuaTombol()` sebagai *safety release* saat aplikasi berhenti, pause, atau terjadi error.

7. **`src/air_mouse/hotkey_global.py`**
   - Mendaftarkan global hotkey Windows `F8` (Pause/Resume), `F9` (Show/Hide HUD), dan `F10` (Quit) memakai Win32 `RegisterHotKey` pada thread message-loop ringan, dengan fallback polling `GetAsyncKeyState` jika salah satu tombol sudah diregistrasikan aplikasi lain.
   - Mengantrekan event hotkey secara *thread-safe* untuk dikonsumsi oleh *main loop*.

8. **`src/air_mouse/tampilan_hud.py`**
   - Mengelola jendela preview mini OpenCV (`360×270`, flag `WND_PROP_TOPMOST = 1`), posisi default di pojok kanan bawah layar.
   - Menampilkan: video mirror, kotak batas *active zone*, 21 landmark + kerangka jari, garis indikator jarak cubit (berubah warna saat `SIAP_CUBIT` dan `CUBIT`/`DRAG`), FPS, badge status gestur, serta teks legenda singkat `[F8] Pause  [F9] Hide  [F10] Quit`.
   - Saat HUD disembunyikan, jendela OpenCV dihancurkan dengan bersih dan dibuat ulang saat ditampilkan kembali; tombol lokal `H` dan `Esc`/`Q` juga ditangani ketika jendela HUD sedang fokus.

9. **`src/air_mouse/main.py`**
   - Orkestrasi *main loop*, parsing argumen CLI (`--config`, `--kamera`, `--tanpa-hud`), sinkronisasi antara hotkey global, kamera, tracker, filter, FSM, kontrol mouse, dan HUD.
   - Blok `try / finally` yang menjamin `lepasSemuaTombol()`, penghentian thread kamera & hotkey, pelepasan resource `HandLandmarker`, dan `cv2.destroyAllWindows()`.

---

## 6. Keputusan Kami vs Diserahkan ke Builder

### Keputusan yang Kami Tetapkan *(untuk dicek oleh Rafly)*
1. **Python 3.12 via `uv` + MediaPipe Tasks API:** Dipilih agar instalasi `mediapipe` dan `opencv-python` cepat via *prebuilt wheel* tanpa error kompilasi di Python 3.14, dan sesuai dengan penghapusan `mp.solutions` di versi MediaPipe terbaru.
2. **Global Hotkey `F8`, `F9`, `F10`:** Dipilih menggantikan tombol huruf (`H`/`Q`) untuk hotkey global supaya aman ketika Rafly mengetik di aplikasi lain (`H`/`Q`/`Esc` tetap aktif secara lokal saat jendela preview OpenCV difokuskan).
3. **Fokus 1 Tangan Aktif & Monitor Utama (v1):** Menjaga beban CPU tetap ringan di Intel N100 dan menghindari konflik posisi kursor.
4. **Arah Scroll Default:** Menggerakkan dua jari ke atas akan melakukan *scroll* ke atas (dapat dibalik lewat opsi `invertScroll: true` di `config.json`).
5. **Konfigurasi Opsional `config.json`:** Disediakan agar sensitivitas kursor, *active zone*, dan durasi gestur bisa disesuaikan tanpa mengedit kode sumber.
6. **Penyempurnaan Aturan FSM *(Keputusan Kami dari Builder Check)*:**
   - **Drag kebal terhadap kepal-`PAUSE`:** Saat `DRAG` atau `CUBIT_KIRI_TAHAN` aktif, deteksi kepal tangan dinonaktifkan sementara agar *drag & drop* lebih dari `750 ms` tidak terputus tidak sengaja (hotkey `F8` tetap dapat mem-pause dan melepas drag kapan saja).
   - **Kunci titik *Double Click*:** Cubitan kedua dalam `<= 400 ms` yang berjarak `<= 45 px` dari klik pertama mengunci posisi ke titik klik pertama agar selalu masuk toleransi piksel *double click* Windows (`SM_CXDOUBLECLK`/`SM_CYDOUBLECLK`).
   - **Scroll akumulatif & prioritas postur:** `SCROLL` memakai `anchorScrollY` akumulatif (hanya di-update setelah scroll terkirim) agar gerak pelan tetap responsif, dan dievaluasi sebelum `SIAP_CUBIT` agar mengangkat dua jari tidak terblokir *freeze* pre-pinch.

### Diserahkan ke Builder
- Rumus geometris penentu jari lurus vs terlipat (misalnya perbandingan rasio jarak `tip-to-wrist` vs `pip-to-wrist` agar tetap akurat saat tangan sedikit miring).
- Palet warna spesifik dan detail tata letak teks pada HUD OpenCV selama tetap bersih dan berkontras tinggi.
- Rincian struktur `pyproject.toml`, skrip `pytest`, serta penataan logging ringkas.

---

## 7. Strategi Verifikasi

- **Unit Test Otomatis (`pytest` tanpa kamera):**
  - Pengujian `filter_halus.py`: pemetaan *active zone* ke batas pojok layar, clamping koordinat, perilaku smoothing One-Euro Filter pada gerakan pelan vs cepat, dan reset saat tangan masuk kembali.
  - Pengujian `mesin_gestur.py`: seluruh transisi state (`TIDAK_ADA_TANGAN`, `GERAK`, `SIAP_CUBIT`, `CUBIT_KIRI_TAHAN`, `DRAG`, `CUBIT_KANAN`, `SCROLL`, `PAUSE`), *freeze-on-pinch*, deteksi jendela *double click*, histeresis masuk/keluar, *cooldown* kepal tangan, serta *safety release* `LepasDrag` saat tangan hilang atau di-pause.
  - Pengujian `kontrol_mouse.py`: verifikasi pemetaan koordinat absolut Win32 (`0..65535`) dan perilaku `lepasSemuaTombol()` menggunakan mock `SendInput`.
- **Smoke Test Langsung di Laptop Target:**
  - Uji jalan di Windows 11 (`Intel N100` + webcam `Hy FHD B200`) untuk memastikan model `hand_landmarker.task` terunduh dan dimuat tanpa error, FPS stabil ~20–30 FPS, seluruh gestur responsif tanpa *jitter* berlebih, `F8`/`F9`/`F10` bekerja mulus saat jendela lain aktif, dan tidak ada tombol mouse yang tertahan saat keluar aplikasi.
