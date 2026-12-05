import ctypes
from ctypes import wintypes
from typing import Any, Callable

NAMA_MUTEX_APLIKASI = "Local\\AirMouseAplikasiAktif"
NAMA_EVENT_BERHENTI = "Local\\AirMouseSinyalBerhenti"

_ERROR_ALREADY_EXISTS = 183
_WAIT_OBJECT_0 = 0x00000000
_WAIT_ABANDONED = 0x00000080


def _konfigurasiKernel32Instance() -> Any:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel32.ReleaseMutex.restype = wintypes.BOOL
    kernel32.CreateEventW.argtypes = [
        wintypes.LPVOID,
        wintypes.BOOL,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    kernel32.CreateEventW.restype = wintypes.HANDLE
    kernel32.SetEvent.argtypes = [wintypes.HANDLE]
    kernel32.SetEvent.restype = wintypes.BOOL
    kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
    kernel32.ResetEvent.restype = wintypes.BOOL
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    return kernel32


class PengendaliInstance:
    # penjaga single-instance dan sinyal toggle mati lewat named Mutex + Event Win32
    def __init__(
        self,
        namaMutex: str = NAMA_MUTEX_APLIKASI,
        namaEvent: str = NAMA_EVENT_BERHENTI,
        kernel32: Any | None = None,
        getLastErrorFn: Callable[[], int] | None = None,
        setLastErrorFn: Callable[[int], None] | None = None,
    ) -> None:
        self._namaMutex = namaMutex
        self._namaEvent = namaEvent
        self._kernel32 = kernel32 if kernel32 is not None else _konfigurasiKernel32Instance()
        self._getLastErrorFn = getLastErrorFn if getLastErrorFn is not None else ctypes.get_last_error
        self._setLastErrorFn = setLastErrorFn if setLastErrorFn is not None else ctypes.set_last_error
        self._hMutex: Any = None
        self._hEvent: Any = None

    def cobaKunci(self) -> bool:
        if self._hMutex is not None:
            return True

        self._setLastErrorFn(0)
        hMutex = self._kernel32.CreateMutexW(None, True, self._namaMutex)
        if not hMutex:
            return False

        if int(self._getLastErrorFn()) == _ERROR_ALREADY_EXISTS:
            self._kernel32.CloseHandle(hMutex)
            return False

        hEvent = self._kernel32.CreateEventW(None, True, False, self._namaEvent)
        if hEvent:
            # bersihkan sinyal berhenti sisa dari toggle sebelumnya
            self._kernel32.ResetEvent(hEvent)

        self._hMutex = hMutex
        self._hEvent = hEvent
        return True

    def kirimSinyalBerhenti(self, tungguBerhentiMs: int = 3000) -> bool:
        hEvent = self._kernel32.CreateEventW(None, True, False, self._namaEvent)
        if not hEvent:
            return False
        self._kernel32.SetEvent(hEvent)
        self._kernel32.CloseHandle(hEvent)

        if tungguBerhentiMs > 0:
            self._setLastErrorFn(0)
            hMutexTunggu = self._kernel32.CreateMutexW(None, False, self._namaMutex)
            if hMutexTunggu:
                if int(self._getLastErrorFn()) == _ERROR_ALREADY_EXISTS:
                    hasilTunggu = int(
                        self._kernel32.WaitForSingleObject(hMutexTunggu, tungguBerhentiMs)
                    )
                    if hasilTunggu in (_WAIT_OBJECT_0, _WAIT_ABANDONED):
                        self._kernel32.ReleaseMutex(hMutexTunggu)
                self._kernel32.CloseHandle(hMutexTunggu)
        return True

    def dimintaBerhenti(self) -> bool:
        if self._hEvent is None:
            return False
        return int(self._kernel32.WaitForSingleObject(self._hEvent, 0)) == _WAIT_OBJECT_0

    def lepaskan(self) -> None:
        if self._hMutex is not None:
            try:
                self._kernel32.ReleaseMutex(self._hMutex)
            finally:
                self._kernel32.CloseHandle(self._hMutex)
                self._hMutex = None
        if self._hEvent is not None:
            self._kernel32.CloseHandle(self._hEvent)
            self._hEvent = None
