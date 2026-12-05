import inspect
import threading
from typing import Any, Callable

import cv2
import numpy as np

_JEDA_BACA_GAGAL_DETIK = 0.01
_JUMLAH_SLOT_BUFFER_FLIP = 3


class ErrorKamera(RuntimeError):
    pass


def _validasiIntPositif(namaField: str, nilai: int, bolehNol: bool = False) -> int:
    if isinstance(nilai, bool) or not isinstance(nilai, int):
        raise ValueError(f"{namaField} harus berupa bilangan bulat")
    batasMin = 0 if bolehNol else 1
    if nilai < batasMin:
        raise ValueError(f"{namaField} minimal bernilai {batasMin}")
    return nilai


class KameraThread:
    # pembaca webcam daemon thread dengan slot tunggal frame terbaru agar latensi rendah
    def __init__(
        self,
        indexKamera: int = 0,
        lebar: int = 640,
        tinggi: int = 480,
        targetFps: int = 30,
        mirrorHorizontal: bool = True,
        bukaKameraFn: Callable[..., Any] | None = None,
        batasGagalBaca: int = 200,
    ) -> None:
        self._indexKamera = _validasiIntPositif("indexKamera", indexKamera, bolehNol=True)
        self._lebar = _validasiIntPositif("lebar", lebar)
        self._tinggi = _validasiIntPositif("tinggi", tinggi)
        self._targetFps = _validasiIntPositif("targetFps", targetFps)
        if not isinstance(mirrorHorizontal, bool):
            raise ValueError("mirrorHorizontal harus berupa boolean")
        self._mirrorHorizontal = mirrorHorizontal
        self._bukaKameraFn = bukaKameraFn
        self._batasGagalBaca = _validasiIntPositif("batasGagalBaca", batasGagalBaca)

        self._kunciLifecycle = threading.Lock()
        self._kunciCapture = threading.Lock()
        self._kondisiFrame = threading.Condition()
        self._stopEvent = threading.Event()
        self._thread: threading.Thread | None = None
        self._capture: Any = None
        self._frameTerbaru: Any = None
        self._nomorFrame: int = 0
        self._sedangBacaFrame = False
        self._errorRuntime: ErrorKamera | None = None
        self._bufferFlip: list[Any] = [None] * _JUMLAH_SLOT_BUFFER_FLIP
        self._indeksBufferFlip = 0

    @property
    def sedangBerjalan(self) -> bool:
        with self._kunciLifecycle:
            return (
                self._thread is not None
                and self._thread.is_alive()
                and not self._stopEvent.is_set()
            )

    @property
    def errorRuntime(self) -> ErrorKamera | None:
        with self._kunciLifecycle:
            return self._errorRuntime

    def _pabrikTerimaBackend(self) -> bool:
        if self._bukaKameraFn is None:
            return True
        try:
            tandaTangan = inspect.signature(self._bukaKameraFn)
        except (TypeError, ValueError):
            return False

        jumlahPositional = 0
        for param in tandaTangan.parameters.values():
            if param.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            ):
                jumlahPositional += 1
        return jumlahPositional >= 2

    def _panggilPembuka(self, pakaiDshow: bool) -> Any:
        if self._bukaKameraFn is None:
            if pakaiDshow:
                return cv2.VideoCapture(self._indexKamera, cv2.CAP_DSHOW)
            return cv2.VideoCapture(self._indexKamera)

        if pakaiDshow and self._pabrikTerimaBackend():
            return self._bukaKameraFn(self._indexKamera, cv2.CAP_DSHOW)
        return self._bukaKameraFn(self._indexKamera)

    @staticmethod
    def _lepasObjekCapture(cap: Any) -> None:
        if cap is not None and hasattr(cap, "release"):
            try:
                cap.release()
            except Exception:
                pass

    def _lepasCaptureAktif(self) -> None:
        with self._kunciCapture:
            cap = self._capture
            self._capture = None
        self._lepasObjekCapture(cap)

    def _lepasCaptureJikaSama(self, capTarget: Any) -> None:
        if capTarget is None:
            return
        with self._kunciCapture:
            if self._capture is not capTarget:
                return
            self._capture = None
        self._lepasObjekCapture(capTarget)

    def _bukaCapture(self) -> Any:
        errorTerakhir: Exception | None = None
        daftarMode = (True, False) if self._pabrikTerimaBackend() else (True,)
        # coba CAP_DSHOW lebih dulu lalu fallback backend default bila perlu
        for pakaiDshow in daftarMode:
            try:
                cap = self._panggilPembuka(pakaiDshow=pakaiDshow)
            except ErrorKamera:
                raise
            except Exception as err:
                errorTerakhir = err
                cap = None

            if cap is not None and cap.isOpened():
                return cap
            self._lepasObjekCapture(cap)

        detailError = f" ({errorTerakhir})" if errorTerakhir is not None else ""
        raise ErrorKamera(
            f"Gagal membuka kamera indeks {self._indexKamera}{detailError}. "
            "Pastikan webcam terhubung dan tidak sedang dipakai aplikasi lain."
        )

    def _aturPropertiCapture(self, cap: Any) -> None:
        if not hasattr(cap, "set"):
            return
        # minta MJPG agar webcam tidak jatuh ke format YUY2 yang lambat
        try:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        except Exception:
            pass
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._lebar)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._tinggi)
        cap.set(cv2.CAP_PROP_FPS, self._targetFps)
        # batasi buffer OpenCV menjadi 1 frame untuk menghindari penumpukan latensi
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    def _catatErrorPutus(self) -> None:
        with self._kunciLifecycle:
            if not self._stopEvent.is_set():
                self._errorRuntime = ErrorKamera("Koneksi kamera terputus di tengah sesi")

    def _loopBaca(self) -> None:
        capTerakhir: Any = None
        gagalBerturut = 0
        try:
            while not self._stopEvent.is_set():
                with self._kunciCapture:
                    cap = self._capture
                if cap is None:
                    break
                capTerakhir = cap
                try:
                    if not cap.isOpened():
                        self._catatErrorPutus()
                        break
                    berhasil, frame = cap.read()
                except Exception:
                    self._catatErrorPutus()
                    break

                if not berhasil or frame is None:
                    gagalBerturut += 1
                    if gagalBerturut >= self._batasGagalBaca:
                        self._catatErrorPutus()
                        break
                    self._stopEvent.wait(_JEDA_BACA_GAGAL_DETIK)
                    continue

                gagalBerturut = 0
                if self._mirrorHorizontal:
                    if hasattr(frame, "shape") and hasattr(frame, "dtype"):
                        slot = self._bufferFlip[self._indeksBufferFlip]
                        if slot is None or slot.shape != frame.shape or slot.dtype != frame.dtype:
                            slot = np.empty(frame.shape, dtype=frame.dtype)
                            self._bufferFlip[self._indeksBufferFlip] = slot
                        self._indeksBufferFlip = (self._indeksBufferFlip + 1) % _JUMLAH_SLOT_BUFFER_FLIP
                        frame = cv2.flip(frame, 1, dst=slot)
                    else:
                        frame = cv2.flip(frame, 1)

                with self._kondisiFrame:
                    self._nomorFrame += 1
                    self._frameTerbaru = frame
                    self._kondisiFrame.notify_all()
        finally:
            self._lepasCaptureJikaSama(capTerakhir)
            self._bufferFlip = [None] * _JUMLAH_SLOT_BUFFER_FLIP
            self._indeksBufferFlip = 0
            with self._kondisiFrame:
                self._sedangBacaFrame = False
                self._kondisiFrame.notify_all()

    def mulai(self) -> None:
        with self._kunciLifecycle:
            if self._thread is not None and self._thread.is_alive():
                return

            self._errorRuntime = None
            cap = self._bukaCapture()
            with self._kunciCapture:
                self._capture = cap
            try:
                self._aturPropertiCapture(cap)
                with self._kondisiFrame:
                    self._frameTerbaru = None
                    self._nomorFrame = 0
                    self._sedangBacaFrame = True
                self._bufferFlip = [None] * _JUMLAH_SLOT_BUFFER_FLIP
                self._indeksBufferFlip = 0
                self._stopEvent.clear()
                threadBaru = threading.Thread(
                    target=self._loopBaca,
                    name="air-mouse-kamera",
                    daemon=True,
                )
                self._thread = threadBaru
                threadBaru.start()
            except Exception:
                self._thread = None
                with self._kondisiFrame:
                    self._sedangBacaFrame = False
                    self._kondisiFrame.notify_all()
                self._lepasCaptureAktif()
                raise

    def ambilFrameTerbaru(self) -> tuple[Any | None, int]:
        with self._kondisiFrame:
            return self._frameTerbaru, self._nomorFrame

    def tungguFrameBaru(
        self,
        nomorSebelumnya: int,
        timeoutDetik: float = 0.015,
    ) -> tuple[Any | None, int]:
        # tunggu sinyal instan dari thread kamera agar tidak tidur terlalu lama seperti polling sleep
        with self._kondisiFrame:
            if (
                self._nomorFrame == nomorSebelumnya
                and self._sedangBacaFrame
                and not self._stopEvent.is_set()
            ):
                self._kondisiFrame.wait(timeout=timeoutDetik)
            return self._frameTerbaru, self._nomorFrame

    def berhenti(self) -> None:
        with self._kunciLifecycle:
            threadAktif = self._thread
            self._stopEvent.set()
            self._thread = None
        with self._kondisiFrame:
            self._kondisiFrame.notify_all()
        if threadAktif is not None:
            threadAktif.join(timeout=2.0)
        self._lepasCaptureAktif()
