import ctypes
from ctypes import wintypes
from typing import Any

_PROCESS_POWER_THROTTLING = 4
_PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
_PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
_PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION = 0x4
_ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
_TIMERR_NOERROR = 0


class PROCESS_POWER_THROTTLING_STATE(ctypes.Structure):
    # struktur Win32 untuk menonaktifkan EcoQoS agar proses background tidak di-throttle
    _fields_ = [
        ("Version", wintypes.ULONG),
        ("ControlMask", wintypes.ULONG),
        ("StateMask", wintypes.ULONG),
    ]


def _konfigurasiKernel32() -> Any:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.argtypes = []
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetProcessInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel32.SetProcessInformation.restype = wintypes.BOOL
    kernel32.GetPriorityClass.argtypes = [wintypes.HANDLE]
    kernel32.GetPriorityClass.restype = wintypes.DWORD
    kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.SetPriorityClass.restype = wintypes.BOOL
    return kernel32


def _konfigurasiWinmm() -> Any:
    winmm = ctypes.WinDLL("winmm", use_last_error=True)
    winmm.timeBeginPeriod.argtypes = [wintypes.UINT]
    winmm.timeBeginPeriod.restype = wintypes.UINT
    winmm.timeEndPeriod.argtypes = [wintypes.UINT]
    winmm.timeEndPeriod.restype = wintypes.UINT
    return winmm


class PengaturKinerjaWin32:
    # penjaga prioritas proses dan resolusi timer 1 ms saat jendela preview disembunyikan
    def __init__(
        self,
        kernel32: Any | None = None,
        winmm: Any | None = None,
    ) -> None:
        self._kernel32 = kernel32
        self._winmm = winmm
        self._sudahMuatKernel32 = kernel32 is not None
        self._sudahMuatWinmm = winmm is not None
        self._aktif = False
        self._timerAktif = False
        self._prioritasSebelumnya: int | None = None
        self._powerThrottlingDiubah = False

    def _ambilKernel32(self) -> Any | None:
        if not self._sudahMuatKernel32:
            self._sudahMuatKernel32 = True
            try:
                self._kernel32 = _konfigurasiKernel32()
            except Exception:
                self._kernel32 = None
        return self._kernel32

    def _ambilWinmm(self) -> Any | None:
        if not self._sudahMuatWinmm:
            self._sudahMuatWinmm = True
            try:
                self._winmm = _konfigurasiWinmm()
            except Exception:
                self._winmm = None
        return self._winmm

    def _aturPowerThrottling(self, kernel32: Any, hProses: Any, controlMask: int) -> bool:
        state = PROCESS_POWER_THROTTLING_STATE(
            Version=_PROCESS_POWER_THROTTLING_CURRENT_VERSION,
            ControlMask=controlMask,
            StateMask=0,
        )
        return bool(
            kernel32.SetProcessInformation(
                hProses,
                _PROCESS_POWER_THROTTLING,
                ctypes.byref(state),
                ctypes.sizeof(state),
            )
        )

    def aktifkan(self) -> None:
        if self._aktif:
            return

        winmm = self._ambilWinmm()
        if winmm is not None:
            try:
                if int(winmm.timeBeginPeriod(1)) == _TIMERR_NOERROR:
                    self._timerAktif = True
            except Exception:
                pass

        kernel32 = self._ambilKernel32()
        if kernel32 is not None:
            try:
                hProses = kernel32.GetCurrentProcess()
                # matikan EcoQoS dan pembatasan timer background Windows 11, lalu fallback ke mask Win10
                berhasilThrottle = self._aturPowerThrottling(
                    kernel32,
                    hProses,
                    _PROCESS_POWER_THROTTLING_EXECUTION_SPEED
                    | _PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION,
                )
                if not berhasilThrottle:
                    berhasilThrottle = self._aturPowerThrottling(
                        kernel32,
                        hProses,
                        _PROCESS_POWER_THROTTLING_EXECUTION_SPEED,
                    )
                if berhasilThrottle:
                    self._powerThrottlingDiubah = True

                prioritasLama = int(kernel32.GetPriorityClass(hProses))
                if prioritasLama != 0:
                    self._prioritasSebelumnya = prioritasLama
                kernel32.SetPriorityClass(hProses, _ABOVE_NORMAL_PRIORITY_CLASS)
            except Exception:
                pass

        self._aktif = True

    def pulihkan(self) -> None:
        if (
            not self._aktif
            and not self._timerAktif
            and not self._powerThrottlingDiubah
            and self._prioritasSebelumnya is None
        ):
            return

        kernel32 = self._ambilKernel32()
        if kernel32 is not None:
            try:
                hProses = kernel32.GetCurrentProcess()
                if self._powerThrottlingDiubah:
                    self._aturPowerThrottling(kernel32, hProses, 0)
                if self._prioritasSebelumnya is not None:
                    kernel32.SetPriorityClass(hProses, self._prioritasSebelumnya)
            except Exception:
                pass

        winmm = self._ambilWinmm()
        if winmm is not None and self._timerAktif:
            try:
                winmm.timeEndPeriod(1)
            except Exception:
                pass

        self._powerThrottlingDiubah = False
        self._prioritasSebelumnya = None
        self._timerAktif = False
        self._aktif = False
