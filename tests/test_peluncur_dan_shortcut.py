from pathlib import Path
import struct
from types import SimpleNamespace

import air_mouse
from air_mouse.buat_shortcut import (
    _cariFolderDesktop,
    _tentukanDirektoriProyek,
    buatIkonAirMouse,
)
from air_mouse.peluncur import jalankanToggle
from air_mouse.pengendali_instance import PengendaliInstance


class _Kernel32InstancePalsu:
    def __init__(self, *, sudahAda: bool = False) -> None:
        self.errorTerakhir = 0
        self.sudahAda = sudahAda
        self.eventAktif = False
        self.catatan: list[str] = []
        self.handleTerakhir = 100
        self.hasilWaitMutex = 0

    def getLastError(self) -> int:
        return self.errorTerakhir

    def setLastError(self, nilai: int) -> None:
        self.errorTerakhir = nilai

    def CreateMutexW(self, _sa, initialOwner: bool, _nama: str) -> int:
        self.handleTerakhir += 1
        self.catatan.append(f"CreateMutexW:{initialOwner}")
        if self.sudahAda:
            self.errorTerakhir = 183
        return self.handleTerakhir

    def CreateEventW(self, _sa, _manualReset: bool, _initialState: bool, _nama: str) -> int:
        self.handleTerakhir += 1
        self.catatan.append("CreateEventW")
        return self.handleTerakhir

    def ResetEvent(self, handle: int) -> int:
        self.eventAktif = False
        self.catatan.append(f"ResetEvent:{handle}")
        return 1

    def SetEvent(self, handle: int) -> int:
        self.eventAktif = True
        self.catatan.append(f"SetEvent:{handle}")
        return 1

    def WaitForSingleObject(self, handle: int, timeoutMs: int) -> int:
        self.catatan.append(f"Wait:{handle}:{timeoutMs}")
        if timeoutMs == 0:
            return 0 if self.eventAktif else 0x00000102
        return self.hasilWaitMutex

    def ReleaseMutex(self, handle: int) -> int:
        self.catatan.append(f"ReleaseMutex:{handle}")
        return 1

    def CloseHandle(self, handle: int) -> int:
        self.catatan.append(f"CloseHandle:{handle}")
        return 1


def test_pengendali_instance_kunci_tolak_duplikat_dan_sinyal_berhenti():
    k1 = _Kernel32InstancePalsu(sudahAda=False)
    p1 = PengendaliInstance(
        kernel32=k1,
        getLastErrorFn=k1.getLastError,
        setLastErrorFn=k1.setLastError,
    )
    assert p1.cobaKunci() is True
    assert p1.dimintaBerhenti() is False
    assert any(item.startswith("ResetEvent:") for item in k1.catatan)

    # instance kedua saat mutex sudah ada wajib gagal mengunci dan menutup handle duplikat
    k2 = _Kernel32InstancePalsu(sudahAda=True)
    p2 = PengendaliInstance(
        kernel32=k2,
        getLastErrorFn=k2.getLastError,
        setLastErrorFn=k2.setLastError,
    )
    assert p2.cobaKunci() is False
    assert any(item.startswith("CloseHandle:") for item in k2.catatan)

    assert p2.kirimSinyalBerhenti(tungguBerhentiMs=500) is True
    assert k2.eventAktif is True
    assert any(item.startswith("SetEvent:") for item in k2.catatan)
    assert any(item.startswith("Wait:") and item.endswith(":500") for item in k2.catatan)
    assert any(item.startswith("ReleaseMutex:") for item in k2.catatan)

    # simulasikan event berhenti aktif terbaca dari instance pertama
    k1.eventAktif = True
    assert p1.dimintaBerhenti() is True

    p1.lepaskan()
    jumlahSebelum = len(k1.catatan)
    # pemanggilan ulang lepaskan harus idempoten tanpa menyentuh handle lagi
    p1.lepaskan()
    assert len(k1.catatan) == jumlahSebelum


def test_jalankan_toggle_nyala_matikan_dan_dialog_error(monkeypatch):
    class _PengendaliPalsu:
        def __init__(self, bolehKunci: bool) -> None:
            self.bolehKunci = bolehKunci
            self.jumlahSinyal = 0
            self.jumlahLepas = 0

        def cobaKunci(self) -> bool:
            return self.bolehKunci

        def kirimSinyalBerhenti(self) -> bool:
            self.jumlahSinyal += 1
            return True

        def lepaskan(self) -> None:
            self.jumlahLepas += 1

    # mode nyala: default memakai --tanpa-hud dan selalu melepas kunci di akhir
    pNyala = _PengendaliPalsu(True)
    argumenDiterima: list[tuple[list[str], object]] = []

    def jalankanSukses(argv: list[str], *, pengendaliInstance=None) -> int:
        argumenDiterima.append((argv, pengendaliInstance))
        return 0

    assert jalankanToggle([], pengendali=pNyala, jalankanFn=jalankanSukses) == 0
    assert argumenDiterima == [(["--tanpa-hud"], pNyala)]
    assert pNyala.jumlahLepas == 1

    # mode matikan saat sudah berjalan: kirim sinyal berhenti dan langsung keluar
    pMati = _PengendaliPalsu(False)
    terpanggil = [False]
    assert (
        jalankanToggle(
            None,
            pengendali=pMati,
            jalankanFn=lambda *_a, **_kw: terpanggil.__setitem__(0, True) or 0,
        )
        == 0
    )
    assert pMati.jumlahSinyal == 1
    assert terpanggil[0] is False

    # mode gagal saat sys.stderr is None (pythonw.exe) wajib tampilkan dialog error
    import sys

    pGagal = _PengendaliPalsu(True)
    pesanDialog: list[str] = []
    monkeypatch.setattr(sys, "stderr", None)

    def jalankanGagal(_argv: list[str], *, pengendaliInstance=None) -> int:
        print("Kamera tidak ditemukan", file=sys.stderr)
        return 1

    assert (
        jalankanToggle(
            ["--tanpa-hud"],
            pengendali=pGagal,
            jalankanFn=jalankanGagal,
            tampilkanErrorFn=pesanDialog.append,
        )
        == 1
    )
    assert pesanDialog == ["Kamera tidak ditemukan"]
    assert pGagal.jumlahLepas == 1


def test_buat_ikon_air_mouse_hasilkan_ico_multi_ukuran(tmp_path: Path):
    pathIco = buatIkonAirMouse(tmp_path / "air_mouse.ico")
    data = pathIco.read_bytes()
    assert data[:6] == b"\x00\x00\x01\x00\x03\x00"

    ukuranTerbaca: list[int] = []
    for indeks in range(3):
        awal = 6 + (indeks * 16)
        w, h, _, _, _, bpp, ukuranBytes, offset = struct.unpack(
            "<BBBBHHII",
            data[awal : awal + 16],
        )
        assert bpp == 32
        ukuranTerbaca.append(256 if w == 0 and h == 0 else w)
        assert data[offset : offset + 4] == b"\x89PNG"
        assert len(data[offset : offset + ukuranBytes]) == ukuranBytes
    assert ukuranTerbaca == [32, 48, 256]


def test_metadata_hak_cipta_dan_fallback_direktori_shortcut(tmp_path: Path):
    assert air_mouse.__author__ == "M. Rafly Saputra"
    assert air_mouse.__license__ == "MIT"
    assert "M. Rafly Saputra" in air_mouse.__copyright__

    akarAsli = Path(__file__).resolve().parents[1]
    modulAsli = akarAsli / "src" / "air_mouse" / "buat_shortcut.py"
    assert _tentukanDirektoriProyek(pathModul=modulAsli, cwd=tmp_path) == akarAsli

    # simulasi paket diinstall ke site-packages tanpa pyproject.toml di parent
    modulSitePackages = tmp_path / "venv" / "Lib" / "site-packages" / "air_mouse" / "buat_shortcut.py"
    modulSitePackages.parent.mkdir(parents=True)
    modulSitePackages.write_text("", encoding="utf-8")
    direktoriKerja = tmp_path / "kerja"
    direktoriKerja.mkdir()
    assert _tentukanDirektoriProyek(pathModul=modulSitePackages, cwd=direktoriKerja) == direktoriKerja.resolve()


def test_cari_folder_desktop_shell_dan_fallback(monkeypatch):
    monkeypatch.setattr(
        "air_mouse.buat_shortcut.subprocess.run",
        lambda *_a, **_kw: SimpleNamespace(stdout="C:\\Users\\Tes\\OneDrive\\Desktop\n"),
    )
    assert _cariFolderDesktop() == Path("C:\\Users\\Tes\\OneDrive\\Desktop")

    def gagalShell(*_a, **_kw):
        raise OSError("powershell gagal")

    monkeypatch.setattr("air_mouse.buat_shortcut.subprocess.run", gagalShell)
    assert _cariFolderDesktop() == Path.home() / "Desktop"
