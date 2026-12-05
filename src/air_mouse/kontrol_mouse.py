import ctypes
from ctypes import wintypes
from typing import Any, Callable

from air_mouse.mesin_gestur import (
    KlikKanan,
    KlikKiri,
    LepasDrag,
    MulaiDrag,
    PerintahAksi,
    PindahKursor,
    ScrollVertikal,
)

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

_SM_CXSCREEN = 0
_SM_CYSCREEN = 1
_SM_CXVIRTUALSCREEN = 78
_SM_CYVIRTUALSCREEN = 79
_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    # union 64-bit penuh agar sizeof(INPUT) == 40 dan SendInput valid di Windows 64-bit
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


def _konversiSatuSumbu(nilai: int, ukuranLayar: int) -> int:
    if ukuranLayar <= 1:
        return 0
    nilaiTerkunci = max(0, min(ukuranLayar - 1, nilai))
    hasil = round(nilaiTerkunci * 65535 / (ukuranLayar - 1))
    return max(0, min(65535, hasil))


def konversiKoordinatAbsolut(
    x: int,
    y: int,
    lebarLayar: int,
    tinggiLayar: int,
) -> tuple[int, int]:
    if (
        isinstance(lebarLayar, bool)
        or isinstance(tinggiLayar, bool)
        or not isinstance(lebarLayar, int)
        or not isinstance(tinggiLayar, int)
        or lebarLayar <= 0
        or tinggiLayar <= 0
    ):
        raise ValueError("lebarLayar dan tinggiLayar harus bilangan bulat positif")
    return (
        _konversiSatuSumbu(x, lebarLayar),
        _konversiSatuSumbu(y, tinggiLayar),
    )


def _konfigurasiUser32() -> Any:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.SendInput.argtypes = [
        wintypes.UINT,
        ctypes.POINTER(INPUT),
        ctypes.c_int,
    ]
    user32.SendInput.restype = wintypes.UINT
    return user32


def _aktifkanDpiAwareness(user32: Any) -> None:
    # aktifkan DPI awareness agar koordinat layar dan SendInput akurat pada scaling tinggi
    try:
        setContext = user32.SetProcessDpiAwarenessContext
        setContext.argtypes = [ctypes.c_void_p]
        setContext.restype = wintypes.BOOL
        if setContext(_DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2):
            return
    except AttributeError:
        pass

    try:
        setDpiAware = user32.SetProcessDPIAware
        setDpiAware.argtypes = []
        setDpiAware.restype = wintypes.BOOL
        setDpiAware()
    except AttributeError:
        pass


class KontrolMouseWin32:
    # ini eksekutor input mouse native Win32 berbasis ctypes SendInput
    def __init__(
        self,
        kirimEventFn: Callable[[int, int, int, int], None] | None = None,
        ambilUkuranLayarFn: Callable[[], tuple[int, int]] | None = None,
        pakaiSemuaMonitor: bool = False,
    ) -> None:
        self._user32: Any = None
        self._pakaiSemuaMonitor = bool(pakaiSemuaMonitor)
        self._inputTerblokir = False
        if kirimEventFn is None:
            self._user32 = _konfigurasiUser32()
            _aktifkanDpiAwareness(self._user32)
            self._kirimEventFn: Callable[[int, int, int, int], None] = self._kirimEventWin32
        else:
            self._kirimEventFn = kirimEventFn

        if ambilUkuranLayarFn is not None:
            lebar, tinggi = ambilUkuranLayarFn()
        else:
            if self._user32 is None:
                self._user32 = _konfigurasiUser32()
            if self._pakaiSemuaMonitor:
                lebar = int(self._user32.GetSystemMetrics(_SM_CXVIRTUALSCREEN))
                tinggi = int(self._user32.GetSystemMetrics(_SM_CYVIRTUALSCREEN))
                if lebar <= 0 or tinggi <= 0:
                    lebar = int(self._user32.GetSystemMetrics(_SM_CXSCREEN))
                    tinggi = int(self._user32.GetSystemMetrics(_SM_CYSCREEN))
            else:
                lebar = int(self._user32.GetSystemMetrics(_SM_CXSCREEN))
                tinggi = int(self._user32.GetSystemMetrics(_SM_CYSCREEN))

        if (
            isinstance(lebar, bool)
            or isinstance(tinggi, bool)
            or not isinstance(lebar, int)
            or not isinstance(tinggi, int)
            or lebar <= 0
            or tinggi <= 0
        ):
            raise ValueError("Ukuran layar harus bilangan bulat positif")

        self._lebarLayar = lebar
        self._tinggiLayar = tinggi
        self._sedangDrag = False
        self._eventInput = INPUT(type=INPUT_MOUSE)
        self._ptrEventInput = ctypes.pointer(self._eventInput)
        self._ukuranEventInput = ctypes.sizeof(INPUT)
        self._koordinatAbsTerakhir: tuple[int, int] | None = None

    @property
    def lebarLayar(self) -> int:
        return self._lebarLayar

    @property
    def tinggiLayar(self) -> int:
        return self._tinggiLayar

    @property
    def sedangDrag(self) -> bool:
        return self._sedangDrag

    @property
    def inputTerblokir(self) -> bool:
        return self._inputTerblokir

    def _kirimEventWin32(self, flags: int, dx: int, dy: int, mouseData: int) -> None:
        assert self._user32 is not None
        mi = self._eventInput.mi
        mi.dx = dx
        mi.dy = dy
        mi.mouseData = mouseData & 0xFFFFFFFF
        mi.dwFlags = flags
        mi.time = 0
        mi.dwExtraInfo = 0
        terkirim = int(
            self._user32.SendInput(1, self._ptrEventInput, self._ukuranEventInput)
        )
        self._inputTerblokir = terkirim == 0

    def eksekusiPerintah(self, daftarPerintah: list[PerintahAksi]) -> None:
        for perintah in daftarPerintah:
            if isinstance(perintah, PindahKursor):
                absX, absY = konversiKoordinatAbsolut(
                    perintah.x,
                    perintah.y,
                    self._lebarLayar,
                    self._tinggiLayar,
                )
                koordinatBaru = (absX, absY)
                if koordinatBaru == self._koordinatAbsTerakhir and not self._inputTerblokir:
                    continue
                flagPindah = MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE
                if self._pakaiSemuaMonitor:
                    flagPindah |= MOUSEEVENTF_VIRTUALDESK
                self._kirimEventFn(
                    flagPindah,
                    absX,
                    absY,
                    0,
                )
                self._koordinatAbsTerakhir = None if self._inputTerblokir else koordinatBaru
            elif isinstance(perintah, KlikKiri):
                self._kirimEventFn(MOUSEEVENTF_LEFTDOWN, 0, 0, 0)
                try:
                    self._kirimEventFn(MOUSEEVENTF_LEFTUP, 0, 0, 0)
                finally:
                    self._sedangDrag = False
            elif isinstance(perintah, MulaiDrag):
                if not self._sedangDrag:
                    self._kirimEventFn(MOUSEEVENTF_LEFTDOWN, 0, 0, 0)
                    self._sedangDrag = True
            elif isinstance(perintah, LepasDrag):
                self.lepasSemuaTombol()
            elif isinstance(perintah, KlikKanan):
                self._kirimEventFn(MOUSEEVENTF_RIGHTDOWN, 0, 0, 0)
                self._kirimEventFn(MOUSEEVENTF_RIGHTUP, 0, 0, 0)
            elif isinstance(perintah, ScrollVertikal):
                # konversi signed int32 ke unsigned 32-bit DWORD untuk arah scroll negatif
                self._kirimEventFn(
                    MOUSEEVENTF_WHEEL,
                    0,
                    0,
                    perintah.deltaTick & 0xFFFFFFFF,
                )
            else:
                raise TypeError(f"Perintah aksi tidak dikenal: {type(perintah).__name__}")

    def lepasSemuaTombol(self) -> None:
        self._koordinatAbsTerakhir = None
        if self._sedangDrag:
            try:
                self._kirimEventFn(MOUSEEVENTF_LEFTUP, 0, 0, 0)
            finally:
                self._sedangDrag = False
