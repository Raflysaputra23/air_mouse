from collections import deque
import ctypes
from ctypes import wintypes
from enum import Enum
import threading
from typing import Any, Callable

VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79
WM_HOTKEY = 0x0312
PM_REMOVE = 0x0001
MOD_NOREPEAT = 0x4000

_INTERVAL_POLLING_DETIK = 0.02


class AksiHotkey(Enum):
    TOGGLE_PAUSE = "TOGGLE_PAUSE"
    TOGGLE_HUD = "TOGGLE_HUD"
    KELUAR = "KELUAR"


_DAFTAR_HOTKEY: tuple[tuple[int, int, AksiHotkey], ...] = (
    (1, VK_F8, AksiHotkey.TOGGLE_PAUSE),
    (2, VK_F9, AksiHotkey.TOGGLE_HUD),
    (3, VK_F10, AksiHotkey.KELUAR),
)


def _konfigurasiUser32Hotkey() -> Any:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.RegisterHotKey.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.UnregisterHotKey.restype = wintypes.BOOL
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = wintypes.SHORT
    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.PeekMessageW.restype = wintypes.BOOL
    return user32


class ListenerHotkeyGlobal:
    # ini listener hotkey global F8/F9/F10 via RegisterHotKey dengan fallback polling GetAsyncKeyState
    def __init__(
        self,
        registerFn: Callable[[Any, int, int, int], int] | None = None,
        unregisterFn: Callable[[Any, int], int] | None = None,
        getAsyncKeyStateFn: Callable[[int], int] | None = None,
        peekMessageFn: Callable[[Any, Any, int, int, int], int] | None = None,
    ) -> None:
        user32 = None
        if any(
            fn is None
            for fn in (registerFn, unregisterFn, getAsyncKeyStateFn, peekMessageFn)
        ):
            user32 = _konfigurasiUser32Hotkey()

        self._registerFn = registerFn if registerFn is not None else user32.RegisterHotKey
        self._unregisterFn = (
            unregisterFn if unregisterFn is not None else user32.UnregisterHotKey
        )
        self._getAsyncKeyStateFn = (
            getAsyncKeyStateFn
            if getAsyncKeyStateFn is not None
            else user32.GetAsyncKeyState
        )
        self._peekMessageFn = (
            peekMessageFn if peekMessageFn is not None else user32.PeekMessageW
        )

        self._antreanEvent: deque[AksiHotkey] = deque()
        self._kunciEvent = threading.Lock()
        self._kunciLifecycle = threading.Lock()
        self._stopEvent = threading.Event()
        self._siapEvent = threading.Event()
        self._thread: threading.Thread | None = None

    def _tambahEvent(self, aksi: AksiHotkey) -> None:
        with self._kunciEvent:
            self._antreanEvent.append(aksi)

    def _daftarkanHotkey(
        self,
    ) -> tuple[dict[int, AksiHotkey], list[tuple[int, AksiHotkey]]]:
        idKeAksi: dict[int, AksiHotkey] = {}
        daftarFallback: list[tuple[int, AksiHotkey]] = []
        for idHotkey, vk, aksi in _DAFTAR_HOTKEY:
            # RegisterHotKey wajib dipanggil di thread yang sama dengan PeekMessageW
            if self._registerFn(None, idHotkey, MOD_NOREPEAT, vk):
                idKeAksi[idHotkey] = aksi
            else:
                daftarFallback.append((vk, aksi))
        return idKeAksi, daftarFallback

    def _prosesPesanWin32(self, idKeAksi: dict[int, AksiHotkey]) -> None:
        if not idKeAksi:
            return
        pesan = wintypes.MSG()
        ptrPesan = ctypes.pointer(pesan)
        batasPesan = 0
        while not self._stopEvent.is_set() and batasPesan < 64:
            if not self._peekMessageFn(ptrPesan, None, 0, 0, PM_REMOVE):
                break
            batasPesan += 1
            if pesan.message == WM_HOTKEY:
                aksi = idKeAksi.get(int(pesan.wParam))
                if aksi is not None:
                    self._tambahEvent(aksi)

    def _pollingFallback(
        self,
        daftarFallback: list[tuple[int, AksiHotkey]],
        statusSebelumnya: dict[int, bool],
    ) -> None:
        for vk, aksi in daftarFallback:
            sedangDitekan = (int(self._getAsyncKeyStateFn(vk)) & 0x8000) != 0
            # edge-triggered agar tombol ditahan tidak memicu event berulang
            if sedangDitekan and not statusSebelumnya.get(vk, False):
                self._tambahEvent(aksi)
            statusSebelumnya[vk] = sedangDitekan

    def _lepasHotkey(self, idKeAksi: dict[int, AksiHotkey]) -> None:
        for idHotkey in idKeAksi:
            self._unregisterFn(None, idHotkey)

    def _jalankanLoop(self) -> None:
        idKeAksi: dict[int, AksiHotkey] = {}
        daftarFallback: list[tuple[int, AksiHotkey]] = []
        try:
            idKeAksi, daftarFallback = self._daftarkanHotkey()
        finally:
            self._siapEvent.set()

        statusSebelumnya = {vk: False for vk, _ in daftarFallback}
        try:
            while not self._stopEvent.is_set():
                self._prosesPesanWin32(idKeAksi)
                self._pollingFallback(daftarFallback, statusSebelumnya)
                self._stopEvent.wait(_INTERVAL_POLLING_DETIK)
        finally:
            # UnregisterHotKey harus dipanggil dari thread yang sama sebelum keluar
            self._lepasHotkey(idKeAksi)

    def mulai(self) -> None:
        with self._kunciLifecycle:
            if self._thread is not None and self._thread.is_alive():
                return
            with self._kunciEvent:
                self._antreanEvent.clear()
            self._stopEvent.clear()
            self._siapEvent.clear()
            threadBaru = threading.Thread(
                target=self._jalankanLoop,
                name="air-mouse-hotkey",
                daemon=True,
            )
            self._thread = threadBaru
            threadBaru.start()
        self._siapEvent.wait(timeout=2.0)

    def ambilSemuaEvent(self) -> list[AksiHotkey]:
        with self._kunciEvent:
            hasil = list(self._antreanEvent)
            self._antreanEvent.clear()
            return hasil

    def berhenti(self) -> None:
        with self._kunciLifecycle:
            threadAktif = self._thread
            if threadAktif is None:
                return
            self._stopEvent.set()
            self._thread = None
        threadAktif.join(timeout=2.0)
