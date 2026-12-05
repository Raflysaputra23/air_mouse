import threading

from air_mouse.hotkey_global import (
    VK_F8,
    VK_F9,
    VK_F10,
    WM_HOTKEY,
    AksiHotkey,
    ListenerHotkeyGlobal,
)


def test_fallback_polling_saat_register_hotkey_gagal():
    skripTombolF8 = [0x8000, 0x8000, 0, 0x8000, 0]
    indeksF8 = 0
    kunciSkrip = threading.Lock()
    selesaiTigaTick = threading.Event()
    selesaiLimaTick = threading.Event()
    daftarUnregister: list[int] = []

    def registerGagal(hWnd, idHotkey: int, modifiers: int, vk: int) -> int:
        return 0

    def unregisterMock(hWnd, idHotkey: int) -> int:
        daftarUnregister.append(idHotkey)
        return 1

    def getAsyncMock(vk: int) -> int:
        nonlocal indeksF8
        if vk != VK_F8:
            return 0
        with kunciSkrip:
            if indeksF8 < len(skripTombolF8):
                nilai = skripTombolF8[indeksF8]
                indeksF8 += 1
            else:
                nilai = 0
            if indeksF8 >= 3:
                selesaiTigaTick.set()
            if indeksF8 >= 5:
                selesaiLimaTick.set()
            return nilai

    listener = ListenerHotkeyGlobal(
        registerFn=registerGagal,
        unregisterFn=unregisterMock,
        getAsyncKeyStateFn=getAsyncMock,
    )
    listener.mulai()
    try:
        assert selesaiTigaTick.wait(timeout=2.0)
        assert selesaiLimaTick.wait(timeout=2.0)
        daftarEvent = listener.ambilSemuaEvent()
        # penekanan 2 tick berturut-turut hanya memicu satu kali, lalu memicu lagi setelah dilepas
        assert daftarEvent == [AksiHotkey.TOGGLE_PAUSE, AksiHotkey.TOGGLE_PAUSE]
        assert listener.ambilSemuaEvent() == []
    finally:
        listener.berhenti()

    assert daftarUnregister == []


def test_register_hotkey_berhasil_terima_wm_hotkey_dan_unregister():
    idUntukVk: dict[int, int] = {}
    daftarThreadRegister: list[int] = []
    daftarThreadPeek: list[int] = []
    daftarThreadUnregister: list[int] = []
    daftarIdUnregister: list[int] = []
    semuaPesanTerproses = threading.Event()
    antreanPesan: list[tuple[int, int | None]] = [
        (0x0400, None),
        (WM_HOTKEY, VK_F9),
        (WM_HOTKEY, VK_F10),
    ]

    def registerSukses(hWnd, idHotkey: int, modifiers: int, vk: int) -> int:
        daftarThreadRegister.append(threading.get_ident())
        idUntukVk[vk] = idHotkey
        return 1

    def peekMock(lpMsg, hWnd, filterMin: int, filterMax: int, removeMsg: int) -> int:
        daftarThreadPeek.append(threading.get_ident())
        if not antreanPesan:
            semuaPesanTerproses.set()
            return 0
        kodePesan, vkTarget = antreanPesan.pop(0)
        lpMsg.contents.message = kodePesan
        lpMsg.contents.wParam = 999 if vkTarget is None else idUntukVk[vkTarget]
        return 1

    def unregisterMock(hWnd, idHotkey: int) -> int:
        daftarThreadUnregister.append(threading.get_ident())
        daftarIdUnregister.append(idHotkey)
        return 1

    listener = ListenerHotkeyGlobal(
        registerFn=registerSukses,
        unregisterFn=unregisterMock,
        getAsyncKeyStateFn=lambda vk: 0,
        peekMessageFn=peekMock,
    )
    listener.mulai()
    try:
        assert semuaPesanTerproses.wait(timeout=2.0)
        daftarEvent = listener.ambilSemuaEvent()
        assert daftarEvent == [AksiHotkey.TOGGLE_HUD, AksiHotkey.KELUAR]
        assert listener.ambilSemuaEvent() == []
    finally:
        listener.berhenti()

    assert set(daftarIdUnregister) == set(idUntukVk.values())
    assert len(daftarIdUnregister) == 3

    # verifikasi RegisterHotKey, PeekMessageW, dan UnregisterHotKey berjalan di thread worker yang sama
    idThreadUtama = threading.get_ident()
    semuaThreadWorker = set(daftarThreadRegister + daftarThreadPeek + daftarThreadUnregister)
    assert len(semuaThreadWorker) == 1
    assert idThreadUtama not in semuaThreadWorker


def test_konflik_parsial_gabungan_wm_hotkey_dan_fallback():
    idTerdaftar: dict[int, int] = {}
    daftarVkDipolling: list[int] = []
    daftarUnregister: list[int] = []
    pesanF9Terkirim = False
    f8SudahDitekan = threading.Event()
    f9SudahTerproses = threading.Event()
    f8SudahDipicu = False

    def registerParsial(hWnd, idHotkey: int, modifiers: int, vk: int) -> int:
        if vk == VK_F8:
            return 0
        idTerdaftar[vk] = idHotkey
        return 1

    def peekParsial(lpMsg, hWnd, filterMin: int, filterMax: int, removeMsg: int) -> int:
        nonlocal pesanF9Terkirim
        if not pesanF9Terkirim:
            pesanF9Terkirim = True
            lpMsg.contents.message = WM_HOTKEY
            lpMsg.contents.wParam = idTerdaftar[VK_F9]
            return 1
        f9SudahTerproses.set()
        return 0

    def getAsyncParsial(vk: int) -> int:
        nonlocal f8SudahDipicu
        daftarVkDipolling.append(vk)
        if vk == VK_F8 and not f8SudahDipicu:
            f8SudahDipicu = True
            f8SudahDitekan.set()
            return 0x8000
        return 0

    def unregisterMock(hWnd, idHotkey: int) -> int:
        daftarUnregister.append(idHotkey)
        return 1

    listener = ListenerHotkeyGlobal(
        registerFn=registerParsial,
        unregisterFn=unregisterMock,
        getAsyncKeyStateFn=getAsyncParsial,
        peekMessageFn=peekParsial,
    )
    listener.mulai()
    try:
        assert f9SudahTerproses.wait(timeout=2.0)
        assert f8SudahDitekan.wait(timeout=2.0)
        # hentikan thread agar siklus poll saat ini selesai sebelum memeriksa antrean
        listener.berhenti()
        daftarEvent = listener.ambilSemuaEvent()
        assert AksiHotkey.TOGGLE_HUD in daftarEvent
        assert AksiHotkey.TOGGLE_PAUSE in daftarEvent
    finally:
        listener.berhenti()

    assert set(daftarVkDipolling) == {VK_F8}
    assert set(daftarUnregister) == {idTerdaftar[VK_F9], idTerdaftar[VK_F10]}


def test_mulai_dan_berhenti_idempoten():
    jumlahRegister = 0
    jumlahUnregister = 0

    def registerMock(hWnd, idHotkey: int, modifiers: int, vk: int) -> int:
        nonlocal jumlahRegister
        jumlahRegister += 1
        return 1

    def unregisterMock(hWnd, idHotkey: int) -> int:
        nonlocal jumlahUnregister
        jumlahUnregister += 1
        return 1

    listener = ListenerHotkeyGlobal(
        registerFn=registerMock,
        unregisterFn=unregisterMock,
        getAsyncKeyStateFn=lambda vk: 0,
        peekMessageFn=lambda *args: 0,
    )
    listener.berhenti()
    listener.mulai()
    listener.mulai()
    listener.berhenti()
    listener.berhenti()

    assert jumlahRegister == 3
    assert jumlahUnregister == 3
