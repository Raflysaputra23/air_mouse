import ctypes
from ctypes import wintypes
import time
from typing import Any

import cv2
import numpy as np

from air_mouse.mesin_gestur import HasilEvaluasi, StatusGestur

_NAMA_KELAS_MINI = "AirMouseMiniStatusOverlay"
_LEBAR_KANVAS = 240
_TINGGI_KANVAS = 32
_MARGIN_ATAS = 10
_OPASITAS_AKTIF = 228
_OPASITAS_PUDAR = 76
_DURASI_AKTIF_DEFAULT_MS = 2500
_DURASI_TRANSISI_PUDAR_MS = 500

_WS_POPUP = 0x80000000
_WS_EX_TOPMOST = 0x00000008
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_LAYERED = 0x00080000
_WS_EX_NOACTIVATE = 0x08000000
_SW_HIDE = 0
_SW_SHOWNOACTIVATE = 4
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_SWP_SHOWWINDOW = 0x0040
_ULW_ALPHA = 0x00000002
_PM_REMOVE = 0x0001
_WM_NCHITTEST = 0x0084
_HTTRANSPARENT = -1
_ERROR_CLASS_ALREADY_EXISTS = 1410

_WARNA_TITIK_STATUS: dict[StatusGestur, tuple[int, int, int]] = {
    StatusGestur.TIDAK_ADA_TANGAN: (130, 135, 145),
    StatusGestur.PAUSE: (130, 95, 255),
    StatusGestur.DIAM: (150, 158, 170),
    StatusGestur.GERAK: (90, 220, 110),
    StatusGestur.SIAP_CUBIT: (0, 220, 255),
    StatusGestur.CUBIT_KIRI_TAHAN: (80, 255, 110),
    StatusGestur.DRAG: (65, 145, 255),
    StatusGestur.CUBIT_KANAN: (255, 165, 95),
    StatusGestur.SCROLL: (245, 195, 70),
}
_WARNA_TITIK_DOUBLE_CLICK = (255, 170, 60)
_WARNA_TITIK_UIPI = (0, 220, 255)

_LRESULT = ctypes.c_ssize_t
_WNDPROC = ctypes.WINFUNCTYPE(
    _LRESULT,
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
)


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", _WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HICON),
    ]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_ubyte),
        ("BlendFlags", ctypes.c_ubyte),
        ("SourceConstantAlpha", ctypes.c_ubyte),
        ("AlphaFormat", ctypes.c_ubyte),
    ]


def hitungOpasitasMini(
    waktuMs: int,
    waktuPerubahanMs: int,
    durasiAktifMs: int = _DURASI_AKTIF_DEFAULT_MS,
    durasiTransisiMs: int = _DURASI_TRANSISI_PUDAR_MS,
    paksaTerang: bool = False,
) -> int:
    if paksaTerang:
        return _OPASITAS_AKTIF
    selisih = max(0, int(waktuMs) - int(waktuPerubahanMs))
    if selisih <= durasiAktifMs:
        return _OPASITAS_AKTIF
    if durasiTransisiMs <= 0 or selisih >= (durasiAktifMs + durasiTransisiMs):
        return _OPASITAS_PUDAR
    rasio = (selisih - durasiAktifMs) / float(durasiTransisiMs)
    kurvaHalus = 1.0 - (1.0 - rasio) ** 2
    nilai = _OPASITAS_AKTIF - (_OPASITAS_AKTIF - _OPASITAS_PUDAR) * kurvaHalus
    return max(_OPASITAS_PUDAR, min(_OPASITAS_AKTIF, int(round(nilai))))


def _buatMaskPillBulat(lebar: int, tinggi: int) -> np.ndarray:
    skala = 2
    lebar2x = lebar * skala
    tinggi2x = tinggi * skala
    mask2x = np.zeros((tinggi2x, lebar2x), dtype=np.uint8)
    # buat kapsul dengan dua lingkaran ujung dan persegi panjang penghubung di kanvas 2x agar sudut halus
    margin = 2 * skala
    y0 = margin
    y1 = tinggi2x - margin - 1
    radius = max(1, (y1 - y0) // 2)
    yc = (y0 + y1) // 2
    xKiri = margin + radius
    xKanan = max(xKiri, lebar2x - margin - radius - 1)
    cv2.rectangle(mask2x, (xKiri, y0), (xKanan, y1), 255, -1)
    cv2.circle(mask2x, (xKiri, yc), radius, 255, -1, cv2.LINE_AA)
    cv2.circle(mask2x, (xKanan, yc), radius, 255, -1, cv2.LINE_AA)
    return cv2.resize(mask2x, (lebar, tinggi), interpolation=cv2.INTER_AREA)


def renderKanvasMiniBgra(
    teks: str,
    warnaTitikBgr: tuple[int, int, int],
    progresPause: float = 0.0,
    lebarKanvas: int = _LEBAR_KANVAS,
    tinggiKanvas: int = _TINGGI_KANVAS,
) -> np.ndarray:
    maskAlpha = _buatMaskPillBulat(lebarKanvas, tinggiKanvas)
    bgr = np.zeros((tinggiKanvas, lebarKanvas, 3), dtype=np.uint8)
    bgr[:] = (18, 20, 26)

    # beri garis tepi tipis agar kapsul tetap terbaca di atas latar terang maupun gelap
    radius1x = max(1, (tinggiKanvas - 5) // 2)
    yc = tinggiKanvas // 2
    xKiri = 2 + radius1x
    xKanan = max(xKiri, lebarKanvas - 3 - radius1x)
    yAtas = yc - radius1x
    yBawah = yc + radius1x
    warnaTepi = (66, 72, 86)
    cv2.line(bgr, (xKiri, yAtas), (xKanan, yAtas), warnaTepi, 1, cv2.LINE_AA)
    cv2.line(bgr, (xKiri, yBawah), (xKanan, yBawah), warnaTepi, 1, cv2.LINE_AA)
    cv2.ellipse(bgr, (xKiri, yc), (radius1x, radius1x), 0, 90, 270, warnaTepi, 1, cv2.LINE_AA)
    cv2.ellipse(bgr, (xKanan, yc), (radius1x, radius1x), 0, -90, 90, warnaTepi, 1, cv2.LINE_AA)

    cv2.circle(bgr, (18, yc), 4, warnaTitikBgr, -1, cv2.LINE_AA)

    font = cv2.FONT_HERSHEY_SIMPLEX
    teksTampil = teks.strip() or "AIR MOUSE"
    batasLebarTeks = max(40, lebarKanvas - 44)
    skalaFont = 0.36
    tinggiTeks = 10
    for kandidat in (0.44, 0.40, 0.36):
        (lebarTeks, tinggiTeks), _ = cv2.getTextSize(teksTampil, font, kandidat, 1)
        skalaFont = kandidat
        if lebarTeks <= batasLebarTeks:
            break
    cv2.putText(
        bgr,
        teksTampil,
        (30, yc + (tinggiTeks // 2)),
        font,
        skalaFont,
        (246, 248, 252),
        1,
        cv2.LINE_AA,
    )

    if 0.0 < progresPause <= 1.0:
        lebarMulai = xKiri
        lebarMaks = max(1, xKanan - xKiri)
        lebarBar = max(1, min(lebarMaks, int(round(lebarMaks * progresPause))))
        cv2.rectangle(
            bgr,
            (lebarMulai, max(yAtas + 1, yBawah - 2)),
            (lebarMulai + lebarBar, yBawah - 1),
            warnaTitikBgr,
            -1,
        )

    # UpdateLayeredWindow mewajibkan format premultiplied alpha BGRA
    faktorAlpha = maskAlpha.astype(np.float32) / 255.0
    bgrPremult = np.clip(np.rint(bgr.astype(np.float32) * faktorAlpha[..., None]), 0, 255).astype(np.uint8)
    kanvas = np.empty((tinggiKanvas, lebarKanvas, 4), dtype=np.uint8)
    kanvas[:, :, :3] = bgrPremult
    kanvas[:, :, 3] = maskAlpha
    return np.ascontiguousarray(kanvas)


class _BackendLayeredWin32:
    # backend native Win32 tanpa fokus dan tembus klik untuk mini status overlay
    def __init__(
        self,
        *,
        user32: Any | None = None,
        gdi32: Any | None = None,
        kernel32: Any | None = None,
    ) -> None:
        pakaiDllAsli = user32 is None and gdi32 is None and kernel32 is None
        self._user32 = user32 if user32 is not None else ctypes.WinDLL("user32", use_last_error=True)
        self._gdi32 = gdi32 if gdi32 is not None else ctypes.WinDLL("gdi32", use_last_error=True)
        self._kernel32 = kernel32 if kernel32 is not None else ctypes.WinDLL("kernel32", use_last_error=True)
        if pakaiDllAsli:
            self._konfigurasiFungsiWin32()
        self._hwnd: int | None = None
        self._hInstance = self._kernel32.GetModuleHandleW(None)
        self._wndProcRef = _WNDPROC(self._wndProc)
        self._kelasTerdaftar = False
        self._hdcMem: Any = None
        self._hBitmap: Any = None
        self._hBitmapLama: Any = None
        self._ptrBits: int = 0
        self._ukuranBitmap: tuple[int, int] | None = None
        self._jendelaTerlihat = False
        self._posisiTerakhir: tuple[int, int] | None = None
        self._pesanMsg = wintypes.MSG()
        self._ptrPesanMsg = ctypes.pointer(self._pesanMsg)

    def _konfigurasiFungsiWin32(self) -> None:
        u = self._user32
        g = self._gdi32
        k = self._kernel32

        k.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        k.GetModuleHandleW.restype = wintypes.HMODULE

        u.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.DefWindowProcW.restype = _LRESULT
        u.RegisterClassExW.argtypes = [ctypes.POINTER(_WNDCLASSEXW)]
        u.RegisterClassExW.restype = wintypes.ATOM
        u.CreateWindowExW.argtypes = [
            wintypes.DWORD,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.HWND,
            wintypes.HMENU,
            wintypes.HINSTANCE,
            wintypes.LPVOID,
        ]
        u.CreateWindowExW.restype = wintypes.HWND
        u.DestroyWindow.argtypes = [wintypes.HWND]
        u.DestroyWindow.restype = wintypes.BOOL
        u.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u.ShowWindow.restype = wintypes.BOOL
        u.SetWindowPos.argtypes = [
            wintypes.HWND,
            wintypes.HWND,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        u.SetWindowPos.restype = wintypes.BOOL
        u.UpdateLayeredWindow.argtypes = [
            wintypes.HWND,
            wintypes.HDC,
            ctypes.POINTER(wintypes.POINT),
            ctypes.POINTER(wintypes.SIZE),
            wintypes.HDC,
            ctypes.POINTER(wintypes.POINT),
            wintypes.COLORREF,
            ctypes.POINTER(_BLENDFUNCTION),
            wintypes.DWORD,
        ]
        u.UpdateLayeredWindow.restype = wintypes.BOOL
        u.GetDC.argtypes = [wintypes.HWND]
        u.GetDC.restype = wintypes.HDC
        u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        u.ReleaseDC.restype = ctypes.c_int
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        u.GetSystemMetrics.restype = ctypes.c_int
        u.PeekMessageW.argtypes = [
            ctypes.POINTER(wintypes.MSG),
            wintypes.HWND,
            wintypes.UINT,
            wintypes.UINT,
            wintypes.UINT,
        ]
        u.PeekMessageW.restype = wintypes.BOOL
        u.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
        u.TranslateMessage.restype = wintypes.BOOL
        u.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
        u.DispatchMessageW.restype = _LRESULT

        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.DeleteDC.argtypes = [wintypes.HDC]
        g.DeleteDC.restype = wintypes.BOOL
        g.CreateDIBSection.argtypes = [
            wintypes.HDC,
            ctypes.POINTER(_BITMAPINFOHEADER),
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p),
            wintypes.HANDLE,
            wintypes.DWORD,
        ]
        g.CreateDIBSection.restype = wintypes.HBITMAP
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        g.DeleteObject.restype = wintypes.BOOL

    def _wndProc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == _WM_NCHITTEST:
            return _HTTRANSPARENT
        return int(self._user32.DefWindowProcW(hwnd, msg, wparam, lparam))

    def _pastikanJendela(self, posX: int, posY: int, lebar: int, tinggi: int) -> int | None:
        if self._hwnd is not None:
            return self._hwnd
        if not self._kelasTerdaftar:
            wc = _WNDCLASSEXW()
            wc.cbSize = ctypes.sizeof(_WNDCLASSEXW)
            wc.style = 0
            wc.lpfnWndProc = self._wndProcRef
            wc.cbClsExtra = 0
            wc.cbWndExtra = 0
            wc.hInstance = self._hInstance
            wc.hIcon = None
            wc.hCursor = None
            wc.hbrBackground = None
            wc.lpszMenuName = None
            wc.lpszClassName = _NAMA_KELAS_MINI
            wc.hIconSm = None
            ctypes.set_last_error(0)
            atom = self._user32.RegisterClassExW(ctypes.byref(wc))
            if not atom and ctypes.get_last_error() != _ERROR_CLASS_ALREADY_EXISTS:
                return None
            self._kelasTerdaftar = True

        gayaEx = (
            _WS_EX_LAYERED
            | _WS_EX_TRANSPARENT
            | _WS_EX_TOPMOST
            | _WS_EX_TOOLWINDOW
            | _WS_EX_NOACTIVATE
        )
        hwnd = self._user32.CreateWindowExW(
            gayaEx,
            _NAMA_KELAS_MINI,
            "Air Mouse Status",
            _WS_POPUP,
            posX,
            posY,
            lebar,
            tinggi,
            None,
            None,
            self._hInstance,
            None,
        )
        if not hwnd:
            return None
        self._hwnd = int(hwnd)
        return self._hwnd

    def lebarMonitorUtama(self) -> int | None:
        try:
            lebar = int(self._user32.GetSystemMetrics(0))
            return lebar if lebar > 0 else None
        except Exception:
            return None

    def _lepasPermukaanGdi(self) -> None:
        if self._hdcMem and self._hBitmapLama:
            self._gdi32.SelectObject(self._hdcMem, self._hBitmapLama)
        if self._hBitmap:
            self._gdi32.DeleteObject(self._hBitmap)
        if self._hdcMem:
            self._gdi32.DeleteDC(self._hdcMem)
        self._hdcMem = None
        self._hBitmap = None
        self._hBitmapLama = None
        self._ptrBits = 0
        self._ukuranBitmap = None

    def _pastikanPermukaanGdi(self, hdcLayar: Any, lebar: int, tinggi: int) -> bool:
        if self._hdcMem and self._hBitmap and self._ptrBits and self._ukuranBitmap == (lebar, tinggi):
            return True

        self._lepasPermukaanGdi()
        hdcMem = self._gdi32.CreateCompatibleDC(hdcLayar)
        if not hdcMem:
            return False

        bmi = _BITMAPINFOHEADER()
        bmi.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.biWidth = lebar
        bmi.biHeight = -tinggi
        bmi.biPlanes = 1
        bmi.biBitCount = 32
        bmi.biCompression = 0

        ptrBits = ctypes.c_void_p()
        hBitmap = self._gdi32.CreateDIBSection(
            hdcMem,
            ctypes.byref(bmi),
            0,
            ctypes.byref(ptrBits),
            None,
            0,
        )
        if not hBitmap or not ptrBits.value:
            if hBitmap:
                self._gdi32.DeleteObject(hBitmap)
            self._gdi32.DeleteDC(hdcMem)
            return False

        hBitmapLama = self._gdi32.SelectObject(hdcMem, hBitmap)
        self._hdcMem = hdcMem
        self._hBitmap = hBitmap
        self._hBitmapLama = hBitmapLama
        self._ptrBits = int(ptrBits.value)
        self._ukuranBitmap = (lebar, tinggi)
        return True

    def tampilkanFrame(
        self,
        kanvasBgra: np.ndarray,
        posX: int,
        posY: int,
        opasitas: int,
    ) -> None:
        tinggi, lebar = int(kanvasBgra.shape[0]), int(kanvasBgra.shape[1])
        hwnd = self._pastikanJendela(posX, posY, lebar, tinggi)
        if hwnd is None:
            return

        hdcLayar = self._user32.GetDC(None)
        try:
            if not self._pastikanPermukaanGdi(hdcLayar, lebar, tinggi):
                return

            kanvasKontigu = np.ascontiguousarray(kanvasBgra)
            ctypes.memmove(self._ptrBits, kanvasKontigu.ctypes.data, kanvasKontigu.nbytes)

            ptDst = wintypes.POINT(posX, posY)
            ukuran = wintypes.SIZE(lebar, tinggi)
            ptSrc = wintypes.POINT(0, 0)
            blend = _BLENDFUNCTION(0, 0, max(0, min(255, int(opasitas))), 1)

            self._user32.UpdateLayeredWindow(
                hwnd,
                hdcLayar,
                ctypes.byref(ptDst),
                ctypes.byref(ukuran),
                self._hdcMem,
                ctypes.byref(ptSrc),
                0,
                ctypes.byref(blend),
                _ULW_ALPHA,
            )
            if (not self._jendelaTerlihat) or (self._posisiTerakhir != (posX, posY)):
                self._user32.SetWindowPos(
                    hwnd,
                    wintypes.HWND(-1),
                    posX,
                    posY,
                    lebar,
                    tinggi,
                    _SWP_NOACTIVATE | _SWP_SHOWWINDOW | _SWP_NOSIZE | _SWP_NOMOVE,
                )
                self._user32.ShowWindow(hwnd, _SW_SHOWNOACTIVATE)
                self._jendelaTerlihat = True
                self._posisiTerakhir = (posX, posY)
        finally:
            if hdcLayar:
                self._user32.ReleaseDC(None, hdcLayar)

    def pompaPesan(self) -> None:
        if self._hwnd is None:
            return
        for _ in range(16):
            if not self._user32.PeekMessageW(self._ptrPesanMsg, self._hwnd, 0, 0, _PM_REMOVE):
                break
            self._user32.TranslateMessage(self._ptrPesanMsg)
            self._user32.DispatchMessageW(self._ptrPesanMsg)

    def sembunyikan(self) -> None:
        if self._hwnd is not None:
            self._user32.ShowWindow(self._hwnd, _SW_HIDE)
        self._jendelaTerlihat = False

    def tutup(self) -> None:
        self._lepasPermukaanGdi()
        if self._hwnd is not None:
            self._user32.DestroyWindow(self._hwnd)
            self._hwnd = None
        self._jendelaTerlihat = False
        self._posisiTerakhir = None


class OverlayStatusMini:
    # indikator mini status di atas-tengah layar saat jendela preview disembunyikan
    def __init__(
        self,
        lebarLayar: int,
        tinggiLayar: int,
        durasiAktifMs: int = _DURASI_AKTIF_DEFAULT_MS,
        backend: Any | None = None,
    ) -> None:
        self._lebarLayar = lebarLayar
        self._tinggiLayar = tinggiLayar
        self._durasiAktifMs = max(0, int(durasiAktifMs))
        self._backend = backend if backend is not None else _BackendLayeredWin32()
        self._sedangTampil = False
        self._kunciStatusTerakhir: tuple[str, tuple[int, int, int]] | None = None
        self._kunciVisualTerakhir: tuple[str, tuple[int, int, int], int] | None = None
        self._kanvasCache: np.ndarray | None = None
        self._waktuPerubahanMs = 0
        self._opasitasTerakhir: int | None = None
        self._teksTerakhir = ""

    @property
    def sedangTampil(self) -> bool:
        return self._sedangTampil

    @property
    def opasitasTerakhir(self) -> int | None:
        return self._opasitasTerakhir

    @property
    def teksTerakhir(self) -> str:
        return self._teksTerakhir

    def _posisiOverlay(self) -> tuple[int, int]:
        lebarMonitor = None
        if hasattr(self._backend, "lebarMonitorUtama"):
            lebarMonitor = self._backend.lebarMonitorUtama()
        lebarAcuan = lebarMonitor if isinstance(lebarMonitor, int) and lebarMonitor > 0 else self._lebarLayar
        posX = max(0, (lebarAcuan - _LEBAR_KANVAS) // 2)
        return (posX, _MARGIN_ATAS)

    def perbarui(
        self,
        hasil: HasilEvaluasi,
        *,
        inputTerblokir: bool = False,
        waktuMs: int | None = None,
    ) -> None:
        waktuAktifMs = (time.monotonic_ns() // 1_000_000) if waktuMs is None else int(waktuMs)

        if inputTerblokir:
            teks = "ADMIN / UIPI"
            warnaTitik = _WARNA_TITIK_UIPI
        else:
            teks = hasil.labelHud
            warnaTitik = (
                _WARNA_TITIK_DOUBLE_CLICK
                if teks == "DBL-CLICK"
                else _WARNA_TITIK_STATUS.get(hasil.status, (180, 185, 195))
            )

        kunciStatus = (teks, warnaTitik)
        progres = max(0.0, min(1.0, float(hasil.progresPause)))
        paksaTerang = bool(inputTerblokir or progres > 0.0)

        if (not self._sedangTampil) or (kunciStatus != self._kunciStatusTerakhir) or paksaTerang:
            self._waktuPerubahanMs = waktuAktifMs
        self._kunciStatusTerakhir = kunciStatus
        self._teksTerakhir = teks

        opasitasBaru = hitungOpasitasMini(
            waktuAktifMs,
            self._waktuPerubahanMs,
            durasiAktifMs=self._durasiAktifMs,
            durasiTransisiMs=_DURASI_TRANSISI_PUDAR_MS,
            paksaTerang=paksaTerang,
        )

        bucketProgres = int(round(progres * 40)) if progres > 0.0 else 0
        kunciVisual = (teks, warnaTitik, bucketProgres)
        visualBerubah = (kunciVisual != self._kunciVisualTerakhir) or (self._kanvasCache is None)
        if visualBerubah:
            self._kanvasCache = renderKanvasMiniBgra(
                teks=teks,
                warnaTitikBgr=warnaTitik,
                progresPause=progres,
            )
            self._kunciVisualTerakhir = kunciVisual

        perluKirimFrame = (
            (not self._sedangTampil)
            or visualBerubah
            or (opasitasBaru != self._opasitasTerakhir)
        )
        if perluKirimFrame:
            assert self._kanvasCache is not None
            posX, posY = self._posisiOverlay()
            self._backend.tampilkanFrame(self._kanvasCache, posX, posY, opasitasBaru)
            self._sedangTampil = True
            self._opasitasTerakhir = opasitasBaru

        self._backend.pompaPesan()

    def sembunyikan(self) -> None:
        if not self._sedangTampil:
            return
        self._backend.sembunyikan()
        self._sedangTampil = False
        self._opasitasTerakhir = None

    def tutup(self) -> None:
        self._backend.tutup()
        self._sedangTampil = False
        self._kunciStatusTerakhir = None
        self._kunciVisualTerakhir = None
        self._kanvasCache = None
        self._opasitasTerakhir = None
        self._teksTerakhir = ""
