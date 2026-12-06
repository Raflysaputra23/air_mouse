import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys

import cv2
import numpy as np

_UKURAN_IKON: tuple[int, ...] = (32, 48, 256)
_ARGUMEN_SHORTCUT = "-m air_mouse.peluncur --tanpa-hud"


def _gambarIkonSatuUkuran(ukuran: int) -> np.ndarray:
    skala = 2
    s = ukuran * skala
    bgr = np.zeros((s, s, 3), dtype=np.uint8)
    alpha = np.zeros((s, s), dtype=np.uint8)

    margin = max(2, round(s * 0.06))
    radius = max(4, round(s * 0.22))
    x0, y0 = margin, margin
    x1, y1 = s - margin - 1, s - margin - 1

    # buat mask kotak sudut membulat pada resolusi 2x agar tepi halus
    cv2.rectangle(alpha, (x0 + radius, y0), (x1 - radius, y1), 255, -1)
    cv2.rectangle(alpha, (x0, y0 + radius), (x1, y1 - radius), 255, -1)
    for cx, cy in (
        (x0 + radius, y0 + radius),
        (x1 - radius, y0 + radius),
        (x0 + radius, y1 - radius),
        (x1 - radius, y1 - radius),
    ):
        cv2.circle(alpha, (cx, cy), radius, 255, -1, cv2.LINE_AA)

    bgr[:] = (36, 28, 24)
    tebalTepi = max(2, round(s * 0.025))
    warnaTepi = (98, 84, 75)
    cv2.line(bgr, (x0 + radius, y0), (x1 - radius, y0), warnaTepi, tebalTepi, cv2.LINE_AA)
    cv2.line(bgr, (x0 + radius, y1), (x1 - radius, y1), warnaTepi, tebalTepi, cv2.LINE_AA)
    cv2.line(bgr, (x0, y0 + radius), (x0, y1 - radius), warnaTepi, tebalTepi, cv2.LINE_AA)
    cv2.line(bgr, (x1, y0 + radius), (x1, y1 - radius), warnaTepi, tebalTepi, cv2.LINE_AA)
    cv2.ellipse(bgr, (x0 + radius, y0 + radius), (radius, radius), 0, 180, 270, warnaTepi, tebalTepi, cv2.LINE_AA)
    cv2.ellipse(bgr, (x1 - radius, y0 + radius), (radius, radius), 0, 270, 360, warnaTepi, tebalTepi, cv2.LINE_AA)
    cv2.ellipse(bgr, (x0 + radius, y1 - radius), (radius, radius), 0, 90, 180, warnaTepi, tebalTepi, cv2.LINE_AA)
    cv2.ellipse(bgr, (x1 - radius, y1 - radius), (radius, radius), 0, 0, 90, warnaTepi, tebalTepi, cv2.LINE_AA)

    # gambar dua busur sinyal tipis berwarna biru-cyan di kanan-atas
    pusatSinyal = (round(s * 0.60), round(s * 0.36))
    tebalSinyal = max(2, round(s * 0.045))
    for faktorRadius in (0.14, 0.24):
        radSinyal = max(3, round(s * faktorRadius))
        cv2.ellipse(
            bgr,
            pusatSinyal,
            (radSinyal, radSinyal),
            0,
            -80,
            10,
            (235, 195, 70),
            tebalSinyal,
            cv2.LINE_AA,
        )

    # gambar panah kursor putih bersih di tengah-kiri
    poligonPanah = np.array(
        [
            [round(s * 0.28), round(s * 0.24)],
            [round(s * 0.28), round(s * 0.74)],
            [round(s * 0.42), round(s * 0.61)],
            [round(s * 0.51), round(s * 0.79)],
            [round(s * 0.59), round(s * 0.75)],
            [round(s * 0.50), round(s * 0.57)],
            [round(s * 0.67), round(s * 0.57)],
        ],
        dtype=np.int32,
    )
    cv2.fillPoly(bgr, [poligonPanah], (248, 250, 252), lineType=cv2.LINE_AA)

    bgra2x = np.empty((s, s, 4), dtype=np.uint8)
    bgra2x[:, :, :3] = bgr
    bgra2x[:, :, 3] = alpha
    return cv2.resize(bgra2x, (ukuran, ukuran), interpolation=cv2.INTER_AREA)


def buatIkonAirMouse(pathOutput: Path) -> Path:
    pathOutput.parent.mkdir(parents=True, exist_ok=True)
    daftarPayload: list[tuple[int, bytes]] = []
    for ukuran in _UKURAN_IKON:
        gambarBgra = _gambarIkonSatuUkuran(ukuran)
        ok, bufferPng = cv2.imencode(".png", gambarBgra)
        if not ok:
            raise RuntimeError(f"Gagal mengenkode ikon PNG ukuran {ukuran}")
        daftarPayload.append((ukuran, bufferPng.tobytes()))

    jumlah = len(daftarPayload)
    header = struct.pack("<HHH", 0, 1, jumlah)
    offset = 6 + (16 * jumlah)
    daftarEntry: list[bytes] = []
    for ukuran, payload in daftarPayload:
        ukuranByte = 0 if ukuran >= 256 else ukuran
        daftarEntry.append(
            struct.pack(
                "<BBBBHHII",
                ukuranByte,
                ukuranByte,
                0,
                0,
                1,
                32,
                len(payload),
                offset,
            )
        )
        offset += len(payload)

    isiIco = b"".join([header, *daftarEntry, *(payload for _, payload in daftarPayload)])
    pathOutput.write_bytes(isiIco)
    return pathOutput


def buatFileShortcutLnk(
    pathShortcut: Path,
    targetExe: Path,
    argumen: str,
    direktoriKerja: Path,
    pathIkon: Path,
    *,
    hotkey: str = "",
    deskripsi: str = "",
) -> Path:
    pathShortcut.parent.mkdir(parents=True, exist_ok=True)
    envBaru = os.environ.copy()
    envBaru["AM_LNK_PATH"] = str(pathShortcut)
    envBaru["AM_LNK_TARGET"] = str(targetExe)
    envBaru["AM_LNK_ARGS"] = argumen
    envBaru["AM_LNK_WORKDIR"] = str(direktoriKerja)
    envBaru["AM_LNK_ICON"] = f"{pathIkon},0"
    envBaru["AM_LNK_HOTKEY"] = hotkey
    envBaru["AM_LNK_DESC"] = deskripsi

    skripPs = (
        "$shell = New-Object -ComObject WScript.Shell; "
        "$sc = $shell.CreateShortcut($env:AM_LNK_PATH); "
        "$sc.TargetPath = $env:AM_LNK_TARGET; "
        "$sc.Arguments = $env:AM_LNK_ARGS; "
        "$sc.WorkingDirectory = $env:AM_LNK_WORKDIR; "
        "$sc.IconLocation = $env:AM_LNK_ICON; "
        "$sc.Description = $env:AM_LNK_DESC; "
        "if ($env:AM_LNK_HOTKEY) { $sc.Hotkey = $env:AM_LNK_HOTKEY }; "
        "$sc.Save()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", skripPs],
        env=envBaru,
        check=True,
        capture_output=True,
        text=True,
    )
    return pathShortcut


def _cariTargetPythonw(direktoriProyek: Path) -> Path:
    kandidatVenv = direktoriProyek / ".venv" / "Scripts" / "pythonw.exe"
    if kandidatVenv.is_file():
        return kandidatVenv
    kandidatExe = Path(sys.executable)
    pythonwSebelah = kandidatExe.with_name("pythonw.exe")
    if pythonwSebelah.is_file():
        return pythonwSebelah
    return kandidatExe


def _cariFolderDesktop() -> Path:
    try:
        hasil = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "[Environment]::GetFolderPath('Desktop')",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        teksDesktop = hasil.stdout.strip()
        if teksDesktop:
            return Path(teksDesktop)
    except Exception:
        pass
    return Path.home() / "Desktop"


def pasangSemuaShortcut(
    direktoriProyek: Path,
    *,
    pasangDesktop: bool = True,
    pasangStartMenu: bool = True,
    hotkey: str = "CTRL+ALT+M",
) -> dict[str, Path]:
    akarProyek = Path(direktoriProyek).resolve()
    targetExe = _cariTargetPythonw(akarProyek)
    pathIkon = buatIkonAirMouse(akarProyek / "assets" / "air_mouse.ico")
    deskripsi = "Nyalakan atau matikan Air Mouse (tanpa terminal)"

    hasil: dict[str, Path] = {"ikon": pathIkon}
    hasil["proyek"] = buatFileShortcutLnk(
        akarProyek / "Air Mouse.lnk",
        targetExe,
        _ARGUMEN_SHORTCUT,
        akarProyek,
        pathIkon,
        hotkey="",
        deskripsi=deskripsi,
    )
    if pasangDesktop:
        hasil["desktop"] = buatFileShortcutLnk(
            _cariFolderDesktop() / "Air Mouse.lnk",
            targetExe,
            _ARGUMEN_SHORTCUT,
            akarProyek,
            pathIkon,
            hotkey=hotkey,
            deskripsi=deskripsi,
        )
    if pasangStartMenu:
        appData = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        pathStartMenu = (
            Path(appData)
            / "Microsoft"
            / "Windows"
            / "Start Menu"
            / "Programs"
            / "Air Mouse.lnk"
        )
        hasil["startMenu"] = buatFileShortcutLnk(
            pathStartMenu,
            targetExe,
            _ARGUMEN_SHORTCUT,
            akarProyek,
            pathIkon,
            hotkey="",
            deskripsi=deskripsi,
        )
    return hasil


def _tentukanDirektoriProyek(
    pathModul: Path | None = None,
    cwd: Path | None = None,
) -> Path:
    kandidat = (pathModul or Path(__file__)).resolve().parents[2]
    if (kandidat / "pyproject.toml").is_file():
        return kandidat
    return (cwd or Path.cwd()).resolve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="air-mouse-shortcut",
        description="Buat ikon dan shortcut toggle Air Mouse di proyek, Desktop, dan Start Menu.",
    )
    parser.add_argument(
        "--tanpa-desktop",
        action="store_true",
        help="Lewati pembuatan shortcut di Desktop",
    )
    parser.add_argument(
        "--tanpa-start-menu",
        action="store_true",
        help="Lewati pembuatan shortcut di Start Menu",
    )
    parser.add_argument(
        "--hotkey",
        default="CTRL+ALT+M",
        help="Kombinasi tombol shortcut Windows (default: CTRL+ALT+M)",
    )
    args = parser.parse_args(argv)

    direktoriProyek = _tentukanDirektoriProyek()
    hasil = pasangSemuaShortcut(
        direktoriProyek,
        pasangDesktop=not args.tanpa_desktop,
        pasangStartMenu=not args.tanpa_start_menu,
        hotkey=args.hotkey,
    )
    for nama, pathFile in hasil.items():
        print(f"{nama}: {pathFile}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
