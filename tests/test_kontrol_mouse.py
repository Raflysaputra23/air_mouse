import ast
import ctypes
from pathlib import Path

import pytest

from air_mouse.kontrol_mouse import (
    INPUT,
    INPUT_MOUSE,
    MOUSEEVENTF_ABSOLUTE,
    MOUSEEVENTF_LEFTDOWN,
    MOUSEEVENTF_LEFTUP,
    MOUSEEVENTF_MOVE,
    MOUSEEVENTF_RIGHTDOWN,
    MOUSEEVENTF_RIGHTUP,
    MOUSEEVENTF_WHEEL,
    MOUSEINPUT,
    KontrolMouseWin32,
    konversiKoordinatAbsolut,
)
from air_mouse.mesin_gestur import (
    KlikKanan,
    KlikKiri,
    LepasDrag,
    MulaiDrag,
    PindahKursor,
    ScrollVertikal,
)


def test_konversi_koordinat_absolut_pojok_dan_clamping():
    assert konversiKoordinatAbsolut(0, 0, 1920, 1080) == (0, 0)
    assert konversiKoordinatAbsolut(1919, 1079, 1920, 1080) == (65535, 65535)
    assert konversiKoordinatAbsolut(-50, 5000, 1920, 1080) == (0, 65535)
    assert konversiKoordinatAbsolut(5000, -10, 1920, 1080) == (65535, 0)

    with pytest.raises(ValueError):
        konversiKoordinatAbsolut(0, 0, 0, 1080)
    with pytest.raises(ValueError):
        konversiKoordinatAbsolut(0, 0, 1920, -1)


def test_ukuran_struct_input_win32_64bit():
    # pastikan ukuran struct sesuai ABI Windows 64-bit agar SendInput tidak gagal diam-diam
    assert ctypes.sizeof(ctypes.c_void_p) == 8
    assert ctypes.sizeof(MOUSEINPUT) == 32
    assert ctypes.sizeof(INPUT) == 40


def test_eksekusi_semua_perintah_dan_idempotensi_safety_release():
    daftarEvent: list[tuple[int, int, int, int]] = []

    def kirimMock(flags: int, dx: int, dy: int, mouseData: int) -> None:
        daftarEvent.append((flags, dx, dy, mouseData))

    kontrol = KontrolMouseWin32(
        kirimEventFn=kirimMock,
        ambilUkuranLayarFn=lambda: (1920, 1080),
    )

    assert kontrol.lebarLayar == 1920
    assert kontrol.tinggiLayar == 1080
    assert kontrol.sedangDrag is False

    kontrol.eksekusiPerintah(
        [
            PindahKursor(0, 0),
            PindahKursor(1919, 1079),
            KlikKiri(),
            MulaiDrag(),
        ]
    )
    assert kontrol.sedangDrag is True

    kontrol.eksekusiPerintah(
        [
            KlikKanan(),
            ScrollVertikal(120),
            ScrollVertikal(-120),
        ]
    )

    # safety release harus melepas LEFTUP tepat sekali lalu idempoten pada panggilan berikutnya
    kontrol.lepasSemuaTombol()
    assert kontrol.sedangDrag is False
    kontrol.lepasSemuaTombol()

    kontrol.eksekusiPerintah([MulaiDrag(), LepasDrag(), LepasDrag()])
    assert kontrol.sedangDrag is False

    assert daftarEvent == [
        (MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, 0, 0, 0),
        (MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, 65535, 65535, 0),
        (MOUSEEVENTF_LEFTDOWN, 0, 0, 0),
        (MOUSEEVENTF_LEFTUP, 0, 0, 0),
        (MOUSEEVENTF_LEFTDOWN, 0, 0, 0),
        (MOUSEEVENTF_RIGHTDOWN, 0, 0, 0),
        (MOUSEEVENTF_RIGHTUP, 0, 0, 0),
        (MOUSEEVENTF_WHEEL, 0, 0, 120),
        (MOUSEEVENTF_WHEEL, 0, 0, (-120) & 0xFFFFFFFF),
        (MOUSEEVENTF_LEFTUP, 0, 0, 0),
        (MOUSEEVENTF_LEFTDOWN, 0, 0, 0),
        (MOUSEEVENTF_LEFTUP, 0, 0, 0),
    ]


def test_jalur_win32_dpi_awareness_fallback_dan_send_input(monkeypatch: pytest.MonkeyPatch):
    daftarPanggilan: list[str] = []
    daftarInputTerkirim: list[tuple[int, int, int, int, int]] = []

    class _FungsiMock:
        def __init__(self, impl) -> None:
            self._impl = impl
            self.argtypes = None
            self.restype = None

        def __call__(self, *args):
            return self._impl(*args)

    class _User32Mock:
        def __init__(self) -> None:
            self.SetProcessDpiAwarenessContext = _FungsiMock(self._dpiContextGagal)
            self.SetProcessDPIAware = _FungsiMock(self._dpiAwareFallback)
            self.GetSystemMetrics = _FungsiMock(self._metrics)
            self.SendInput = _FungsiMock(self._sendInput)

        def _dpiContextGagal(self, konteks) -> int:
            daftarPanggilan.append("SetProcessDpiAwarenessContext")
            return 0

        def _dpiAwareFallback(self) -> int:
            daftarPanggilan.append("SetProcessDPIAware")
            return 1

        def _metrics(self, indeks: int) -> int:
            return 1920 if indeks == 0 else 1080

        def _sendInput(self, jumlah: int, ptrInput, ukuranStruct: int) -> int:
            assert jumlah == 1
            assert ukuranStruct == 40
            # baca ulang struct INPUT dari pointer ctypes untuk verifikasi layout memori 64-bit
            objInput = ctypes.cast(ptrInput, ctypes.POINTER(INPUT)).contents
            daftarInputTerkirim.append(
                (
                    objInput.type,
                    objInput.mi.dwFlags,
                    objInput.mi.dx,
                    objInput.mi.dy,
                    objInput.mi.mouseData,
                )
            )
            return 1

    user32Mock = _User32Mock()
    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: user32Mock)

    kontrol = KontrolMouseWin32()
    kontrol.eksekusiPerintah([ScrollVertikal(-120)])

    assert daftarPanggilan == ["SetProcessDpiAwarenessContext", "SetProcessDPIAware"]
    assert kontrol.lebarLayar == 1920
    assert kontrol.tinggiLayar == 1080
    assert daftarInputTerkirim == [
        (INPUT_MOUSE, MOUSEEVENTF_WHEEL, 0, 0, (-120) & 0xFFFFFFFF)
    ]


def test_kontrol_mouse_tidak_memakai_pyautogui():
    sumberModul = Path(__file__).resolve().parents[1] / "src" / "air_mouse" / "kontrol_mouse.py"
    pohonAst = ast.parse(sumberModul.read_text(encoding="utf-8"))
    daftarImpor: set[str] = set()
    for node in ast.walk(pohonAst):
        if isinstance(node, ast.Import):
            daftarImpor.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            daftarImpor.add(node.module.split(".")[0])
    assert "pyautogui" not in daftarImpor


def test_uipi_terblokir_dan_mode_virtual_desktop(monkeypatch: pytest.MonkeyPatch):
    hasilSendInput = [0, 1]

    class _FungsiVirtualMock:
        def __init__(self, impl) -> None:
            self._impl = impl
            self.argtypes = None
            self.restype = None

        def __call__(self, *args):
            return self._impl(*args)

    class _User32VirtualMock:
        def __init__(self) -> None:
            self.SetProcessDpiAwarenessContext = _FungsiVirtualMock(lambda _ctx: 1)
            self.SetProcessDPIAware = _FungsiVirtualMock(lambda: 1)
            self.GetSystemMetrics = _FungsiVirtualMock(self._metrics)
            self.SendInput = _FungsiVirtualMock(self._sendInput)

        def _metrics(self, idx: int) -> int:
            if idx == 78:
                return 3840
            if idx == 79:
                return 1080
            return 1920 if idx == 0 else 1080

        def _sendInput(self, _count, _ptrInput, _ukuran) -> int:
            return hasilSendInput.pop(0) if hasilSendInput else 1

    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: _User32VirtualMock())
    kontrol = KontrolMouseWin32(pakaiSemuaMonitor=True)
    assert kontrol.lebarLayar == 3840
    assert kontrol.tinggiLayar == 1080
    assert kontrol.inputTerblokir is False

    kontrol.eksekusiPerintah([PindahKursor(100, 100)])
    assert kontrol.inputTerblokir is True

    kontrol.eksekusiPerintah([PindahKursor(200, 200)])
    assert kontrol.inputTerblokir is False

    daftarFlag: list[int] = []
    kontrolFlag = KontrolMouseWin32(
        kirimEventFn=lambda flags, _dx, _dy, _data: daftarFlag.append(flags),
        ambilUkuranLayarFn=lambda: (3840, 1080),
        pakaiSemuaMonitor=True,
    )
    kontrolFlag.eksekusiPerintah([PindahKursor(1920, 540)])
    assert daftarFlag == [MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | 0x4000]


def test_deduplikasi_pindah_kursor_dan_reuse_struct_input(monkeypatch: pytest.MonkeyPatch):
    daftarPanggilan: list[tuple[int, int, int]] = []
    hasilSendInput = [1, 1, 0, 1, 1]
    alamatStruct: list[int] = []

    class _FungsiMock:
        def __init__(self, impl) -> None:
            self._impl = impl
            self.argtypes = None
            self.restype = None

        def __call__(self, *args):
            return self._impl(*args)

    class _User32Mock:
        def __init__(self) -> None:
            self.SetProcessDpiAwarenessContext = _FungsiMock(lambda _ctx: 1)
            self.SetProcessDPIAware = _FungsiMock(lambda: 1)
            self.GetSystemMetrics = _FungsiMock(lambda idx: 1920 if idx == 0 else 1080)
            self.SendInput = _FungsiMock(self._sendInput)

        def _sendInput(self, _count, ptrInput, _ukuran) -> int:
            alamatStruct.append(ctypes.addressof(ptrInput.contents))
            mi = ptrInput.contents.mi
            daftarPanggilan.append((mi.dwFlags, mi.dx, mi.dy))
            return hasilSendInput.pop(0) if hasilSendInput else 1

    monkeypatch.setattr(ctypes, "WinDLL", lambda *args, **kwargs: _User32Mock())
    kontrol = KontrolMouseWin32()
    objInputAwal = kontrol._eventInput

    # koordinat identik beruntun hanya dikirim sekali saat tidak terblokir
    kontrol.eksekusiPerintah([PindahKursor(500, 400), PindahKursor(500, 400)])
    assert len(daftarPanggilan) == 1

    # koordinat berbeda tetap dikirim
    kontrol.eksekusiPerintah([PindahKursor(600, 400)])
    assert len(daftarPanggilan) == 2

    # saat UIPI terblokir (SendInput=0), panggilan koordinat sama tetap dicoba ulang
    kontrol.eksekusiPerintah([PindahKursor(700, 400), PindahKursor(700, 400)])
    assert len(daftarPanggilan) == 4
    assert kontrol.inputTerblokir is False

    # setelah lepasSemuaTombol, koordinat sama harus dikirim lagi untuk sinkronisasi
    kontrol.lepasSemuaTombol()
    kontrol.eksekusiPerintah([PindahKursor(700, 400)])
    assert len(daftarPanggilan) == 5
    assert kontrol._eventInput is objInputAwal
    assert len(set(alamatStruct)) == 1
