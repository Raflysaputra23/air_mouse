import contextlib
import ctypes
from ctypes import wintypes
import io
import sys
from typing import Any, Callable

from air_mouse.main import jalankanAplikasi
from air_mouse.pengendali_instance import PengendaliInstance

_MB_ICONERROR = 0x00000010


def _tampilkanPesanErrorWin32(pesan: str) -> None:
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.MessageBoxW.argtypes = [
            wintypes.HWND,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.UINT,
        ]
        user32.MessageBoxW.restype = ctypes.c_int
        user32.MessageBoxW(None, pesan, "Air Mouse", _MB_ICONERROR)
    except Exception:
        pass


def jalankanToggle(
    argv: list[str] | None = None,
    *,
    pengendali: Any | None = None,
    jalankanFn: Callable[..., int] | None = None,
    tampilkanErrorFn: Callable[[str], None] | None = None,
) -> int:
    daftarArgumen = list(sys.argv[1:] if argv is None else argv)
    if not daftarArgumen:
        daftarArgumen = ["--tanpa-hud"]

    pengendaliAktif = pengendali if pengendali is not None else PengendaliInstance()
    if not pengendaliAktif.cobaKunci():
        # matikan instance yang sedang berjalan bila shortcut ditekan ulang
        pengendaliAktif.kirimSinyalBerhenti()
        return 0

    try:
        fungsiJalankan = jalankanFn if jalankanFn is not None else jalankanAplikasi
        tampilkanError = (
            tampilkanErrorFn if tampilkanErrorFn is not None else _tampilkanPesanErrorWin32
        )
        penampungStderr = io.StringIO()
        if sys.stderr is None:
            with contextlib.redirect_stderr(penampungStderr):
                kodeKeluar = fungsiJalankan(daftarArgumen, pengendaliInstance=pengendaliAktif)
        else:
            kodeKeluar = fungsiJalankan(daftarArgumen, pengendaliInstance=pengendaliAktif)

        if kodeKeluar != 0:
            pesanError = penampungStderr.getvalue().strip() or "Air Mouse gagal dijalankan."
            tampilkanError(pesanError)
        return kodeKeluar
    finally:
        pengendaliAktif.lepaskan()


if __name__ == "__main__":
    raise SystemExit(jalankanToggle())
