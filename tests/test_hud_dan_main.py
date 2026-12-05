import json
from pathlib import Path

import numpy as np
import pytest

from air_mouse.config import ConfigAplikasi
from air_mouse.hotkey_global import AksiHotkey
from air_mouse.kamera import ErrorKamera
from air_mouse.mesin_gestur import (
    DataTangan,
    HasilEvaluasi,
    LepasDrag,
    MulaiDrag,
    PindahKursor,
    StatusGestur,
    StatusJari,
)
import air_mouse.tampilan_hud as modulHud
from air_mouse.tampilan_hud import TampilanHud
from air_mouse.main import jalankanAplikasi, parseArgumenCli


def _buatDataTanganContoh(jarakCubitKiri: float = 0.7) -> DataTangan:
    skala = 0.2
    titik = [(0.5, 0.75, 0.0)] * 21
    titik[0] = (0.50, 0.80, 0.0)
    titik[1] = (0.43, 0.73, 0.0)
    titik[2] = (0.38, 0.66, 0.0)
    titik[3] = (0.35, 0.59, 0.0)
    titik[4] = (0.40, 0.52, 0.0)

    titik[5] = (0.45, 0.60, 0.0)
    titik[6] = (0.45, 0.50, 0.0)
    titik[7] = (0.45, 0.42, 0.0)
    titik[8] = (0.40 + jarakCubitKiri * skala, 0.52, 0.0)

    titik[9] = (0.50, 0.60, 0.0)
    titik[10] = (0.50, 0.55, 0.0)
    titik[11] = (0.50, 0.60, 0.0)
    titik[12] = (0.50, 0.65, 0.0)

    titik[13] = (0.55, 0.61, 0.0)
    titik[14] = (0.55, 0.57, 0.0)
    titik[15] = (0.55, 0.62, 0.0)
    titik[16] = (0.55, 0.66, 0.0)

    titik[17] = (0.60, 0.63, 0.0)
    titik[18] = (0.60, 0.60, 0.0)
    titik[19] = (0.60, 0.64, 0.0)
    titik[20] = (0.60, 0.68, 0.0)

    return DataTangan(
        titikLandmark=tuple(titik),
        skalaTelapak=skala,
        statusJari=StatusJari(
            telunjukLurus=True,
            tengahLurus=False,
            manisLurus=False,
            kelingkingLurus=False,
        ),
        waktuMs=100,
    )


def _buatHasil(status: StatusGestur, label: str | None = None) -> HasilEvaluasi:
    return HasilEvaluasi(
        status=status,
        labelHud=label or status.value,
        daftarPerintah=[],
        rasioCubitKiri=0.45,
        rasioCubitKanan=0.80,
    )


class _MousePalsu:
    def __init__(self, catatan: list[str] | None = None) -> None:
        self.lebarLayar = 1920
        self.tinggiLayar = 1080
        self.sedangDrag = False
        self.daftarEksekusi: list[list[object]] = []
        self.jumlahLepasSemua = 0
        self._catatan = catatan

    def eksekusiPerintah(self, daftarPerintah: list[object]) -> None:
        self.daftarEksekusi.append(list(daftarPerintah))
        for perintah in daftarPerintah:
            if isinstance(perintah, MulaiDrag):
                self.sedangDrag = True
            elif isinstance(perintah, LepasDrag):
                self.sedangDrag = False

    def lepasSemuaTombol(self) -> None:
        self.jumlahLepasSemua += 1
        self.sedangDrag = False
        if self._catatan is not None:
            self._catatan.append("mouse.lepasSemuaTombol")


class _KameraPalsu:
    def __init__(
        self,
        antreanFrame: list[tuple[np.ndarray | None, int]] | None = None,
        *,
        errorMulai: Exception | None = None,
        errorBerhenti: Exception | None = None,
        putusSetelahHabis: bool = False,
        errorRuntimeSaatPutus: ErrorKamera | None = None,
        maksPanggilanSetelahPutus: int | None = None,
        catatan: list[str] | None = None,
    ) -> None:
        self._antrean = list(antreanFrame or [])
        self._errorMulai = errorMulai
        self._errorBerhenti = errorBerhenti
        self._putusSetelahHabis = putusSetelahHabis
        self._errorRuntimeSaatPutus = errorRuntimeSaatPutus
        self._maksPanggilanSetelahPutus = maksPanggilanSetelahPutus
        self._catatan = catatan
        self.sedangBerjalan = True
        self.errorRuntime: ErrorKamera | None = None
        self.jumlahMulai = 0
        self.jumlahBerhenti = 0
        self._jumlahPanggilanSetelahPutus = 0
        self._terakhir: tuple[np.ndarray | None, int] = (None, 0)

    def mulai(self) -> None:
        self.jumlahMulai += 1
        if self._errorMulai is not None:
            raise self._errorMulai

    def ambilFrameTerbaru(self) -> tuple[np.ndarray | None, int]:
        if self._antrean:
            self._terakhir = self._antrean.pop(0)
            return self._terakhir
        if self._putusSetelahHabis:
            if not self.sedangBerjalan and self._maksPanggilanSetelahPutus is not None:
                self._jumlahPanggilanSetelahPutus += 1
                if self._jumlahPanggilanSetelahPutus >= self._maksPanggilanSetelahPutus:
                    raise AssertionError("Loop utama hang setelah kamera terputus")
            self.sedangBerjalan = False
            self.errorRuntime = self._errorRuntimeSaatPutus
        return self._terakhir

    def berhenti(self) -> None:
        self.jumlahBerhenti += 1
        if self._catatan is not None:
            self._catatan.append("kamera.berhenti")
        if self._errorBerhenti is not None:
            raise self._errorBerhenti


class _PelacakPalsu:
    def __init__(
        self,
        hasilList: list[DataTangan | None] | None = None,
        *,
        errorFrame: Exception | None = None,
        catatan: list[str] | None = None,
    ) -> None:
        self._hasilList = list(hasilList or [])
        self._errorFrame = errorFrame
        self._catatan = catatan
        self.jumlahTutup = 0
        self.jumlahProses = 0

    def prosesFrame(self, frameBgr: np.ndarray, waktuMs: int) -> DataTangan | None:
        self.jumlahProses += 1
        if self._errorFrame is not None:
            raise self._errorFrame
        if self._hasilList:
            return self._hasilList.pop(0)
        return None

    def tutup(self) -> None:
        self.jumlahTutup += 1
        if self._catatan is not None:
            self._catatan.append("pelacak.tutup")


class _FilterPalsu:
    def __init__(self) -> None:
        self.jumlahReset = 0
        self.jumlahSaring = 0

    def reset(self) -> None:
        self.jumlahReset += 1

    def saring(self, x: float, y: float, waktuDetik: float) -> tuple[float, float]:
        self.jumlahSaring += 1
        return (float(x), float(y))


class _MesinPalsu:
    def __init__(self, hasilEvaluasi: list[HasilEvaluasi] | None = None) -> None:
        self._hasilList = list(hasilEvaluasi or [])
        self.jumlahTogglePause = 0
        self.jumlahEvaluasi = 0
        self.sedangPause = False

    def togglePauseManual(self, waktuMs: int) -> list[object]:
        self.jumlahTogglePause += 1
        if self.sedangPause:
            self.sedangPause = False
            return []
        self.sedangPause = True
        return [LepasDrag()]

    def evaluasi(
        self,
        dataTangan: DataTangan | None,
        posisiLayar: tuple[int, int] | None,
        waktuMs: int,
    ) -> HasilEvaluasi:
        self.jumlahEvaluasi += 1
        if self._hasilList:
            return self._hasilList.pop(0)
        if self.sedangPause:
            return _buatHasil(StatusGestur.PAUSE)
        if dataTangan is None:
            return _buatHasil(StatusGestur.TIDAK_ADA_TANGAN)
        perintah = [PindahKursor(posisiLayar[0], posisiLayar[1])] if posisiLayar else []
        return HasilEvaluasi(
            status=StatusGestur.GERAK,
            labelHud="GERAK",
            daftarPerintah=perintah,
            rasioCubitKiri=0.70,
            rasioCubitKanan=0.80,
        )


class _HotkeyPalsu:
    def __init__(
        self,
        antreanEvent: list[list[AksiHotkey]] | None = None,
        *,
        catatan: list[str] | None = None,
    ) -> None:
        self._antrean = list(antreanEvent or [])
        self._catatan = catatan
        self.jumlahMulai = 0
        self.jumlahBerhenti = 0

    def mulai(self) -> None:
        self.jumlahMulai += 1

    def ambilSemuaEvent(self) -> list[AksiHotkey]:
        if self._antrean:
            return self._antrean.pop(0)
        return []

    def berhenti(self) -> None:
        self.jumlahBerhenti += 1
        if self._catatan is not None:
            self._catatan.append("hotkey.berhenti")


class _HudPalsu:
    def __init__(
        self,
        antreanAksi: list[str | None] | None = None,
        *,
        catatan: list[str] | None = None,
    ) -> None:
        self._antrean = list(antreanAksi or [])
        self._catatan = catatan
        self.jumlahToggle = 0
        self.jumlahTutup = 0
        self.jumlahTampilkan = 0
        self.tampil = True

    def toggleTampil(self) -> bool:
        self.jumlahToggle += 1
        self.tampil = not self.tampil
        return self.tampil

    def tampilkan(
        self,
        frameBgr: np.ndarray,
        dataTangan: DataTangan | None,
        hasil: HasilEvaluasi,
        fps: float,
    ) -> str | None:
        self.jumlahTampilkan += 1
        if self._antrean:
            return self._antrean.pop(0)
        return None

    def tutup(self) -> None:
        self.jumlahTutup += 1
        if self._catatan is not None:
            self._catatan.append("hud.tutup")


def test_gambar_overlay_kembalikan_ukuran_hud_valid():
    config = ConfigAplikasi()
    hud = TampilanHud(config, 1920, 1080)
    frameHitam = np.zeros((480, 640, 3), dtype=np.uint8)

    hasilKosong = _buatHasil(StatusGestur.TIDAK_ADA_TANGAN)
    overlayKosong = hud.gambarOverlay(frameHitam, None, hasilKosong, 28.4)

    assert overlayKosong.shape == (270, 360, 3)
    assert overlayKosong.dtype == np.uint8
    assert np.all(frameHitam == 0)
    assert np.any(overlayKosong > 0)

    dataTangan = _buatDataTanganContoh(jarakCubitKiri=0.35)
    overlaySiap = hud.gambarOverlay(frameHitam, dataTangan, _buatHasil(StatusGestur.SIAP_CUBIT), 29.0)
    overlayDiam = hud.gambarOverlay(frameHitam, dataTangan, _buatHasil(StatusGestur.DIAM), 29.0)
    overlayCubit = hud.gambarOverlay(
        frameHitam, dataTangan, _buatHasil(StatusGestur.CUBIT_KIRI_TAHAN), 29.0
    )
    overlayDrag = hud.gambarOverlay(frameHitam, dataTangan, _buatHasil(StatusGestur.DRAG), 29.0)

    assert overlayDiam.shape == (270, 360, 3)
    assert overlaySiap.shape == (270, 360, 3)
    assert overlayCubit.shape == (270, 360, 3)
    assert overlayDrag.shape == (270, 360, 3)
    assert np.all(frameHitam == 0)
    # pastikan warna indikator cubit dan status badge berbeda antar fase cubit
    assert not np.array_equal(overlaySiap, overlayCubit)
    assert not np.array_equal(overlayCubit, overlayDrag)

    hasilScrollNetral = HasilEvaluasi(
        status=StatusGestur.SCROLL,
        labelHud="SCROLL",
        daftarPerintah=[],
        rasioCubitKiri=0.70,
        rasioCubitKanan=0.80,
        anchorScrollY=0.50,
        posisiScrollY=0.50,
    )
    hasilScrollBawah = HasilEvaluasi(
        status=StatusGestur.SCROLL,
        labelHud="SCROLL DOWN",
        daftarPerintah=[],
        rasioCubitKiri=0.70,
        rasioCubitKanan=0.80,
        anchorScrollY=0.50,
        posisiScrollY=0.65,
    )
    overlayScrollNetral = hud.gambarOverlay(frameHitam, dataTangan, hasilScrollNetral, 29.0)
    overlayScrollBawah = hud.gambarOverlay(frameHitam, dataTangan, hasilScrollBawah, 29.0)
    assert overlayScrollBawah.shape == (270, 360, 3)
    assert np.all(frameHitam == 0)
    assert not np.array_equal(overlayScrollNetral, overlayScrollBawah)

    hasilProgresPause = HasilEvaluasi(
        status=StatusGestur.DIAM,
        labelHud="DIAM",
        daftarPerintah=[],
        rasioCubitKiri=0.70,
        rasioCubitKanan=0.80,
        progresPause=0.5,
    )
    overlayProgresPause = hud.gambarOverlay(frameHitam, dataTangan, hasilProgresPause, 29.0)
    assert overlayProgresPause.shape == (270, 360, 3)
    assert not np.array_equal(overlayDiam, overlayProgresPause)

    hasilPauseDasar = _buatHasil(StatusGestur.PAUSE)
    hasilProgresResume = HasilEvaluasi(
        status=StatusGestur.PAUSE,
        labelHud="PAUSE",
        daftarPerintah=[],
        rasioCubitKiri=0.70,
        rasioCubitKanan=0.80,
        progresPause=0.5,
    )
    overlayPauseDasar = hud.gambarOverlay(frameHitam, dataTangan, hasilPauseDasar, 29.0)
    overlayProgresResume = hud.gambarOverlay(frameHitam, dataTangan, hasilProgresResume, 29.0)
    assert overlayProgresResume.shape == (270, 360, 3)
    assert not np.array_equal(overlayPauseDasar, overlayProgresResume)

    # badge label panjang pada HUD sempit dan indikator UIPI terblokir harus merender tanpa error
    hudSempit = TampilanHud(ConfigAplikasi(lebarHud=220, tinggiHud=180), 1920, 1080)
    hasilScrollPanjang = HasilEvaluasi(
        status=StatusGestur.SCROLL,
        labelHud="SCROLL DOWN",
        daftarPerintah=[],
        rasioCubitKiri=0.70,
        rasioCubitKanan=0.80,
        anchorScrollY=0.50,
        posisiScrollY=0.65,
    )
    overlayNormal = hudSempit.gambarOverlay(frameHitam, dataTangan, hasilScrollPanjang, 30.0)
    hudSempit.aturInputTerblokir(True)
    overlayTerblokir = hudSempit.gambarOverlay(frameHitam, dataTangan, hasilScrollPanjang, 30.0)
    assert overlayNormal.shape == (180, 220, 3)
    assert overlayTerblokir.shape == (180, 220, 3)
    assert not np.array_equal(overlayNormal, overlayTerblokir)


def test_tampilan_hud_lifecycle_sembunyi_dan_tombol_jendela(monkeypatch: pytest.MonkeyPatch):
    panggilan: list[tuple[str, tuple[object, ...]]] = []
    tombolAntrean = [ord("h"), ord("q"), -1]
    visibleNilai = [1.0, 1.0, 0.0]

    monkeypatch.setattr(modulHud.cv2, "namedWindow", lambda nama, flag: panggilan.append(("namedWindow", (nama, flag))))
    monkeypatch.setattr(modulHud.cv2, "resizeWindow", lambda nama, w, h: panggilan.append(("resizeWindow", (nama, w, h))))
    monkeypatch.setattr(
        modulHud.cv2,
        "setWindowProperty",
        lambda nama, prop, val: panggilan.append(("setWindowProperty", (nama, prop, val))),
    )
    monkeypatch.setattr(modulHud.cv2, "moveWindow", lambda nama, x, y: panggilan.append(("moveWindow", (nama, x, y))))
    monkeypatch.setattr(modulHud.cv2, "imshow", lambda nama, img: panggilan.append(("imshow", (nama, img.shape))))
    monkeypatch.setattr(modulHud.cv2, "waitKey", lambda delay: tombolAntrean.pop(0) if tombolAntrean else -1)
    monkeypatch.setattr(
        modulHud.cv2,
        "getWindowProperty",
        lambda nama, prop: visibleNilai.pop(0) if visibleNilai else 1.0,
    )
    monkeypatch.setattr(modulHud.cv2, "destroyWindow", lambda nama: panggilan.append(("destroyWindow", (nama,))))

    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    hasil = _buatHasil(StatusGestur.GERAK)

    class _OverlayMiniPalsu:
        def __init__(self) -> None:
            self.daftarPerbarui: list[tuple[str, bool]] = []
            self.jumlahSembunyikan = 0
            self.jumlahTutup = 0

        def perbarui(self, hasilEval: HasilEvaluasi, *, inputTerblokir: bool = False) -> None:
            self.daftarPerbarui.append((hasilEval.labelHud, inputTerblokir))

        def sembunyikan(self) -> None:
            self.jumlahSembunyikan += 1

        def tutup(self) -> None:
            self.jumlahTutup += 1

    statusMinimize = [False]
    monkeypatch.setattr(modulHud, "_apakahJendelaDiminimize", lambda _nama: statusMinimize[0])

    # saat tampilHudAwal=False, tampilkan tidak membuka jendela OpenCV tapi memperbarui mini status
    overlayTersembunyi = _OverlayMiniPalsu()
    hudTersembunyi = TampilanHud(
        ConfigAplikasi(tampilHudAwal=False),
        1920,
        1080,
        overlayMini=overlayTersembunyi,
    )
    hudTersembunyi.aturInputTerblokir(True)
    assert hudTersembunyi.tampilkan(frame, None, hasil, 24.0) is None
    assert panggilan == []
    assert overlayTersembunyi.daftarPerbarui == [("GERAK", True)]

    overlayAktif = _OverlayMiniPalsu()
    hud = TampilanHud(ConfigAplikasi(tampilHudAwal=True), 1920, 1080, overlayMini=overlayAktif)
    assert hud.tampilkan(frame, None, hasil, 25.0) == "hide"
    assert ("resizeWindow", ("Air Mouse HUD", 360, 270)) in panggilan
    assert ("moveWindow", ("Air Mouse HUD", 1920 - 360 - 24, 1080 - 270 - 72)) in panggilan
    assert overlayAktif.jumlahSembunyikan == 1

    assert hud.toggleTampil() is False
    assert any(nama == "destroyWindow" for nama, _ in panggilan)
    assert hud.tampilkan(frame, None, hasil, 25.0) is None
    assert overlayAktif.daftarPerbarui == [("GERAK", False)]

    assert hud.toggleTampil() is True
    assert overlayAktif.jumlahSembunyikan == 2
    assert hud.tampilkan(frame, None, hasil, 25.0) == "quit"
    assert hud.tampilkan(frame, None, hasil, 25.0) == "quit"

    # saat jendela OpenCV diminimize, tampilkan otomatis mengembalikan hide
    statusMinimize[0] = True
    assert hud.tampilkan(frame, None, hasil, 25.0) == "hide"

    hud.tutup()
    assert overlayAktif.jumlahTutup == 1


def test_parse_argumen_cli():
    argsDefault = parseArgumenCli([])
    assert argsDefault.config == Path("config.json")
    assert argsDefault.kamera is None
    assert argsDefault.tanpa_hud is False

    argsKustom = parseArgumenCli(["--config", "custom.json", "--kamera", "1", "--tanpa-hud"])
    assert argsKustom.config == Path("custom.json")
    assert argsKustom.kamera == 1
    assert argsKustom.tanpa_hud is True


def test_main_cleanup_safety_release_saat_exception():
    urutanCleanup: list[str] = []
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    komponen = {
        "mouse": _MousePalsu(catatan=urutanCleanup),
        "kamera": _KameraPalsu(
            [(frame, 1)],
            errorBerhenti=RuntimeError("gagal tutup kamera"),
            catatan=urutanCleanup,
        ),
        "pelacak": _PelacakPalsu(errorFrame=RuntimeError("inferensi gagal"), catatan=urutanCleanup),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(),
        "hotkey": _HotkeyPalsu(catatan=urutanCleanup),
        "hud": _HudPalsu(catatan=urutanCleanup),
    }
    komponen["mouse"].sedangDrag = True

    with pytest.raises(RuntimeError, match="inferensi gagal"):
        jalankanAplikasi([], pabrikKomponen=lambda cfg: komponen)

    assert komponen["mouse"].jumlahLepasSemua == 1
    assert komponen["kamera"].jumlahBerhenti == 1
    assert komponen["hotkey"].jumlahBerhenti == 1
    assert komponen["pelacak"].jumlahTutup == 1
    assert komponen["hud"].jumlahTutup == 1
    assert urutanCleanup[0] == "mouse.lepasSemuaTombol"


def test_main_hotkey_pause_dan_keluar():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    komponen = {
        "mouse": _MousePalsu(),
        "kamera": _KameraPalsu([(frame, 1)]),
        "pelacak": _PelacakPalsu([None]),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(),
        "hotkey": _HotkeyPalsu([[AksiHotkey.TOGGLE_PAUSE], [AksiHotkey.KELUAR]]),
        "hud": _HudPalsu(),
    }

    kodeKeluar = jalankanAplikasi([], pabrikKomponen=lambda cfg: komponen)

    assert kodeKeluar == 0
    assert komponen["mesin"].jumlahTogglePause == 1
    assert komponen["filterHalus"].jumlahReset == 1
    assert komponen["mouse"].daftarEksekusi[0] == [LepasDrag()]
    assert komponen["mouse"].jumlahLepasSemua == 1
    assert komponen["kamera"].jumlahBerhenti == 1
    assert komponen["hotkey"].jumlahBerhenti == 1
    assert komponen["pelacak"].jumlahTutup == 1
    assert komponen["hud"].jumlahTutup == 1


def test_main_override_cli_reset_filter_dan_hud_aksi():
    frame1 = np.zeros((480, 640, 3), dtype=np.uint8)
    frame2 = np.zeros((480, 640, 3), dtype=np.uint8)
    frame3 = np.zeros((480, 640, 3), dtype=np.uint8)
    dataTangan = _buatDataTanganContoh()
    configDiterima: list[ConfigAplikasi] = []

    komponen = {
        "mouse": _MousePalsu(),
        "kamera": _KameraPalsu([(frame1, 1), (frame2, 2), (frame3, 3)]),
        "pelacak": _PelacakPalsu([None, dataTangan, dataTangan]),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(),
        "hotkey": _HotkeyPalsu([[], [AksiHotkey.TOGGLE_HUD], []]),
        "hud": _HudPalsu([None, "hide", "quit"]),
    }

    def pabrik(cfg: ConfigAplikasi):
        configDiterima.append(cfg)
        return komponen

    kodeKeluar = jalankanAplikasi(["--kamera", "2", "--tanpa-hud"], pabrikKomponen=pabrik)

    assert kodeKeluar == 0
    assert configDiterima[0].indexKamera == 2
    assert configDiterima[0].tampilHudAwal is False
    assert komponen["filterHalus"].jumlahReset == 1
    assert komponen["filterHalus"].jumlahSaring == 2
    assert komponen["hud"].jumlahToggle == 2


def test_main_kamera_putus_saat_drag_lepas_tombol_dan_cleanup(capsys: pytest.CaptureFixture[str]):
    urutanCleanup: list[str] = []
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    dataTangan = _buatDataTanganContoh()
    komponen = {
        "mouse": _MousePalsu(catatan=urutanCleanup),
        "kamera": _KameraPalsu(
            [(frame, 1)],
            putusSetelahHabis=True,
            errorRuntimeSaatPutus=ErrorKamera("Koneksi kamera terputus di tengah sesi"),
            maksPanggilanSetelahPutus=5,
            catatan=urutanCleanup,
        ),
        "pelacak": _PelacakPalsu([dataTangan], catatan=urutanCleanup),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(
            [
                HasilEvaluasi(
                    status=StatusGestur.DRAG,
                    labelHud="DRAG",
                    daftarPerintah=[MulaiDrag()],
                    rasioCubitKiri=0.1,
                    rasioCubitKanan=0.8,
                )
            ]
        ),
        "hotkey": _HotkeyPalsu(catatan=urutanCleanup),
        "hud": _HudPalsu(catatan=urutanCleanup),
    }

    kodeKeluar = jalankanAplikasi([], pabrikKomponen=lambda cfg: komponen)
    stderrOutput = capsys.readouterr().err

    assert kodeKeluar == 1
    assert komponen["mouse"].sedangDrag is False
    assert komponen["mouse"].jumlahLepasSemua >= 1
    assert urutanCleanup[0] == "mouse.lepasSemuaTombol"
    assert komponen["kamera"].jumlahBerhenti == 1
    assert komponen["hotkey"].jumlahBerhenti == 1
    assert komponen["pelacak"].jumlahTutup == 1
    assert komponen["hud"].jumlahTutup == 1
    assert "Koneksi kamera terputus di tengah sesi" in stderrOutput


def test_main_startup_error_dan_keyboard_interrupt(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
):
    fileRusak = tmp_path / "rusak.json"
    fileRusak.write_text("{json rusak", encoding="utf-8")
    assert jalankanAplikasi(["--config", str(fileRusak)]) == 1

    komponenErrorKamera = {
        "mouse": _MousePalsu(),
        "kamera": _KameraPalsu(errorMulai=ErrorKamera("kamera tidak ditemukan")),
        "pelacak": _PelacakPalsu(),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(),
        "hotkey": _HotkeyPalsu(),
        "hud": _HudPalsu(),
    }
    assert jalankanAplikasi([], pabrikKomponen=lambda cfg: komponenErrorKamera) == 1
    assert komponenErrorKamera["mouse"].jumlahLepasSemua == 1
    assert komponenErrorKamera["pelacak"].jumlahTutup == 1

    def pabrikModelKorup(cfg: ConfigAplikasi):
        raise RuntimeError("model hand_landmarker.task korup")

    assert jalankanAplikasi([], pabrikKomponen=pabrikModelKorup) == 1
    assert "Gagal memulai Air Mouse: model hand_landmarker.task korup" in capsys.readouterr().err

    komponenInterruptStartup = {
        "mouse": _MousePalsu(),
        "kamera": _KameraPalsu(errorMulai=KeyboardInterrupt()),
        "pelacak": _PelacakPalsu(),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(),
        "hotkey": _HotkeyPalsu(),
        "hud": _HudPalsu(),
    }
    assert jalankanAplikasi([], pabrikKomponen=lambda cfg: komponenInterruptStartup) == 0
    assert komponenInterruptStartup["mouse"].jumlahLepasSemua == 1
    assert komponenInterruptStartup["kamera"].jumlahBerhenti == 1
    assert komponenInterruptStartup["hotkey"].jumlahBerhenti == 1
    assert komponenInterruptStartup["pelacak"].jumlahTutup == 1
    assert komponenInterruptStartup["hud"].jumlahTutup == 1

    komponenInterrupt = {
        "mouse": _MousePalsu(),
        "kamera": _KameraPalsu([(np.zeros((480, 640, 3), dtype=np.uint8), 1)]),
        "pelacak": _PelacakPalsu(errorFrame=KeyboardInterrupt()),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(),
        "hotkey": _HotkeyPalsu(),
        "hud": _HudPalsu(),
    }
    assert jalankanAplikasi([], pabrikKomponen=lambda cfg: komponenInterrupt) == 0
    assert komponenInterrupt["mouse"].jumlahLepasSemua == 1
    assert komponenInterrupt["kamera"].jumlahBerhenti == 1
    assert komponenInterrupt["hotkey"].jumlahBerhenti == 1
    assert komponenInterrupt["pelacak"].jumlahTutup == 1
    assert komponenInterrupt["hud"].jumlahTutup == 1


def test_main_reset_filter_saat_keluar_scroll_dan_teruskan_status_uipi():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    dataTangan = _buatDataTanganContoh()

    class _MouseUipi(_MousePalsu):
        def __init__(self) -> None:
            super().__init__()
            self.inputTerblokir = True

    class _HudUipi(_HudPalsu):
        def __init__(self) -> None:
            super().__init__([None, "quit"])
            self.statusTerblokir: list[bool] = []

        def aturInputTerblokir(self, terblokir: bool) -> None:
            self.statusTerblokir.append(terblokir)

    hudUipi = _HudUipi()
    komponen = {
        "mouse": _MouseUipi(),
        "kamera": _KameraPalsu([(frame, 1), (frame, 2)]),
        "pelacak": _PelacakPalsu([dataTangan, dataTangan]),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(
            [
                HasilEvaluasi(
                    status=StatusGestur.SCROLL,
                    labelHud="SCROLL",
                    daftarPerintah=[],
                    rasioCubitKiri=0.7,
                    rasioCubitKanan=0.8,
                ),
                HasilEvaluasi(
                    status=StatusGestur.GERAK,
                    labelHud="GERAK",
                    daftarPerintah=[PindahKursor(100, 100)],
                    rasioCubitKiri=0.7,
                    rasioCubitKanan=0.8,
                ),
            ]
        ),
        "hotkey": _HotkeyPalsu([[], []]),
        "hud": hudUipi,
    }

    assert jalankanAplikasi([], pabrikKomponen=lambda cfg: komponen) == 0
    assert komponen["filterHalus"].jumlahReset == 2
    assert hudUipi.statusTerblokir == [True, True]


def test_main_loop_memakai_tunggu_frame_baru_bila_tersedia():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    dataTangan = _buatDataTanganContoh()

    class _KameraCondition(_KameraPalsu):
        def __init__(self) -> None:
            super().__init__([(frame, 1), (frame, 2)])
            self.daftarTunggu: list[int] = []

        def tungguFrameBaru(self, nomorSebelumnya: int, _timeoutDetik: float = 0.015):
            self.daftarTunggu.append(nomorSebelumnya)
            return self.ambilFrameTerbaru()

    kameraCond = _KameraCondition()
    komponen = {
        "mouse": _MousePalsu(),
        "kamera": kameraCond,
        "pelacak": _PelacakPalsu([dataTangan, dataTangan]),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(),
        "hotkey": _HotkeyPalsu([[], []]),
        "hud": _HudPalsu([None, "quit"]),
    }

    assert jalankanAplikasi([], pabrikKomponen=lambda cfg: komponen) == 0
    assert kameraCond.daftarTunggu == [0, 1]


def test_main_berhenti_rapi_saat_diminta_berhenti_oleh_toggle():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    dataTangan = _buatDataTanganContoh()

    class _PengendaliBerhenti:
        def __init__(self) -> None:
            self._jumlahCek = 0

        def dimintaBerhenti(self) -> bool:
            self._jumlahCek += 1
            # berhenti tepat setelah frame pertama selesai diproses dan drag aktif
            return self._jumlahCek >= 3

    komponen = {
        "mouse": _MousePalsu(),
        "kamera": _KameraPalsu([(frame, 1)]),
        "pelacak": _PelacakPalsu([dataTangan]),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(
            [
                HasilEvaluasi(
                    status=StatusGestur.DRAG,
                    labelHud="DRAG",
                    daftarPerintah=[MulaiDrag()],
                    rasioCubitKiri=0.1,
                    rasioCubitKanan=0.8,
                )
            ]
        ),
        "hotkey": _HotkeyPalsu([[]]),
        "hud": _HudPalsu([None, None]),
    }

    kode = jalankanAplikasi(
        ["--tanpa-hud"],
        pabrikKomponen=lambda cfg: komponen,
        pengendaliInstance=_PengendaliBerhenti(),
    )
    assert kode == 0
    assert komponen["mouse"].sedangDrag is False
    assert komponen["mouse"].jumlahLepasSemua == 1
    assert komponen["kamera"].jumlahBerhenti == 1
    assert komponen["hud"].jumlahTutup == 1


def test_main_adaptive_idle_throttling_tanpa_tangan_dan_pause(monkeypatch: pytest.MonkeyPatch):
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    dataTangan = _buatDataTanganContoh()

    # garis waktu deterministik (ms):
    # frame 1..2: 0..20ms tanpa tangan -> langsung masuk timer idle (0ms)
    # frame 3..5: 1510, 1530, 1560 -> melewati jedaMasukIdleMs(1500), 1530 & 1560 di-throttle (<85ms dari 1510)
    # frame 6: 1600 -> evaluasi lagi (>=85ms), muncul tangan -> keluar idle
    # frame 7..9: 1620, 1640, 1660 -> status PAUSE progres=0, 1640 & 1660 di-throttle
    # frame 10: 1680 + hotkey TOGGLE_PAUSE -> frame 11 (1695) wajib dievaluasi penuh (tanpa tunggu 85ms)
    waktuNsAntrean = [
        0, 0,
        20_000_000, 20_000_000,
        1_510_000_000, 1_510_000_000,
        1_530_000_000, 1_530_000_000,
        1_560_000_000, 1_560_000_000,
        1_600_000_000, 1_600_000_000,
        1_620_000_000, 1_620_000_000,
        1_640_000_000, 1_640_000_000,
        1_660_000_000, 1_660_000_000,
        1_680_000_000, 1_680_000_000,
        1_695_000_000, 1_695_000_000,
    ]
    monkeypatch.setattr(
        "air_mouse.main.time.monotonic_ns",
        lambda: waktuNsAntrean.pop(0) if waktuNsAntrean else 2_000_000_000,
    )

    daftarFrame = [(frame, idx) for idx in range(1, 12)]
    hasilMesin = [
        _buatHasil(StatusGestur.TIDAK_ADA_TANGAN),  # frame 1 (0ms)
        _buatHasil(StatusGestur.TIDAK_ADA_TANGAN),  # frame 2 (20ms)
        _buatHasil(StatusGestur.TIDAK_ADA_TANGAN),  # frame 3 (1510ms) -> setelah ini 1530, 1560 di-skip
        _buatHasil(StatusGestur.GERAK),             # frame 6 (1600ms) -> tangan masuk
        _buatHasil(StatusGestur.PAUSE),             # frame 7 (1620ms) -> masuk pause
        _buatHasil(StatusGestur.GERAK),             # frame 10 (1680ms, di-toggle pause -> harus dievaluasi)
        _buatHasil(StatusGestur.GERAK),             # frame 11 (1695ms, tetap dievaluasi penuh)
    ]
    komponen = {
        "mouse": _MousePalsu(),
        "kamera": _KameraPalsu(daftarFrame),
        "pelacak": _PelacakPalsu([None, None, None, dataTangan, None, dataTangan, dataTangan]),
        "filterHalus": _FilterPalsu(),
        "mesin": _MesinPalsu(hasilMesin),
        "hotkey": _HotkeyPalsu(
            [[], [], [], [], [], [], [], [], [], [AksiHotkey.TOGGLE_PAUSE], []]
        ),
        "hud": _HudPalsu([None] * 10 + ["quit"]),
    }

    assert jalankanAplikasi(["--tanpa-hud"], pabrikKomponen=lambda cfg: komponen) == 0
    # dari 11 frame, 4 frame idle (1530, 1560, 1640, 1660) di-throttle -> 7 inferensi, tetapi semua 11 HUD tetap dirender
    assert komponen["pelacak"].jumlahProses == 7
    assert komponen["mesin"].jumlahEvaluasi == 7
    assert komponen["hud"].jumlahTampilkan == 11


def test_hud_cache_hwnd_minimize(monkeypatch: pytest.MonkeyPatch):
    panggilanFind: list[str] = []
    validasiWindow: list[int] = [1, 1, 1]
    nilaiIconic: list[int] = [0, 1, 1]

    class _User32Fake:
        def FindWindowW(self, _cls, nama: str) -> int:
            panggilanFind.append(nama)
            return 888

        def IsWindow(self, _hwnd: int) -> int:
            return validasiWindow.pop(0) if validasiWindow else 1

        def IsIconic(self, _hwnd: int) -> int:
            return nilaiIconic.pop(0) if nilaiIconic else 0

    modulHud._hapusCacheHwndJendela("Air Mouse HUD Test")
    monkeypatch.setattr(modulHud, "_FIND_WINDOW_USER32", _User32Fake())

    assert modulHud._apakahJendelaDiminimize("Air Mouse HUD Test") is False
    assert modulHud._apakahJendelaDiminimize("Air Mouse HUD Test") is True
    assert len(panggilanFind) == 1

    # setelah cache dihapus, FindWindowW dipanggil lagi
    modulHud._hapusCacheHwndJendela("Air Mouse HUD Test")
    assert modulHud._apakahJendelaDiminimize("Air Mouse HUD Test") is True
    assert len(panggilanFind) == 2
    modulHud._hapusCacheHwndJendela("Air Mouse HUD Test")
