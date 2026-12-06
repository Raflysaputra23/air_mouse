@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo === Hapus Instalasi Air Mouse ===
echo ============================================
echo.

set "FOLDER_DESKTOP="
for /f "usebackq delims=" %%D in (`powershell -NoProfile -NonInteractive -Command "[Environment]::GetFolderPath('Desktop')"`) do set "FOLDER_DESKTOP=%%D"
if defined FOLDER_DESKTOP (
    if exist "%FOLDER_DESKTOP%\Air Mouse.lnk" (
        del /f /q "%FOLDER_DESKTOP%\Air Mouse.lnk"
        echo Shortcut Desktop dihapus.
    )
)
if exist "%USERPROFILE%\Desktop\Air Mouse.lnk" (
    del /f /q "%USERPROFILE%\Desktop\Air Mouse.lnk"
    echo Shortcut Desktop lokal dihapus.
)
if exist "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Air Mouse.lnk" (
    del /f /q "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Air Mouse.lnk"
    echo Shortcut Start Menu dihapus.
)
if exist "%~dp0Air Mouse.lnk" (
    del /f /q "%~dp0Air Mouse.lnk"
    echo Shortcut folder proyek dihapus.
)

echo.
set /p HAPUS_VENV="Hapus juga virtual environment (.venv)? [y/N]: "
if /i "%HAPUS_VENV%"=="y" (
    if exist "%~dp0.venv" (
        rmdir /s /q "%~dp0.venv"
        echo Folder .venv berhasil dihapus.
    ) else (
        echo Folder .venv tidak ditemukan.
    )
)

echo.
echo Penghapusan selesai. File proyek dan config.json tetap dipertahankan.
pause
exit /b 0
