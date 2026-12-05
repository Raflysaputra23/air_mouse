@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo === Instalasi Air Mouse (Windows) ===
echo ============================================
echo.

rem cek uv pada PATH atau folder instalasi bawaan
where uv >nul 2>&1
if errorlevel 1 (
    if exist "%USERPROFILE%\.local\bin\uv.exe" set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)
where uv >nul 2>&1
if errorlevel 1 (
    if exist "%USERPROFILE%\.cargo\bin\uv.exe" set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
)
where uv >nul 2>&1
if errorlevel 1 (
    echo [1/4] Memasang uv ^(package manager Python^)...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    if errorlevel 1 (
        echo Gagal memasang uv secara otomatis. Pastikan terhubung ke internet lalu coba lagi.
        pause
        exit /b 1
    )
    if exist "%USERPROFILE%\.local\bin\uv.exe" set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    if exist "%USERPROFILE%\.cargo\bin\uv.exe" set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
) else (
    echo [1/4] uv sudah terpasang.
)

uv --version >nul 2>&1
if errorlevel 1 (
    echo uv belum terdeteksi di sesi ini. Silakan tutup jendela ini lalu jalankan install.bat ulang.
    pause
    exit /b 1
)

echo [2/4] Menyiapkan Python 3.12 dan dependensi aplikasi...
uv sync --no-dev
if errorlevel 1 (
    echo Gagal menyinkronkan dependensi Python. Periksa koneksi internet dan ulangi install.bat.
    pause
    exit /b 1
)

echo [3/4] Menyiapkan model pelacak tangan MediaPipe...
".venv\Scripts\python.exe" -c "from pathlib import Path; from air_mouse.pelacak_tangan import pastikanModelTersedia; print('Model siap:', pastikanModelTersedia(Path('models/hand_landmarker.task')))"
if errorlevel 1 (
    echo Peringatan: Model gagal diunduh sekarang dan akan diunduh otomatis saat aplikasi pertama kali dijalankan.
)

echo [4/4] Memasang shortcut Desktop ^& Start Menu...
".venv\Scripts\python.exe" -m air_mouse.buat_shortcut
if errorlevel 1 (
    echo Gagal membuat shortcut Windows.
    pause
    exit /b 1
)

echo.
echo ============================================
echo Instalasi selesai dan Air Mouse siap dipakai!
echo - Nyalakan / Matikan: klik shortcut "Air Mouse" di Desktop / Start Menu atau tekan Ctrl+Alt+M
echo - Tips: Klik kanan shortcut -^> Pin to taskbar untuk akses 1-klik
echo - Kontrol selama aktif: [F8] Pause/Resume  [F9] Tampil/Sembunyi HUD  [F10] Keluar
echo ============================================
echo.
pause
exit /b 0
