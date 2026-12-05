import ctypes

import numpy as np

from air_mouse.kinerja_win32 import (
    PROCESS_POWER_THROTTLING_STATE,
    PengaturKinerjaWin32,
)
from air_mouse.mesin_gestur import HasilEvaluasi, StatusGestur
from air_mouse.overlay_status_mini import (
    OverlayStatusMini,
    _BackendLayeredWin32,
    hitungOpasitasMini,
    renderKanvasMiniBgra,
)


def _buatHasil(
    status: StatusGestur,
    labelHud: str | None = None,
    progresPause: float = 0.0,
) -> HasilEvaluasi:
    return HasilEvaluasi(
        status=status,
        labelHud=labelHud if labelHud is not None else status.value,
        daftarPerintah=[],
        rasioCubitKiri=0.6,
        rasioCubitKanan=0.8,
        progresPause=progresPause,
    )


def test_pengatur_kinerja_win32_aktifkan_fallback_dan_pulihkan():
    catatan: list[tuple[str, object]] = []
    hasilThrottle = [0, 1, 1]

    class _Kernel32Mock:
        def GetCurrentProcess(self) -> int:
            return 99

        def SetProcessInformation(self, hProc, infoClass, ptrState, ukuran) -> int:
            assert hProc == 99
            assert infoClass == 4
            assert ukuran == ctypes.sizeof(PROCESS_POWER_THROTTLING_STATE)
            stateObj = ctypes.cast(ptrState, ctypes.POINTER(PROCESS_POWER_THROTTLING_STATE)).contents
            catatan.append(("SetProcessInformation", (stateObj.ControlMask, stateObj.StateMask)))
            return hasilThrottle.pop(0)

        def GetPriorityClass(self, hProc) -> int:
            assert hProc == 99
            return 0x00000020

        def SetPriorityClass(self, hProc, kelas) -> int:
            assert hProc == 99
            catatan.append(("SetPriorityClass", kelas))
            return 1

    class _WinmmMock:
        def timeBeginPeriod(self, periode: int) -> int:
            catatan.append(("timeBeginPeriod", periode))
            return 0

        def timeEndPeriod(self, periode: int) -> int:
            catatan.append(("timeEndPeriod", periode))
            return 0

    pengatur = PengaturKinerjaWin32(kernel32=_Kernel32Mock(), winmm=_WinmmMock())
    pengatur.aktifkan()
    pengatur.aktifkan()

    assert catatan == [
        ("timeBeginPeriod", 1),
        ("SetProcessInformation", (0x1 | 0x4, 0)),
        ("SetProcessInformation", (0x1, 0)),
        ("SetPriorityClass", 0x00008000),
    ]

    pengatur.pulihkan()
    pengatur.pulihkan()
    assert catatan[-3:] == [
        ("SetProcessInformation", (0, 0)),
        ("SetPriorityClass", 0x00000020),
        ("timeEndPeriod", 1),
    ]


def test_hitung_opasitas_mini_dan_transisi_halus():
    assert hitungOpasitasMini(1000, 500, durasiAktifMs=2500) == 228
    assert hitungOpasitasMini(3000, 500, durasiAktifMs=2500) == 228

    tengah = hitungOpasitasMini(3250, 500, durasiAktifMs=2500, durasiTransisiMs=500)
    assert 76 < tengah < 228

    assert hitungOpasitasMini(3500, 500, durasiAktifMs=2500, durasiTransisiMs=500) == 76
    assert hitungOpasitasMini(8000, 500, durasiAktifMs=2500, durasiTransisiMs=500) == 76
    assert hitungOpasitasMini(8000, 500, durasiAktifMs=2500, paksaTerang=True) == 228


def test_render_kanvas_mini_bgra_premultiplied_dan_progres():
    kanvas = renderKanvasMiniBgra("GERAK", (90, 220, 110), progresPause=0.0)
    assert kanvas.shape == (32, 240, 4)
    assert kanvas.dtype == np.uint8
    assert kanvas.flags["C_CONTIGUOUS"]
    # piksel sudut terluar kapsul harus transparan penuh dan premultiplied nol
    assert tuple(int(v) for v in kanvas[0, 0]) == (0, 0, 0, 0)
    assert int(kanvas[16, 120, 3]) == 255
    assert np.all(kanvas[:, :, 0] <= kanvas[:, :, 3])
    assert np.all(kanvas[:, :, 1] <= kanvas[:, :, 3])
    assert np.all(kanvas[:, :, 2] <= kanvas[:, :, 3])

    kanvasPause = renderKanvasMiniBgra("DIAM", (150, 158, 170), progresPause=0.5)
    kanvasTanpaProgres = renderKanvasMiniBgra("DIAM", (150, 158, 170), progresPause=0.0)
    assert not np.array_equal(kanvasPause, kanvasTanpaProgres)


def test_overlay_status_mini_cache_auto_pudar_dan_uipi():
    class _BackendPalsu:
        def __init__(self) -> None:
            self.frameTerkirim: list[tuple[tuple[int, int], int]] = []
            self.jumlahPompa = 0
            self.jumlahSembunyi = 0
            self.jumlahTutup = 0

        def lebarMonitorUtama(self) -> int:
            return 1920

        def tampilkanFrame(self, _kanvas, posX: int, posY: int, opasitas: int) -> None:
            self.frameTerkirim.append(((posX, posY), opasitas))

        def pompaPesan(self) -> None:
            self.jumlahPompa += 1

        def sembunyikan(self) -> None:
            self.jumlahSembunyi += 1

        def tutup(self) -> None:
            self.jumlahTutup += 1

    backend = _BackendPalsu()
    # simulasikan multi-monitor 3840x1080 tapi overlay tetap di atas-tengah monitor utama 1920
    overlay = OverlayStatusMini(3840, 1080, durasiAktifMs=2500, backend=backend)

    hasilGerak = _buatHasil(StatusGestur.GERAK)
    overlay.perbarui(hasilGerak, waktuMs=100)
    overlay.perbarui(hasilGerak, waktuMs=1500)
    assert len(backend.frameTerkirim) == 1
    assert backend.frameTerkirim[0] == (((1920 - 240) // 2, 10), 228)
    assert overlay.teksTerakhir == "GERAK"

    # melewati 2500 ms + 500 ms transisi -> memudar ke 76
    overlay.perbarui(hasilGerak, waktuMs=3200)
    assert overlay.opasitasTerakhir == 76
    jumlahSebelumIdle = len(backend.frameTerkirim)
    overlay.perbarui(hasilGerak, waktuMs=4000)
    assert len(backend.frameTerkirim) == jumlahSebelumIdle

    # perubahan status langsung mengembalikan kecerahan penuh 228
    overlay.perbarui(_buatHasil(StatusGestur.DRAG), waktuMs=4100)
    assert overlay.opasitasTerakhir == 228
    assert overlay.teksTerakhir == "DRAG"

    # input UIPI terblokir memaksa label ADMIN / UIPI tetap terang
    overlay.perbarui(_buatHasil(StatusGestur.GERAK), inputTerblokir=True, waktuMs=9000)
    assert overlay.opasitasTerakhir == 228
    assert overlay.teksTerakhir == "ADMIN / UIPI"

    overlay.sembunyikan()
    assert overlay.sedangTampil is False
    assert backend.jumlahSembunyi == 1
    overlay.tutup()
    assert backend.jumlahTutup == 1
    assert backend.jumlahPompa >= 5


def test_backend_layered_win32_reuse_gdi_dan_tutup():
    catatan: list[str] = []
    bufferDib = bytearray(32 * 240 * 4)
    arrBuffer = (ctypes.c_ubyte * len(bufferDib)).from_buffer(bufferDib)
    alamatDib = ctypes.addressof(arrBuffer)

    class _User32Mock:
        def GetDC(self, _hwnd) -> int:
            catatan.append("GetDC")
            return 101

        def ReleaseDC(self, _hwnd, _hdc) -> int:
            catatan.append("ReleaseDC")
            return 1

        def RegisterClassExW(self, _wc) -> int:
            catatan.append("RegisterClassExW")
            return 1

        def CreateWindowExW(self, *_args) -> int:
            catatan.append("CreateWindowExW")
            return 202

        def UpdateLayeredWindow(self, *_args) -> int:
            catatan.append("UpdateLayeredWindow")
            return 1

        def SetWindowPos(self, *_args) -> int:
            catatan.append("SetWindowPos")
            return 1

        def ShowWindow(self, _hwnd, cmd: int) -> int:
            catatan.append(f"ShowWindow:{cmd}")
            return 1

        def DestroyWindow(self, _hwnd) -> int:
            catatan.append("DestroyWindow")
            return 1

    class _Gdi32Mock:
        def CreateCompatibleDC(self, _hdc) -> int:
            catatan.append("CreateCompatibleDC")
            return 303

        def CreateDIBSection(self, _hdc, _bmi, _usage, ppvBits, _sec, _off) -> int:
            catatan.append("CreateDIBSection")
            ctypes.cast(ppvBits, ctypes.POINTER(ctypes.c_void_p)).contents.value = alamatDib
            return 404

        def SelectObject(self, _hdc, obj: int) -> int:
            catatan.append(f"SelectObject:{obj}")
            return 505

        def DeleteObject(self, _obj) -> int:
            catatan.append("DeleteObject")
            return 1

        def DeleteDC(self, _hdc) -> int:
            catatan.append("DeleteDC")
            return 1

    class _Kernel32Mock:
        def GetModuleHandleW(self, _name) -> int:
            return 777

    backend = _BackendLayeredWin32(
        user32=_User32Mock(),
        gdi32=_Gdi32Mock(),
        kernel32=_Kernel32Mock(),
    )
    kanvas1 = np.full((32, 240, 4), 120, dtype=np.uint8)
    kanvas2 = np.full((32, 240, 4), 210, dtype=np.uint8)

    # tiga kali tampilkanFrame pada posisi sama hanya buat GDI & ShowWindow sekali
    backend.tampilkanFrame(kanvas1, 100, 10, 228)
    backend.tampilkanFrame(kanvas1, 100, 10, 150)
    backend.tampilkanFrame(kanvas2, 100, 10, 76)

    assert catatan.count("CreateCompatibleDC") == 1
    assert catatan.count("CreateDIBSection") == 1
    assert catatan.count("UpdateLayeredWindow") == 3
    assert catatan.count("SetWindowPos") == 1
    assert catatan.count("ShowWindow:4") == 1
    assert bufferDib[0] == 210 and bufferDib[-1] == 210

    # setelah sembunyikan, tampilkanFrame kembali memanggil ShowWindow & SetWindowPos tanpa buat ulang DIB
    backend.sembunyikan()
    backend.tampilkanFrame(kanvas1, 100, 10, 228)
    assert catatan.count("CreateDIBSection") == 1
    assert catatan.count("ShowWindow:0") == 1
    assert catatan.count("ShowWindow:4") == 2

    backend.tutup()
    assert "SelectObject:505" in catatan
    assert "DeleteObject" in catatan
    assert "DeleteDC" in catatan
    assert "DestroyWindow" in catatan
