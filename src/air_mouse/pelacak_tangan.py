from collections.abc import Sequence
import math
import os
from pathlib import Path
import shutil
from typing import Any, Callable
import urllib.request

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mpPython
from mediapipe.tasks.python import vision

from air_mouse.mesin_gestur import DataTangan, StatusJari

URL_MODEL_RESMI: str = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

_RASIO_JARI_LURUS = 1.12
_BATAS_JARAK_PIP_MIN = 1e-6
_BATAS_SKALA_TELAPAK_MIN = 1e-4


def _validasiConfidence(namaField: str, nilai: float) -> float:
    if isinstance(nilai, bool) or not isinstance(nilai, (int, float)):
        raise ValueError(f"{namaField} harus berupa angka")
    nilaiFloat = float(nilai)
    if not math.isfinite(nilaiFloat) or not (0.0 <= nilaiFloat <= 1.0):
        raise ValueError(f"{namaField} harus berada pada rentang 0.0 sampai 1.0")
    return nilaiFloat


def _ambilKoordinatTitik(titik: Any) -> tuple[float, float, float] | None:
    if hasattr(titik, "x") and hasattr(titik, "y"):
        xMentah = titik.x
        yMentah = titik.y
        zMentah = getattr(titik, "z", 0.0)
    elif isinstance(titik, (tuple, list)) and len(titik) >= 3:
        xMentah = titik[0]
        yMentah = titik[1]
        zMentah = titik[2]
    else:
        return None

    if xMentah is None or yMentah is None or zMentah is None:
        return None
    if any(isinstance(v, bool) for v in (xMentah, yMentah, zMentah)):
        return None
    try:
        return (float(xMentah), float(yMentah), float(zMentah))
    except (TypeError, ValueError):
        return None


def _apakahJariLurus(
    pergelangan: Any,
    sendiPip: Any,
    ujungJari: Any,
) -> bool:
    titikPergelangan = _ambilKoordinatTitik(pergelangan)
    titikPip = _ambilKoordinatTitik(sendiPip)
    titikTip = _ambilKoordinatTitik(ujungJari)
    if titikPergelangan is None or titikPip is None or titikTip is None:
        return False

    for titik in (titikPergelangan, titikPip, titikTip):
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False

    jarakPip = math.hypot(
        titikPip[0] - titikPergelangan[0],
        titikPip[1] - titikPergelangan[1],
    )
    jarakTip = math.hypot(
        titikTip[0] - titikPergelangan[0],
        titikTip[1] - titikPergelangan[1],
    )
    if not (math.isfinite(jarakPip) and math.isfinite(jarakTip)):
        return False
    if jarakPip <= _BATAS_JARAK_PIP_MIN:
        return False
    return jarakTip > (jarakPip * _RASIO_JARI_LURUS)


def pastikanModelTersedia(
    pathModel: Path,
    unduhFn: Callable[[str, Path], Any] | None = None,
) -> Path:
    pathTarget = Path(pathModel)
    if pathTarget.is_file() and pathTarget.stat().st_size > 0:
        return pathTarget

    pathTarget.parent.mkdir(parents=True, exist_ok=True)
    pathSementara = pathTarget.with_name(f"{pathTarget.name}.tmp")
    pathSementara.unlink(missing_ok=True)

    # unduh ke file sementara terlebih dahulu agar penggantian file bersifat atomik
    try:
        if unduhFn is not None:
            unduhFn(URL_MODEL_RESMI, pathSementara)
        else:
            with urllib.request.urlopen(URL_MODEL_RESMI, timeout=30) as respons:
                with pathSementara.open("wb") as berkasTmp:
                    shutil.copyfileobj(respons, berkasTmp)

        if pathSementara.is_file() and pathSementara.stat().st_size > 0:
            os.replace(pathSementara, pathTarget)
        elif not (pathTarget.is_file() and pathTarget.stat().st_size > 0):
            raise RuntimeError(
                f"File model hasil unduhan kosong atau tidak ditemukan: {pathTarget}"
            )
    finally:
        pathSementara.unlink(missing_ok=True)

    return pathTarget


def hitungStatusJari(titikLandmark: Sequence[tuple[float, float, float]]) -> StatusJari:
    if len(titikLandmark) < 21:
        return StatusJari(
            telunjukLurus=False,
            tengahLurus=False,
            manisLurus=False,
            kelingkingLurus=False,
        )

    pergelangan = titikLandmark[0]
    return StatusJari(
        telunjukLurus=_apakahJariLurus(pergelangan, titikLandmark[6], titikLandmark[8]),
        tengahLurus=_apakahJariLurus(pergelangan, titikLandmark[10], titikLandmark[12]),
        manisLurus=_apakahJariLurus(pergelangan, titikLandmark[14], titikLandmark[16]),
        kelingkingLurus=_apakahJariLurus(pergelangan, titikLandmark[18], titikLandmark[20]),
    )


def ekstrakDataTangan(
    titikLandmark: Sequence[tuple[float, float, float]],
    waktuMs: int,
) -> DataTangan | None:
    if len(titikLandmark) < 21:
        return None

    daftarTitik: list[tuple[float, float, float]] = []
    for titik in titikLandmark[:21]:
        koordinat = _ambilKoordinatTitik(titik)
        if koordinat is None:
            return None
        x, y, z = koordinat
        if not (math.isfinite(x) and math.isfinite(y) and math.isfinite(z)):
            return None
        daftarTitik.append((x, y, z))

    skalaTelapak = math.hypot(
        daftarTitik[9][0] - daftarTitik[0][0],
        daftarTitik[9][1] - daftarTitik[0][1],
    )
    if not math.isfinite(skalaTelapak) or skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return None

    statusJari = hitungStatusJari(daftarTitik)
    return DataTangan(
        titikLandmark=tuple(daftarTitik),
        skalaTelapak=skalaTelapak,
        statusJari=statusJari,
        waktuMs=int(waktuMs),
    )


class PelacakTangan:
    # pembungkus HandLandmarker MediaPipe Tasks mode VIDEO dengan timestamp monotonik
    def __init__(
        self,
        pathModel: Path,
        minDeteksi: float = 0.6,
        minHadir: float = 0.6,
        minLacak: float = 0.6,
        detector: Any = None,
    ) -> None:
        self._minDeteksi = _validasiConfidence("minDeteksi", minDeteksi)
        self._minHadir = _validasiConfidence("minHadir", minHadir)
        self._minLacak = _validasiConfidence("minLacak", minLacak)
        self._waktuTerakhirMs: int | None = None

        if detector is not None:
            self._detector = detector
            return

        pathTarget = Path(pathModel)
        if not pathTarget.is_file():
            raise FileNotFoundError(f"File model pelacak tangan tidak ditemukan: {pathTarget}")

        # muat model lewat buffer bytes agar aman terhadap variasi path Windows di MediaPipe C++
        opsi = vision.HandLandmarkerOptions(
            base_options=mpPython.BaseOptions(model_asset_buffer=pathTarget.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=self._minDeteksi,
            min_hand_presence_confidence=self._minHadir,
            min_tracking_confidence=self._minLacak,
        )
        self._detector = vision.HandLandmarker.create_from_options(opsi)

    def prosesFrame(self, frameBgr: Any, waktuMs: int) -> DataTangan | None:
        if self._detector is None or frameBgr is None or getattr(frameBgr, "size", 0) == 0:
            return None

        frameRgb = cv2.cvtColor(frameBgr, cv2.COLOR_BGR2RGB)
        mpImage = mp.Image(image_format=mp.ImageFormat.SRGB, data=frameRgb)

        waktuTarget = int(waktuMs)
        # paksa timestamp selalu naik untuk mode VIDEO
        waktuKirim = (
            waktuTarget
            if self._waktuTerakhirMs is None
            else max(waktuTarget, self._waktuTerakhirMs + 1)
        )
        self._waktuTerakhirMs = waktuKirim

        hasil = self._detector.detect_for_video(mpImage, waktuKirim)
        daftarTangan = getattr(hasil, "hand_landmarks", None)
        if not daftarTangan:
            return None

        tanganPertama = daftarTangan[0]
        daftarTitik: list[tuple[float, float, float]] = []
        for titik in tanganPertama:
            koordinat = _ambilKoordinatTitik(titik)
            if koordinat is None:
                return None
            daftarTitik.append(koordinat)
        return ekstrakDataTangan(daftarTitik, waktuKirim)

    def tutup(self) -> None:
        if self._detector is not None:
            if hasattr(self._detector, "close"):
                self._detector.close()
            self._detector = None
