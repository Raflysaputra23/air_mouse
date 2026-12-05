import ast
from pathlib import Path
import threading
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from air_mouse.kamera import ErrorKamera, KameraThread
from air_mouse.mesin_gestur import DataTangan, StatusJari
import air_mouse.pelacak_tangan as modulPelacak
from air_mouse.pelacak_tangan import (
    URL_MODEL_RESMI,
    PelacakTangan,
    ekstrakDataTangan,
    hitungStatusJari,
    pastikanModelTersedia,
)


def _buatLandmarkTangan(
    *,
    telunjukLurus: bool = False,
    tengahLurus: bool = False,
    manisLurus: bool = False,
    kelingkingLurus: bool = False,
    jempolLurus: bool = True,
) -> list[tuple[float, float, float]]:
    titik = [(0.5, 0.8, 0.0)] * 21
    titik[0] = (0.50, 0.80, 0.0)
    titik[1] = (0.42, 0.72, 0.0)
    titik[2] = (0.36, 0.65, 0.0)
    titik[3] = (0.31, 0.58, 0.0) if jempolLurus else (0.38, 0.62, 0.0)
    titik[4] = (0.26, 0.52, 0.0) if jempolLurus else (0.48, 0.61, 0.0)

    titik[5] = (0.44, 0.58, 0.0)
    titik[6] = (0.44, 0.45, 0.0)
    titik[7] = (0.44, 0.35, 0.0)
    titik[8] = (0.44, 0.25 if telunjukLurus else 0.60, 0.0)

    titik[9] = (0.50, 0.56, 0.0)
    titik[10] = (0.50, 0.43, 0.0)
    titik[11] = (0.50, 0.33, 0.0)
    titik[12] = (0.50, 0.22 if tengahLurus else 0.59, 0.0)

    titik[13] = (0.56, 0.58, 0.0)
    titik[14] = (0.56, 0.46, 0.0)
    titik[15] = (0.56, 0.38, 0.0)
    titik[16] = (0.56, 0.28 if manisLurus else 0.61, 0.0)

    titik[17] = (0.62, 0.61, 0.0)
    titik[18] = (0.62, 0.50, 0.0)
    titik[19] = (0.62, 0.42, 0.0)
    titik[20] = (0.62, 0.33 if kelingkingLurus else 0.64, 0.0)
    return titik


class _FakeCapture:
    def __init__(
        self,
        *,
        terbuka: bool = True,
        daftarFrame: list[np.ndarray] | None = None,
        daftarRespons: list[tuple[bool, np.ndarray | None]] | None = None,
        putusIsOpenedSetelah: int | None = None,
        errorReadSetelah: tuple[int, Exception] | None = None,
    ) -> None:
        self._terbuka = terbuka
        self._daftarFrame = list(daftarFrame or [])
        self._daftarRespons = list(daftarRespons or [])
        self._putusIsOpenedSetelah = putusIsOpenedSetelah
        self._errorReadSetelah = errorReadSetelah
        self._indeks = 0
        self._jumlahRead = 0
        self.propertiDiatur: dict[int, float] = {}
        self.jumlahRelease = 0
        self._stopWait = threading.Event()

    def isOpened(self) -> bool:
        if self._putusIsOpenedSetelah is not None and self._jumlahRead >= self._putusIsOpenedSetelah:
            return False
        return self._terbuka

    def set(self, propId: int, nilai: float) -> bool:
        self.propertiDiatur[propId] = nilai
        return True

    def read(self):
        if not self.isOpened():
            return False, None
        self._jumlahRead += 1
        if self._errorReadSetelah is not None:
            batas, err = self._errorReadSetelah
            if self._jumlahRead >= batas:
                raise err
        if self._daftarRespons:
            return self._daftarRespons.pop(0)
        if self._indeks < len(self._daftarFrame):
            frame = self._daftarFrame[self._indeks]
            self._indeks += 1
            return True, frame
        self._stopWait.wait(0.01)
        return False, None

    def release(self) -> None:
        self.jumlahRelease += 1
        self._terbuka = False
        self._stopWait.set()


def test_kamera_gagal_buka_lempar_error_jelas():
    captureGagal = _FakeCapture(terbuka=False)
    kamera = KameraThread(indexKamera=2, bukaKameraFn=lambda idx: captureGagal)

    with pytest.raises(ErrorKamera, match="kamera"):
        kamera.mulai()

    assert kamera.sedangBerjalan is False
    assert captureGagal.jumlahRelease == 1


def test_kamera_thread_selalu_simpan_frame_terbaru():
    frame1 = np.zeros((4, 6, 3), dtype=np.uint8)
    frame1[:, 0] = 10
    frame2 = np.zeros((4, 6, 3), dtype=np.uint8)
    frame2[:, 0] = 20
    frame3 = np.zeros((4, 6, 3), dtype=np.uint8)
    frame3[:, 0] = 30

    fakeCap = _FakeCapture(terbuka=True, daftarFrame=[frame1, frame2, frame3])
    kamera = KameraThread(
        indexKamera=0,
        lebar=640,
        tinggi=480,
        targetFps=30,
        mirrorHorizontal=True,
        bukaKameraFn=lambda idx: fakeCap,
    )

    assert kamera.ambilFrameTerbaru() == (None, 0)
    kamera.mulai()
    try:
        assert kamera.sedangBerjalan is True
        batasWaktu = time.monotonic() + 2.0
        frameTerbaru = None
        nomorFrame = 0
        while time.monotonic() < batasWaktu:
            frameTerbaru, nomorFrame = kamera.ambilFrameTerbaru()
            if nomorFrame >= 3:
                break
            time.sleep(0.005)

        assert nomorFrame == 3
        assert frameTerbaru is not None
        # verifikasi frame sudah di-mirror horizontal (kolom kiri berpindah ke paling kanan)
        assert int(frameTerbaru[0, -1, 0]) == 30
        assert int(frameTerbaru[0, 0, 0]) == 0
        assert fakeCap.propertiDiatur[cv2.CAP_PROP_FOURCC] == cv2.VideoWriter_fourcc(*"MJPG")
        assert fakeCap.propertiDiatur[cv2.CAP_PROP_FRAME_WIDTH] == 640
        assert fakeCap.propertiDiatur[cv2.CAP_PROP_FRAME_HEIGHT] == 480
        assert fakeCap.propertiDiatur[cv2.CAP_PROP_FPS] == 30
        assert fakeCap.propertiDiatur[cv2.CAP_PROP_BUFFERSIZE] == 1
    finally:
        kamera.berhenti()

    assert kamera.sedangBerjalan is False
    assert fakeCap.jumlahRelease == 1
    kamera.berhenti()
    assert fakeCap.jumlahRelease == 1


def test_kamera_fourcc_mjpg_fallback_dan_ring_buffer_flip():
    daftarFrame = []
    for nilai in (11, 22, 33, 44, 55):
        f = np.zeros((4, 6, 3), dtype=np.uint8)
        f[:, 0] = nilai
        daftarFrame.append(f)

    class _CaptureTolakFourcc(_FakeCapture):
        def set(self, propId: int, nilai: float) -> bool:
            if propId == cv2.CAP_PROP_FOURCC:
                raise OSError("driver menolak fourcc")
            return super().set(propId, nilai)

    cap = _CaptureTolakFourcc(terbuka=True, daftarFrame=daftarFrame)
    kamera = KameraThread(
        indexKamera=0,
        mirrorHorizontal=True,
        bukaKameraFn=lambda _idx: cap,
    )
    kamera.mulai()
    try:
        batasWaktu = time.monotonic() + 2.0
        frameTerbaru = None
        nomorFrame = 0
        while time.monotonic() < batasWaktu:
            frameTerbaru, nomorFrame = kamera.ambilFrameTerbaru()
            if nomorFrame >= 5:
                break
            time.sleep(0.005)
        assert nomorFrame == 5
        assert frameTerbaru is not None
        assert int(frameTerbaru[0, -1, 0]) == 55
        assert int(frameTerbaru[0, 0, 0]) == 0
    finally:
        kamera.berhenti()


def test_kamera_fallback_backend_saat_dshow_gagal(monkeypatch):
    panggilanBackend: list[tuple[int, int | None]] = []
    frameAsimetris = np.zeros((2, 4, 3), dtype=np.uint8)
    frameAsimetris[:, 0] = 77
    capDshowGagal = _FakeCapture(terbuka=False)
    capDefaultSukses = _FakeCapture(terbuka=True, daftarFrame=[frameAsimetris])

    def fakeVideoCapture(index: int, backend: int | None = None):
        panggilanBackend.append((index, backend))
        if backend == cv2.CAP_DSHOW:
            return capDshowGagal
        return capDefaultSukses

    monkeypatch.setattr(cv2, "VideoCapture", fakeVideoCapture)

    kamera = KameraThread(indexKamera=1, mirrorHorizontal=False)
    kamera.mulai()
    try:
        assert panggilanBackend == [(1, cv2.CAP_DSHOW), (1, None)]
        assert capDshowGagal.jumlahRelease == 1
        assert kamera.sedangBerjalan is True
        batasWaktu = time.monotonic() + 2.0
        frameTerbaru = None
        nomorFrame = 0
        while time.monotonic() < batasWaktu:
            frameTerbaru, nomorFrame = kamera.ambilFrameTerbaru()
            if nomorFrame >= 1:
                break
            time.sleep(0.005)
        assert nomorFrame == 1
        assert frameTerbaru is not None
        assert int(frameTerbaru[0, 0, 0]) == 77
        assert int(frameTerbaru[0, -1, 0]) == 0
    finally:
        kamera.berhenti()

    assert capDefaultSukses.jumlahRelease == 1


def test_kamera_thread_tunggu_frame_baru_dan_stop_instan():
    frameSatu = np.full((4, 4, 3), 55, dtype=np.uint8)
    izinkanFrame = threading.Event()
    stopEvent = threading.Event()

    class _CaptureTerkendali:
        def __init__(self) -> None:
            self._sudahKirim = False

        def isOpened(self) -> bool:
            return not stopEvent.is_set()

        def set(self, _prop: int, _nilai: float) -> bool:
            return True

        def read(self):
            if not self._sudahKirim:
                izinkanFrame.wait(timeout=1.5)
                if stopEvent.is_set():
                    return False, None
                self._sudahKirim = True
                return True, frameSatu
            stopEvent.wait(timeout=1.5)
            return False, None

        def release(self) -> None:
            stopEvent.set()
            izinkanFrame.set()

    kamera = KameraThread(
        indexKamera=0,
        mirrorHorizontal=False,
        bukaKameraFn=lambda _idx: _CaptureTerkendali(),
    )
    kamera.mulai()
    try:
        timerFrame = threading.Timer(0.03, izinkanFrame.set)
        timerFrame.start()
        mulaiTunggu = time.monotonic()
        frameHasil, nomor = kamera.tungguFrameBaru(0, timeoutDetik=1.5)
        durasiTunggu = time.monotonic() - mulaiTunggu
        timerFrame.join(timeout=1.0)
        assert nomor == 1
        assert frameHasil is not None
        assert durasiTunggu < 0.5

        # berhenti di tengah tunggu harus membangunkan pemanggil seketika
        timerStop = threading.Timer(0.03, kamera.berhenti)
        timerStop.start()
        mulaiStop = time.monotonic()
        _, nomorAkhir = kamera.tungguFrameBaru(1, timeoutDetik=1.5)
        durasiStop = time.monotonic() - mulaiStop
        timerStop.join(timeout=1.0)
        assert nomorAkhir == 1
        assert durasiStop < 0.5
    finally:
        kamera.berhenti()


def test_kamera_putus_setelah_gagal_baca_berturut():
    with pytest.raises(ValueError, match="batasGagalBaca"):
        KameraThread(batasGagalBaca=0)

    frameValid = np.zeros((4, 6, 3), dtype=np.uint8)
    capPertama = _FakeCapture(
        terbuka=True,
        daftarRespons=[
            (False, None),
            (False, None),
            (True, frameValid),
            (False, None),
            (False, None),
            (False, None),
        ],
    )
    capKedua = _FakeCapture(terbuka=True, daftarFrame=[frameValid])
    daftarCapture = [capPertama, capKedua]
    kamera = KameraThread(
        indexKamera=0,
        mirrorHorizontal=False,
        bukaKameraFn=lambda idx: daftarCapture.pop(0),
        batasGagalBaca=3,
    )

    kamera.mulai()
    try:
        batasWaktu = time.monotonic() + 2.0
        while kamera.sedangBerjalan and time.monotonic() < batasWaktu:
            time.sleep(0.005)

        assert kamera.sedangBerjalan is False
        assert isinstance(kamera.errorRuntime, ErrorKamera)
        assert "terputus" in str(kamera.errorRuntime).lower()
        assert kamera.ambilFrameTerbaru()[1] == 1
        assert capPertama.jumlahRelease == 1
    finally:
        kamera.berhenti()

    assert capPertama.jumlahRelease == 1

    # pemanggilan mulai() ulang harus mereset errorRuntime
    kamera.mulai()
    try:
        assert kamera.errorRuntime is None
        assert kamera.sedangBerjalan is True
    finally:
        kamera.berhenti()


def test_kamera_putus_saat_is_opened_false_dan_read_exception():
    frameValid = np.zeros((4, 6, 3), dtype=np.uint8)

    capTutup = _FakeCapture(
        terbuka=True,
        daftarFrame=[frameValid],
        putusIsOpenedSetelah=1,
    )
    kameraTutup = KameraThread(
        indexKamera=0,
        mirrorHorizontal=False,
        bukaKameraFn=lambda idx: capTutup,
    )
    kameraTutup.mulai()
    try:
        batasWaktu = time.monotonic() + 2.0
        while kameraTutup.sedangBerjalan and time.monotonic() < batasWaktu:
            time.sleep(0.005)
        assert kameraTutup.sedangBerjalan is False
        assert isinstance(kameraTutup.errorRuntime, ErrorKamera)
        assert capTutup.jumlahRelease == 1
    finally:
        kameraTutup.berhenti()

    capError = _FakeCapture(
        terbuka=True,
        errorReadSetelah=(1, OSError("perangkat usb tercabut")),
    )
    kameraError = KameraThread(
        indexKamera=0,
        mirrorHorizontal=False,
        bukaKameraFn=lambda idx: capError,
    )
    kameraError.mulai()
    try:
        batasWaktu = time.monotonic() + 2.0
        while kameraError.sedangBerjalan and time.monotonic() < batasWaktu:
            time.sleep(0.005)
        assert kameraError.sedangBerjalan is False
        assert isinstance(kameraError.errorRuntime, ErrorKamera)
        assert capError.jumlahRelease == 1
    finally:
        kameraError.berhenti()


def test_hitung_status_jari_lurus_dan_terlipat():
    landmarkTelunjuk = _buatLandmarkTangan(telunjukLurus=True)
    assert hitungStatusJari(landmarkTelunjuk) == StatusJari(
        telunjukLurus=True,
        tengahLurus=False,
        manisLurus=False,
        kelingkingLurus=False,
    )

    landmarkScroll = _buatLandmarkTangan(telunjukLurus=True, tengahLurus=True)
    assert hitungStatusJari(landmarkScroll) == StatusJari(
        telunjukLurus=True,
        tengahLurus=True,
        manisLurus=False,
        kelingkingLurus=False,
    )

    landmarkTelapakTerbuka = _buatLandmarkTangan(
        telunjukLurus=True,
        tengahLurus=True,
        manisLurus=True,
        kelingkingLurus=True,
        jempolLurus=True,
    )
    assert hitungStatusJari(landmarkTelapakTerbuka) == StatusJari(
        telunjukLurus=True,
        tengahLurus=True,
        manisLurus=True,
        kelingkingLurus=True,
        jempolLurus=True,
        telapakTerangkat=True,
    )

    landmarkEmpatTanpaJempol = _buatLandmarkTangan(
        telunjukLurus=True,
        tengahLurus=True,
        manisLurus=True,
        kelingkingLurus=True,
        jempolLurus=False,
    )
    assert hitungStatusJari(landmarkEmpatTanpaJempol) == StatusJari(
        telunjukLurus=True,
        tengahLurus=True,
        manisLurus=True,
        kelingkingLurus=True,
        jempolLurus=False,
    )

    landmarkKepal = _buatLandmarkTangan(jempolLurus=False)
    assert hitungStatusJari(landmarkKepal) == StatusJari(
        telunjukLurus=False,
        tengahLurus=False,
        manisLurus=False,
        kelingkingLurus=False,
        jempolLurus=False,
        menggenggam=True,
    )

    landmarkPipBerimpit = list(landmarkTelunjuk)
    landmarkPipBerimpit[6] = landmarkPipBerimpit[0]
    landmarkPipBerimpit[10] = (float("nan"), 0.5, 0.0)
    statusAman = hitungStatusJari(landmarkPipBerimpit)
    assert statusAman.telunjukLurus is False
    assert statusAman.tengahLurus is False


def test_telapak_lemes_kebawah_miring_dan_melengkung_tidak_terangkat():
    landmarkTerbuka = _buatLandmarkTangan(
        telunjukLurus=True,
        tengahLurus=True,
        manisLurus=True,
        kelingkingLurus=True,
        jempolLurus=True,
    )
    assert hitungStatusJari(landmarkTerbuka).telapakTerangkat is True

    # tangan menggantung ke bawah (cermin vertikal) wajib ditolak
    landmarkKebawah = [(x, 1.0 - y, z) for x, y, z in landmarkTerbuka]
    assert hitungStatusJari(landmarkKebawah).telapakTerangkat is False

    # tangan miring horizontal 90 derajat di sekitar pergelangan wajib ditolak
    px, py, _ = landmarkTerbuka[0]
    landmarkMiring = [(px + (y - py), py - (x - px), z) for x, y, z in landmarkTerbuka]
    assert hitungStatusJari(landmarkMiring).telapakTerangkat is False

    # pergelangan di bawah namun jari lemes/menunduk ke depan wajib ditolak
    landmarkMenunduk = list(landmarkTerbuka)
    landmarkMenunduk[7] = (0.44, 0.44, 0.0)
    landmarkMenunduk[8] = (0.44, 0.52, 0.0)
    assert hitungStatusJari(landmarkMenunduk).telapakTerangkat is False

    # jempol turun atau datar ke bawah wajib ditolak meski 4 jari lain ke atas
    landmarkJempolTurun = list(landmarkTerbuka)
    landmarkJempolTurun[3] = (0.31, 0.65, 0.0)
    landmarkJempolTurun[4] = (0.26, 0.68, 0.0)
    assert hitungStatusJari(landmarkJempolTurun).telapakTerangkat is False


def test_deteksi_menggenggam_penuh_vs_cubit_klik_kiri_miring_depan():
    # kepalan penuh dengan jempol melintang di depan jari tengah
    landmarkKepalDepan = _buatLandmarkTangan(jempolLurus=False)
    landmarkKepalDepan[4] = (0.50, 0.48, 0.0)
    assert hitungStatusJari(landmarkKepalDepan).menggenggam is True

    # kepalan penuh dengan jempol berada di samping telapak
    landmarkKepalSamping = _buatLandmarkTangan(jempolLurus=False)
    landmarkKepalSamping[4] = (0.38, 0.57, 0.0)
    assert hitungStatusJari(landmarkKepalSamping).menggenggam is True

    # postur cubit klik kiri di depan telapak (tengah-kelingking terlipat, telunjuk & jempol menjulur)
    landmarkCubit = _buatLandmarkTangan(jempolLurus=True)
    landmarkCubit[6] = (0.43, 0.44, 0.0)
    landmarkCubit[7] = (0.40, 0.46, 0.0)
    landmarkCubit[8] = (0.37, 0.49, 0.0)
    landmarkCubit[4] = (0.36, 0.50, 0.0)
    assert hitungStatusJari(landmarkCubit).menggenggam is False


def test_hitung_status_jari_tolak_jari_hampir_menggenggam():
    landmarkSetengahKepal = _buatLandmarkTangan(telunjukLurus=True)
    # tekuk sendi PIP->DIP->TIP sehingga sudut PIP menekuk > 60 derajat
    landmarkSetengahKepal[5] = (0.44, 0.58, 0.0)
    landmarkSetengahKepal[6] = (0.44, 0.44, 0.0)
    landmarkSetengahKepal[7] = (0.55, 0.48, 0.0)
    landmarkSetengahKepal[8] = (0.60, 0.56, 0.0)
    statusSetengah = hitungStatusJari(landmarkSetengahKepal)
    assert statusSetengah.telunjukLurus is False


def test_ekstrak_data_tangan_guard_skala_kecil():
    landmarkBerimpit = _buatLandmarkTangan(telunjukLurus=True)
    landmarkBerimpit[9] = landmarkBerimpit[0]
    assert ekstrakDataTangan(landmarkBerimpit, waktuMs=250) is None

    landmarkKurang = _buatLandmarkTangan(telunjukLurus=True)[:20]
    assert ekstrakDataTangan(landmarkKurang, waktuMs=250) is None

    landmarkNan = _buatLandmarkTangan(telunjukLurus=True)
    landmarkNan[4] = (float("nan"), 0.5, 0.0)
    assert ekstrakDataTangan(landmarkNan, waktuMs=250) is None

    landmarkValid = _buatLandmarkTangan(telunjukLurus=True)
    dataTangan = ekstrakDataTangan(landmarkValid, waktuMs=250)
    assert isinstance(dataTangan, DataTangan)
    assert len(dataTangan.titikLandmark) == 21
    assert dataTangan.skalaTelapak == pytest.approx(0.24, abs=1e-6)
    assert dataTangan.statusJari == StatusJari(True, False, False, False)
    assert dataTangan.waktuMs == 250

    # saat tangan agak miring ke depan, lebar telapak (5->17) menjaga skalaTelapak tetap realistis
    landmarkMiringDepan = _buatLandmarkTangan(telunjukLurus=True)
    landmarkMiringDepan[9] = (0.50, 0.72, -0.08)
    dataMiring = ekstrakDataTangan(landmarkMiringDepan, waktuMs=260)
    assert dataMiring is not None
    assert dataMiring.skalaTelapak > 0.18


class _FakeDetector:
    def __init__(self, hasilLandmark: list[list[SimpleNamespace]] | None = None) -> None:
        self.riwayatPanggilan: list[tuple[np.ndarray, int]] = []
        self._hasilLandmark = hasilLandmark if hasilLandmark is not None else []
        self.hasilAntrean: list[tuple[list[list[SimpleNamespace]], list[list[SimpleNamespace]]]] = []
        self.sudahDitutup = False

    def detect_for_video(self, mpImage, timestampMs: int):
        self.riwayatPanggilan.append((mpImage.numpy_view().copy(), timestampMs))
        if self.hasilAntrean:
            daftarLandmark, daftarSisi = self.hasilAntrean.pop(0)
            return SimpleNamespace(hand_landmarks=daftarLandmark, handedness=daftarSisi)
        return SimpleNamespace(hand_landmarks=self._hasilLandmark)

    def close(self) -> None:
        self.sudahDitutup = True


def test_pelacak_tangan_timestamp_monotonik_dan_unduh_model(tmp_path: Path):
    landmarkMentah = [
        SimpleNamespace(x=titik[0], y=titik[1], z=titik[2])
        for titik in _buatLandmarkTangan(telunjukLurus=True)
    ]
    fakeDetector = _FakeDetector(hasilLandmark=[landmarkMentah])
    pelacak = PelacakTangan(pathModel=tmp_path / "tidak_dipakai.task", detector=fakeDetector)

    frameBgr = np.zeros((8, 8, 3), dtype=np.uint8)
    frameBgr[:, :] = (10, 20, 30)

    hasil1 = pelacak.prosesFrame(frameBgr, 100)
    hasil2 = pelacak.prosesFrame(frameBgr, 100)
    hasil3 = pelacak.prosesFrame(frameBgr, 95)

    assert [ts for _, ts in fakeDetector.riwayatPanggilan] == [100, 101, 102]
    assert tuple(fakeDetector.riwayatPanggilan[0][0][0, 0]) == (30, 20, 10)
    assert hasil1 is not None and hasil1.waktuMs == 100
    assert hasil2 is not None and hasil2.waktuMs == 101
    assert hasil3 is not None and hasil3.waktuMs == 102
    assert hasil1.statusJari.telunjukLurus is True

    pelacak.tutup()
    pelacak.tutup()
    assert fakeDetector.sudahDitutup is True
    assert pelacak.prosesFrame(frameBgr, 200) is None

    pathModel = tmp_path / "models" / "hand_landmarker.task"
    riwayatUnduh: list[tuple[str, Path]] = []

    def unduhMock(url: str, tujuan: Path) -> None:
        riwayatUnduh.append((url, tujuan))
        tujuan.write_bytes(b"data-model-valid")

    hasilPath = pastikanModelTersedia(pathModel, unduhFn=unduhMock)
    assert hasilPath == pathModel
    assert pathModel.is_file()
    assert pathModel.read_bytes() == b"data-model-valid"
    assert len(riwayatUnduh) == 1
    assert riwayatUnduh[0][0] == URL_MODEL_RESMI
    assert riwayatUnduh[0][1].name.endswith(".tmp")
    assert not riwayatUnduh[0][1].exists()

    # pemanggilan ulang tidak boleh mengunduh ulang bila file model sudah ada
    pastikanModelTersedia(pathModel, unduhFn=unduhMock)
    assert len(riwayatUnduh) == 1

    pathModelGagal = tmp_path / "models" / "gagal.task"

    def unduhGagal(url: str, tujuan: Path) -> None:
        tujuan.write_bytes(b"parsial")
        raise OSError("koneksi terputus")

    with pytest.raises(OSError, match="koneksi terputus"):
        pastikanModelTersedia(pathModelGagal, unduhFn=unduhGagal)
    assert not pathModelGagal.exists()
    assert not pathModelGagal.with_name(f"{pathModelGagal.name}.tmp").exists()


def test_pelacak_tangan_opsi_mediapipe_tasks_tanpa_solutions(monkeypatch, tmp_path: Path):
    opsiTertangkap = []
    detektorDibuat: list[_FakeDetector] = []

    class _FakeHandLandmarker:
        @staticmethod
        def create_from_options(opsi):
            opsiTertangkap.append(opsi)
            detektor = _FakeDetector(hasilLandmark=[])
            detektorDibuat.append(detektor)
            return detektor

    monkeypatch.setattr(modulPelacak.vision, "HandLandmarker", _FakeHandLandmarker)

    pathHilang = tmp_path / "tidak_ada.task"
    with pytest.raises(FileNotFoundError, match="model"):
        PelacakTangan(pathModel=pathHilang)

    pathModel = tmp_path / "hand_landmarker.task"
    pathModel.write_bytes(b"isi-model-dummy")
    pelacak = PelacakTangan(pathModel=pathModel, minDeteksi=0.65, minHadir=0.7, minLacak=0.75)
    try:
        assert len(opsiTertangkap) == 1
        opsi = opsiTertangkap[0]
        assert opsi.running_mode == modulPelacak.vision.RunningMode.VIDEO
        assert opsi.num_hands == 1
        assert pelacak.maksTangan == 1
        assert opsi.min_hand_detection_confidence == pytest.approx(0.65)
        assert opsi.min_hand_presence_confidence == pytest.approx(0.7)
        assert opsi.min_tracking_confidence == pytest.approx(0.75)
        assert opsi.base_options.model_asset_buffer == b"isi-model-dummy"

        frameBgr = np.zeros((4, 4, 3), dtype=np.uint8)
        assert pelacak.prosesFrame(frameBgr, 50) is None
        bufferPertama = pelacak._bufferRgb
        assert bufferPertama is not None
        assert pelacak.prosesFrame(frameBgr, 50) is None
        assert pelacak._bufferRgb is bufferPertama
        assert pelacak.prosesFrame(np.zeros((6, 8, 3), dtype=np.uint8), 55) is None
        assert pelacak._bufferRgb is not bufferPertama
        assert pelacak._bufferRgb.shape == (6, 8, 3)
        assert pelacak.prosesFrame(None, 60) is None
        assert [ts for _, ts in detektorDibuat[0].riwayatPanggilan] == [50, 51, 55]
    finally:
        pelacak.tutup()
        assert pelacak._bufferRgb is None

    pelacakDua = PelacakTangan(pathModel=pathModel, maksTangan=2)
    try:
        assert len(opsiTertangkap) == 2
        assert opsiTertangkap[1].num_hands == 2
        assert pelacakDua.maksTangan == 2
    finally:
        pelacakDua.tutup()

    for nilaiSalah in (0, 3, True):
        with pytest.raises(ValueError, match="maksTangan"):
            PelacakTangan(pathModel=pathModel, maksTangan=nilaiSalah)

    sumberPelacak = Path(modulPelacak.__file__).read_text(encoding="utf-8")
    pohonAst = ast.parse(sumberPelacak)
    for node in ast.walk(pohonAst):
        if isinstance(node, ast.Attribute):
            assert node.attr != "solutions"
        if isinstance(node, ast.Name):
            assert node.id != "solutions"


def _buatLandmarkGeser(offsetX: float, *, telunjukLurus: bool = True) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(x=titik[0] + offsetX, y=titik[1], z=titik[2])
        for titik in _buatLandmarkTangan(telunjukLurus=telunjukLurus)
    ]


def test_kunci_tangan_pertama_abaikan_tangan_kedua_sampai_tangan_pertama_keluar(tmp_path: Path):
    tanganKiri = _buatLandmarkGeser(-0.25, telunjukLurus=True)
    tanganKanan = _buatLandmarkGeser(0.25, telunjukLurus=False)
    sisiKiri = [SimpleNamespace(category_name="Left")]
    sisiKanan = [SimpleNamespace(category_name="Right")]

    fakeDetector = _FakeDetector()
    fakeDetector.hasilAntrean = [
        ([tanganKiri], [sisiKiri]),
        ([tanganKanan, tanganKiri], [sisiKanan, sisiKiri]),
        ([tanganKanan], [sisiKanan]),
        ([tanganKanan], [sisiKanan]),
        ([tanganKanan], [sisiKanan]),
        ([tanganKanan], [sisiKanan]),
        ([tanganKanan], [sisiKanan]),
    ]

    pelacak = PelacakTangan(
        pathModel=tmp_path / "model.task",
        detector=fakeDetector,
        batasFrameLepasKunci=5,
        jarakMaksKunciTangan=0.35,
    )
    frame640x480 = np.zeros((480, 640, 3), dtype=np.uint8)

    # frame 1: tangan kiri muncul pertama -> terkunci
    hasil1 = pelacak.prosesFrame(frame640x480, 10)
    assert hasil1 is not None
    assert hasil1.rasioAspek == pytest.approx(640 / 480)
    assert hasil1.titikLandmark[0][0] == pytest.approx(0.25, abs=1e-4)

    # frame 2: tangan kanan masuk di indeks 0 output MediaPipe -> tetap pilih tangan kiri
    hasil2 = pelacak.prosesFrame(frame640x480, 20)
    assert hasil2 is not None
    assert hasil2.titikLandmark[0][0] == pytest.approx(0.25, abs=1e-4)
    assert hasil2.statusJari.telunjukLurus is True

    # frame 3-6 (hilang 1..4 frame < 5): tangan kiri hilang, tangan kanan di frame tidak boleh merebut
    for idx, ts in enumerate((30, 40, 50, 60), start=1):
        assert pelacak.prosesFrame(frame640x480, ts) is None, f"frame hilang ke-{idx} tidak boleh pindah"

    # frame 7 (hilang ke-5 == batasFrameLepasKunci): kunci lepas dan tangan kanan baru terdeteksi
    hasilLepas = pelacak.prosesFrame(frame640x480, 70)
    assert hasilLepas is not None
    assert hasilLepas.titikLandmark[0][0] == pytest.approx(0.75, abs=1e-4)
    assert hasilLepas.statusJari.telunjukLurus is False


def test_kunci_satu_tangan_sweep_cepat_flicker_sisi_dan_skala_telapak_miring(tmp_path: Path):
    # satu tangan menggeser cepat tetap terkunci
    tanganAwal = _buatLandmarkGeser(-0.20, telunjukLurus=True)
    tanganGeserCepat = _buatLandmarkGeser(0.18, telunjukLurus=True)  # deltaX=0.38 -> aspek 4:3 = 0.507
    sisiKiri = [SimpleNamespace(category_name="Left")]
    sisiKanan = [SimpleNamespace(category_name="Right")]

    # tangan terkunci terdekat tetap diprioritaskan meski label sisi berkedip
    tanganDekatFlicker = _buatLandmarkGeser(-0.17, telunjukLurus=True)
    tanganJauhLabelSama = _buatLandmarkGeser(0.05, telunjukLurus=False)  # deltaX=0.25 -> aspek 4:3 = 0.333 <= 0.35

    fakeDetector = _FakeDetector()
    fakeDetector.hasilAntrean = [
        ([tanganAwal], [sisiKiri]),
        ([tanganDekatFlicker, tanganJauhLabelSama], [sisiKanan, sisiKiri]),
        ([tanganGeserCepat], [sisiKiri]),
    ]
    pelacak = PelacakTangan(
        pathModel=tmp_path / "model.task",
        detector=fakeDetector,
        batasFrameLepasKunci=5,
        jarakMaksKunciTangan=0.35,
    )
    frame640x480 = np.zeros((480, 640, 3), dtype=np.uint8)

    assert pelacak.prosesFrame(frame640x480, 10) is not None
    hasilFlicker = pelacak.prosesFrame(frame640x480, 20)
    assert hasilFlicker is not None
    assert hasilFlicker.statusJari.telunjukLurus is True

    hasilSweepCepat = pelacak.prosesFrame(frame640x480, 30)
    assert hasilSweepCepat is not None
    assert hasilSweepCepat.titikLandmark[0][0] == pytest.approx(0.68, abs=1e-4)

    # saat telapak miring ke depan, lebar telapak menjaga skala konsisten
    landmarkMiring = _buatLandmarkTangan(jempolLurus=False)
    landmarkMiring[0] = (0.50, 0.60, 0.0)
    landmarkMiring[9] = (0.50, 0.56, 0.0)  # panjangTelapak hanya 0.04, sedangkan lebar(5,17) = 0.18
    landmarkMiring[3] = (0.43, 0.58, 0.0)
    landmarkMiring[4] = (0.46, 0.58, 0.0)
    statusMiring = hitungStatusJari(landmarkMiring)
    assert statusMiring.jempolLurus is False


def test_jari_lurus_dan_kepalan_menghadap_kamera_via_z_tanpa_ganggu_2d():
    # telunjuk menunjuk lurus ke depan kamera sehingga proyeksi 2D pendek tapi urutan Z jelas maju
    landmarkDepan = _buatLandmarkTangan(telunjukLurus=False, jempolLurus=False)
    landmarkDepan[5] = (0.44, 0.58, -0.01)
    landmarkDepan[6] = (0.44, 0.57, -0.04)
    landmarkDepan[7] = (0.44, 0.565, -0.07)
    landmarkDepan[8] = (0.44, 0.56, -0.10)
    statusTunjuk = hitungStatusJari(landmarkDepan)
    assert statusTunjuk.telunjukLurus is True
    assert statusTunjuk.tengahLurus is False
    assert statusTunjuk.menggenggam is False

    # cubit menghadap depan kamera (telunjuk maju melampaui PIP dan jari tengah) bukan kepalan penuh
    landmarkCubitDepan = _buatLandmarkTangan(telunjukLurus=False, jempolLurus=False)
    landmarkCubitDepan[6] = (0.44, 0.57, -0.03)
    landmarkCubitDepan[7] = (0.44, 0.585, -0.055)
    landmarkCubitDepan[8] = (0.44, 0.60, -0.07)
    landmarkCubitDepan[12] = (0.50, 0.59, -0.01)
    landmarkCubitDepan[4] = (0.445, 0.60, -0.065)
    statusCubit = hitungStatusJari(landmarkCubitDepan)
    assert statusCubit.menggenggam is False

    # kepalan penuh sejajar di Z tetap terdeteksi menggenggam=True
    landmarkKepalDepan = _buatLandmarkTangan(telunjukLurus=False, jempolLurus=False)
    landmarkKepalDepan[6] = (0.44, 0.45, -0.02)
    landmarkKepalDepan[8] = (0.44, 0.60, -0.01)
    landmarkKepalDepan[12] = (0.50, 0.59, -0.01)
    landmarkKepalDepan[4] = (0.47, 0.58, -0.02)
    statusKepal = hitungStatusJari(landmarkKepalDepan)
    assert statusKepal.telunjukLurus is False
    assert statusKepal.menggenggam is True


def test_kepalan_berbagai_variasi_selalu_menggenggam_dan_cubit_tetap_valid():
    # kepalan dengan jempol menempel di samping/ruas PIP telunjuk wajib menggenggam=True
    landmarkKepalJempolSamping = _buatLandmarkTangan(telunjukLurus=False, jempolLurus=False)
    landmarkKepalJempolSamping[6] = (0.44, 0.49, 0.0)
    landmarkKepalJempolSamping[8] = (0.44, 0.60, 0.0)
    landmarkKepalJempolSamping[4] = (0.41, 0.51, 0.0)
    landmarkKepalJempolSamping[12] = (0.51, 0.61, 0.0)
    assert hitungStatusJari(landmarkKepalJempolSamping).menggenggam is True

    # kepalan agak miring dengan variasi kedalaman Z ringan (~0.10 * skala) wajib tetap menggenggam=True
    landmarkKepalMiringZ = _buatLandmarkTangan(telunjukLurus=False, jempolLurus=False)
    landmarkKepalMiringZ[5] = (0.44, 0.58, 0.00)
    landmarkKepalMiringZ[6] = (0.44, 0.46, -0.005)
    landmarkKepalMiringZ[8] = (0.44, 0.59, -0.028)
    landmarkKepalMiringZ[12] = (0.50, 0.59, -0.004)
    landmarkKepalMiringZ[4] = (0.44, 0.58, -0.025)
    assert hitungStatusJari(landmarkKepalMiringZ).menggenggam is True

    # cubit nyata menghadap depan kamera tetap bukan kepalan
    landmarkCubitMaju = _buatLandmarkTangan(telunjukLurus=False, jempolLurus=True)
    landmarkCubitMaju[5] = (0.44, 0.58, 0.00)
    landmarkCubitMaju[6] = (0.44, 0.56, -0.03)
    landmarkCubitMaju[7] = (0.44, 0.58, -0.055)
    landmarkCubitMaju[8] = (0.44, 0.60, -0.07)
    landmarkCubitMaju[12] = (0.50, 0.59, -0.01)
    landmarkCubitMaju[4] = (0.445, 0.60, -0.065)
    assert hitungStatusJari(landmarkCubitMaju).menggenggam is False


