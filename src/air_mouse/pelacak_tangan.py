from collections.abc import Sequence
from dataclasses import replace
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
import numpy as np

from air_mouse.mesin_gestur import DataTangan, StatusJari

URL_MODEL_RESMI: str = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)

_RASIO_JARI_LURUS = 1.18
_RASIO_TIP_TERHADAP_DIP = 1.02
_COS_MIN_LURUS_PIP = 0.65
# ambang lebih longgar untuk jari yang frame sebelumnya sudah lurus
_RASIO_JARI_TETAP_LURUS = 1.10
_RASIO_TIP_DIP_TETAP_LURUS = 0.99
_COS_MIN_TETAP_LURUS_PIP = 0.42
_RASIO_JEMPOL_JAUH_TELUNJUK = 0.25
_COS_MIN_JEMPOL_LURUS = 0.25
_COS_MIN_TELAPAK_TEGAK = 0.72
_RASIO_NAIK_MIN_JARI = 0.40
_COS_MIN_ARAH_ATAS_JARI = 0.65
_RASIO_JARI_TERANGKAT_PIP = 1.20
_RASIO_JARI_TERANGKAT_DIP = 1.03
_COS_MIN_TERANGKAT_PIP = 0.80
_COS_MIN_TERANGKAT_DIP = 0.70
_RASIO_JEMPOL_TERANGKAT_TELUNJUK = 0.35
_RASIO_JEMPOL_TERANGKAT_KELINGKING = 1.05
_COS_MIN_ARAH_ATAS_JEMPOL = 0.25
_COS_MIN_TERANGKAT_JEMPOL = 0.50
_RASIO_KEPAL_TIP_PIP = 1.10
_RASIO_KEPAL_TELUNJUK_PIP = 1.03
_RASIO_KEPAL_JARAK_TELUNJUK_TENGAH = 0.48
_RASIO_KEPAL_TELUNJUK_TERHADAP_TENGAH = 1.22
_RASIO_KEPAL_TELUNJUK_MCP = 1.12
_RASIO_KEPAL_TELUNJUK_KE_MCP = 0.42
_RASIO_KEPAL_JEMPOL_TENGAH = 0.36
_RASIO_KEPAL_JEMPOL_PIP_TELUNJUK = 0.30
_RASIO_CUBIT_MENEKUK_JEMPOL = 0.15
_RASIO_CUBIT_MENEKUK_TERHADAP_TENGAH = 1.40
_RASIO_CUBIT_MENEKUK_JARAK_TENGAH = 0.28
_RASIO_TELUNJUK_JAUH_DARI_TENGAH = 1.70
_BATAS_JARAK_PIP_MIN = 1e-6
_BATAS_SKALA_TELAPAK_MIN = 1e-4
_FAKTOR_JARAK_SATU_TANGAN = 1.8
_BONUS_SISI_TANGAN = 0.08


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


def _jarak2DAspek(
    titikA: tuple[float, float, float] | tuple[float, float],
    titikB: tuple[float, float, float] | tuple[float, float],
    rasioAspek: float = 1.0,
) -> float:
    return math.hypot((titikA[0] - titikB[0]) * rasioAspek, titikA[1] - titikB[1])


def _jarak3DAspek(
    titikA: tuple[float, float, float],
    titikB: tuple[float, float, float],
    rasioAspek: float = 1.0,
) -> float:
    return math.hypot(
        (titikA[0] - titikB[0]) * rasioAspek,
        titikA[1] - titikB[1],
        (titikA[2] - titikB[2]) * rasioAspek,
    )


def _apakahJariLurus(
    pergelangan: Any,
    sendiMcp: Any,
    sendiPip: Any,
    sendiDip: Any,
    ujungJari: Any,
    rasioAspek: float = 1.0,
    skalaTelapak: float = 0.0,
    sebelumnyaLurus: bool = False,
) -> bool:
    rasioPipMin = _RASIO_JARI_TETAP_LURUS if sebelumnyaLurus else _RASIO_JARI_LURUS
    rasioDipMin = _RASIO_TIP_DIP_TETAP_LURUS if sebelumnyaLurus else _RASIO_TIP_TERHADAP_DIP
    cosMin = _COS_MIN_TETAP_LURUS_PIP if sebelumnyaLurus else _COS_MIN_LURUS_PIP
    titikPergelangan = _ambilKoordinatTitik(pergelangan)
    titikMcp = _ambilKoordinatTitik(sendiMcp)
    titikPip = _ambilKoordinatTitik(sendiPip)
    titikDip = _ambilKoordinatTitik(sendiDip)
    titikTip = _ambilKoordinatTitik(ujungJari)
    if (
        titikPergelangan is None
        or titikMcp is None
        or titikPip is None
        or titikDip is None
        or titikTip is None
    ):
        return False

    for titik in (titikPergelangan, titikMcp, titikPip, titikDip, titikTip):
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False

    v1x = (titikPip[0] - titikMcp[0]) * rasioAspek
    v1y = titikPip[1] - titikMcp[1]
    v2x = (titikTip[0] - titikPip[0]) * rasioAspek
    v2y = titikTip[1] - titikPip[1]

    jarakPip = _jarak2DAspek(titikPip, titikPergelangan, rasioAspek)
    jarakDip = _jarak2DAspek(titikDip, titikPergelangan, rasioAspek)
    jarakTip = _jarak2DAspek(titikTip, titikPergelangan, rasioAspek)
    panjang1 = math.hypot(v1x, v1y)
    panjang2 = math.hypot(v2x, v2y)
    if (
        math.isfinite(jarakPip)
        and math.isfinite(jarakDip)
        and math.isfinite(jarakTip)
        and jarakPip > _BATAS_JARAK_PIP_MIN
        and jarakDip > _BATAS_JARAK_PIP_MIN
        and jarakTip > (jarakPip * rasioPipMin)
        and jarakTip > (jarakDip * rasioDipMin)
        and panjang1 > _BATAS_JARAK_PIP_MIN
        and panjang2 > _BATAS_JARAK_PIP_MIN
    ):
        # pastikan sendi PIP tidak menekuk agar jari setengah kepal tidak terbaca lurus
        cosSudut = ((v1x * v2x) + (v1y * v2y)) / (panjang1 * panjang2)
        if cosSudut >= cosMin:
            return True

    # penyelamatan khusus jari menunjuk lurus ke depan kamera lewat urutan kedalaman Z
    if (
        skalaTelapak > _BATAS_SKALA_TELAPAK_MIN
        and math.isfinite(titikMcp[2])
        and math.isfinite(titikPip[2])
        and math.isfinite(titikDip[2])
        and math.isfinite(titikTip[2])
        and (titikTip[2] < titikDip[2] < titikPip[2] < titikMcp[2])
        and ((titikMcp[2] - titikTip[2]) * rasioAspek) >= (skalaTelapak * 0.28)
    ):
        jarakPipMcp3D = _jarak3DAspek(titikPip, titikMcp, rasioAspek)
        jarakDipMcp3D = _jarak3DAspek(titikDip, titikMcp, rasioAspek)
        jarakTipMcp3D = _jarak3DAspek(titikTip, titikMcp, rasioAspek)
        v1z = (titikPip[2] - titikMcp[2]) * rasioAspek
        v2z = (titikTip[2] - titikPip[2]) * rasioAspek
        panjang1_3D = math.hypot(v1x, v1y, v1z)
        panjang2_3D = math.hypot(v2x, v2y, v2z)
        if (
            jarakPipMcp3D > _BATAS_JARAK_PIP_MIN
            and jarakDipMcp3D > _BATAS_JARAK_PIP_MIN
            and jarakTipMcp3D > (jarakPipMcp3D * 1.45)
            and jarakTipMcp3D > (jarakDipMcp3D * 1.08)
            and panjang1_3D > _BATAS_JARAK_PIP_MIN
            and panjang2_3D > _BATAS_JARAK_PIP_MIN
        ):
            cos3D = ((v1x * v2x) + (v1y * v2y) + (v1z * v2z)) / (panjang1_3D * panjang2_3D)
            if cos3D >= _COS_MIN_LURUS_PIP:
                return True

    return False


def _apakahJempolLurus(
    sendiMcp: Any,
    sendiIp: Any,
    ujungJempol: Any,
    sendiTelunjukMcp: Any,
    sendiKelingkingMcp: Any,
    skalaTelapak: float,
    rasioAspek: float = 1.0,
) -> bool:
    titikMcp = _ambilKoordinatTitik(sendiMcp)
    titikIp = _ambilKoordinatTitik(sendiIp)
    titikTip = _ambilKoordinatTitik(ujungJempol)
    titikTelunjukMcp = _ambilKoordinatTitik(sendiTelunjukMcp)
    titikKelingkingMcp = _ambilKoordinatTitik(sendiKelingkingMcp)
    if (
        titikMcp is None
        or titikIp is None
        or titikTip is None
        or titikTelunjukMcp is None
        or titikKelingkingMcp is None
    ):
        return False

    for titik in (titikMcp, titikIp, titikTip, titikTelunjukMcp, titikKelingkingMcp):
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False

    if not math.isfinite(skalaTelapak) or skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return False

    jarakTipKeKelingking = _jarak2DAspek(titikTip, titikKelingkingMcp, rasioAspek)
    jarakIpKeKelingking = _jarak2DAspek(titikIp, titikKelingkingMcp, rasioAspek)
    jarakTipKeTelunjuk = _jarak2DAspek(titikTip, titikTelunjukMcp, rasioAspek)
    if not (
        math.isfinite(jarakTipKeKelingking)
        and math.isfinite(jarakIpKeKelingking)
        and math.isfinite(jarakTipKeTelunjuk)
    ):
        return False
    if jarakTipKeKelingking <= (jarakIpKeKelingking * _RASIO_TIP_TERHADAP_DIP):
        return False
    if jarakTipKeTelunjuk <= (skalaTelapak * _RASIO_JEMPOL_JAUH_TELUNJUK):
        return False

    # pastikan ruas jempol tidak tertekuk ke arah telapak
    v1x = (titikIp[0] - titikMcp[0]) * rasioAspek
    v1y = titikIp[1] - titikMcp[1]
    v2x = (titikTip[0] - titikIp[0]) * rasioAspek
    v2y = titikTip[1] - titikIp[1]
    panjang1 = math.hypot(v1x, v1y)
    panjang2 = math.hypot(v2x, v2y)
    if panjang1 <= _BATAS_JARAK_PIP_MIN or panjang2 <= _BATAS_JARAK_PIP_MIN:
        return False
    cosSudut = ((v1x * v2x) + (v1y * v2y)) / (panjang1 * panjang2)
    return cosSudut >= _COS_MIN_JEMPOL_LURUS


def _apakahJariTerangkatKeAtas(
    pergelangan: Any,
    sendiMcp: Any,
    sendiPip: Any,
    sendiDip: Any,
    ujungJari: Any,
    skalaTelapak: float,
    rasioAspek: float = 1.0,
) -> bool:
    titikPergelangan = _ambilKoordinatTitik(pergelangan)
    titikMcp = _ambilKoordinatTitik(sendiMcp)
    titikPip = _ambilKoordinatTitik(sendiPip)
    titikDip = _ambilKoordinatTitik(sendiDip)
    titikTip = _ambilKoordinatTitik(ujungJari)
    if (
        titikPergelangan is None
        or titikMcp is None
        or titikPip is None
        or titikDip is None
        or titikTip is None
    ):
        return False

    for titik in (titikPergelangan, titikMcp, titikPip, titikDip, titikTip):
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False

    if not math.isfinite(skalaTelapak) or skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return False

    # pastikan urutan sendi menaik ke atas (y kecil berada di atas)
    if not (titikTip[1] < titikDip[1] < titikPip[1] < titikMcp[1] < titikPergelangan[1]):
        return False

    kenaikanVertikal = titikMcp[1] - titikTip[1]
    if kenaikanVertikal < (skalaTelapak * _RASIO_NAIK_MIN_JARI):
        return False

    jarakMcpTip = _jarak2DAspek(titikMcp, titikTip, rasioAspek)
    if not math.isfinite(jarakMcpTip) or jarakMcpTip <= _BATAS_JARAK_PIP_MIN:
        return False
    if (kenaikanVertikal / jarakMcpTip) < _COS_MIN_ARAH_ATAS_JARI:
        return False

    jarakPip = _jarak2DAspek(titikPip, titikPergelangan, rasioAspek)
    jarakDip = _jarak2DAspek(titikDip, titikPergelangan, rasioAspek)
    jarakTip = _jarak2DAspek(titikTip, titikPergelangan, rasioAspek)
    if not (math.isfinite(jarakPip) and math.isfinite(jarakDip) and math.isfinite(jarakTip)):
        return False
    if jarakPip <= _BATAS_JARAK_PIP_MIN or jarakDip <= _BATAS_JARAK_PIP_MIN:
        return False
    if jarakTip <= (jarakPip * _RASIO_JARI_TERANGKAT_PIP) or jarakTip <= (jarakDip * _RASIO_JARI_TERANGKAT_DIP):
        return False

    vMcpPipX = (titikPip[0] - titikMcp[0]) * rasioAspek
    vMcpPipY = titikPip[1] - titikMcp[1]
    vPipTipX = (titikTip[0] - titikPip[0]) * rasioAspek
    vPipTipY = titikTip[1] - titikPip[1]
    panjangMcpPip = math.hypot(vMcpPipX, vMcpPipY)
    panjangPipTip = math.hypot(vPipTipX, vPipTipY)
    if panjangMcpPip <= _BATAS_JARAK_PIP_MIN or panjangPipTip <= _BATAS_JARAK_PIP_MIN:
        return False
    cosPip = ((vMcpPipX * vPipTipX) + (vMcpPipY * vPipTipY)) / (panjangMcpPip * panjangPipTip)
    if cosPip < _COS_MIN_TERANGKAT_PIP:
        return False

    vPipDipX = (titikDip[0] - titikPip[0]) * rasioAspek
    vPipDipY = titikDip[1] - titikPip[1]
    vDipTipX = (titikTip[0] - titikDip[0]) * rasioAspek
    vDipTipY = titikTip[1] - titikDip[1]
    panjangPipDip = math.hypot(vPipDipX, vPipDipY)
    panjangDipTip = math.hypot(vDipTipX, vDipTipY)
    if panjangPipDip <= _BATAS_JARAK_PIP_MIN or panjangDipTip <= _BATAS_JARAK_PIP_MIN:
        return False
    cosDip = ((vPipDipX * vDipTipX) + (vPipDipY * vDipTipY)) / (panjangPipDip * panjangDipTip)
    return cosDip >= _COS_MIN_TERANGKAT_DIP


def _apakahJempolTerangkatKeAtas(
    pergelangan: Any,
    sendiMcp: Any,
    sendiIp: Any,
    ujungJempol: Any,
    sendiTelunjukMcp: Any,
    sendiKelingkingMcp: Any,
    skalaTelapak: float,
    rasioAspek: float = 1.0,
) -> bool:
    titikPergelangan = _ambilKoordinatTitik(pergelangan)
    titikMcp = _ambilKoordinatTitik(sendiMcp)
    titikIp = _ambilKoordinatTitik(sendiIp)
    titikTip = _ambilKoordinatTitik(ujungJempol)
    titikTelunjukMcp = _ambilKoordinatTitik(sendiTelunjukMcp)
    titikKelingkingMcp = _ambilKoordinatTitik(sendiKelingkingMcp)
    if (
        titikPergelangan is None
        or titikMcp is None
        or titikIp is None
        or titikTip is None
        or titikTelunjukMcp is None
        or titikKelingkingMcp is None
    ):
        return False

    for titik in (
        titikPergelangan,
        titikMcp,
        titikIp,
        titikTip,
        titikTelunjukMcp,
        titikKelingkingMcp,
    ):
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False

    if not math.isfinite(skalaTelapak) or skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return False

    if not (titikTip[1] < titikIp[1] < titikMcp[1] < titikPergelangan[1]):
        return False

    jarakMcpTip = _jarak2DAspek(titikMcp, titikTip, rasioAspek)
    if not math.isfinite(jarakMcpTip) or jarakMcpTip <= _BATAS_JARAK_PIP_MIN:
        return False
    if ((titikMcp[1] - titikTip[1]) / jarakMcpTip) < _COS_MIN_ARAH_ATAS_JEMPOL:
        return False

    jarakTipKeKelingking = _jarak2DAspek(titikTip, titikKelingkingMcp, rasioAspek)
    jarakIpKeKelingking = _jarak2DAspek(titikIp, titikKelingkingMcp, rasioAspek)
    jarakTipKeTelunjuk = _jarak2DAspek(titikTip, titikTelunjukMcp, rasioAspek)
    if not (
        math.isfinite(jarakTipKeKelingking)
        and math.isfinite(jarakIpKeKelingking)
        and math.isfinite(jarakTipKeTelunjuk)
    ):
        return False
    if jarakTipKeKelingking <= (jarakIpKeKelingking * _RASIO_JEMPOL_TERANGKAT_KELINGKING):
        return False
    if jarakTipKeTelunjuk < (skalaTelapak * _RASIO_JEMPOL_TERANGKAT_TELUNJUK):
        return False

    v1x = (titikIp[0] - titikMcp[0]) * rasioAspek
    v1y = titikIp[1] - titikMcp[1]
    v2x = (titikTip[0] - titikIp[0]) * rasioAspek
    v2y = titikTip[1] - titikIp[1]
    panjang1 = math.hypot(v1x, v1y)
    panjang2 = math.hypot(v2x, v2y)
    if panjang1 <= _BATAS_JARAK_PIP_MIN or panjang2 <= _BATAS_JARAK_PIP_MIN:
        return False
    cosSudut = ((v1x * v2x) + (v1y * v2y)) / (panjang1 * panjang2)
    return cosSudut >= _COS_MIN_TERANGKAT_JEMPOL


def _apakahTelapakTerbukaTerangkat(
    titikLandmark: Sequence[Any],
    skalaTelapak: float,
    rasioAspek: float = 1.0,
) -> bool:
    if len(titikLandmark) < 21 or not math.isfinite(skalaTelapak) or skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return False

    titikPergelangan = _ambilKoordinatTitik(titikLandmark[0])
    if titikPergelangan is None or not (math.isfinite(titikPergelangan[0]) and math.isfinite(titikPergelangan[1])):
        return False

    titikMcpDaftar: dict[int, tuple[float, float, float]] = {}
    for indeksMcp in (5, 9, 13, 17):
        titikMcp = _ambilKoordinatTitik(titikLandmark[indeksMcp])
        if titikMcp is None or not (math.isfinite(titikMcp[0]) and math.isfinite(titikMcp[1])):
            return False
        if titikMcp[1] >= titikPergelangan[1]:
            return False
        titikMcpDaftar[indeksMcp] = titikMcp

    # pastikan orientasi telapak cukup tegak ke atas bukan miring atau menunduk
    if ((titikPergelangan[1] - titikMcpDaftar[9][1]) / skalaTelapak) < _COS_MIN_TELAPAK_TEGAK:
        return False

    return (
        _apakahJariTerangkatKeAtas(
            titikLandmark[0],
            titikLandmark[5],
            titikLandmark[6],
            titikLandmark[7],
            titikLandmark[8],
            skalaTelapak,
            rasioAspek,
        )
        and _apakahJariTerangkatKeAtas(
            titikLandmark[0],
            titikLandmark[9],
            titikLandmark[10],
            titikLandmark[11],
            titikLandmark[12],
            skalaTelapak,
            rasioAspek,
        )
        and _apakahJariTerangkatKeAtas(
            titikLandmark[0],
            titikLandmark[13],
            titikLandmark[14],
            titikLandmark[15],
            titikLandmark[16],
            skalaTelapak,
            rasioAspek,
        )
        and _apakahJariTerangkatKeAtas(
            titikLandmark[0],
            titikLandmark[17],
            titikLandmark[18],
            titikLandmark[19],
            titikLandmark[20],
            skalaTelapak,
            rasioAspek,
        )
        and _apakahJempolTerangkatKeAtas(
            titikLandmark[0],
            titikLandmark[2],
            titikLandmark[3],
            titikLandmark[4],
            titikLandmark[5],
            titikLandmark[17],
            skalaTelapak,
            rasioAspek,
        )
    )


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


def _apakahTanganMenggenggam(
    titikLandmark: Sequence[Any],
    skalaTelapak: float,
    telunjukLurus: bool,
    tengahLurus: bool,
    manisLurus: bool,
    kelingkingLurus: bool,
    rasioAspek: float = 1.0,
) -> bool:
    if telunjukLurus or tengahLurus or manisLurus or kelingkingLurus:
        return False
    if len(titikLandmark) < 21:
        return False

    titikTerpilih: dict[int, tuple[float, float, float]] = {}
    for indeks in (0, 4, 5, 6, 8, 10, 11, 12, 14, 16, 17, 18, 20):
        titik = _ambilKoordinatTitik(titikLandmark[indeks])
        if titik is None or not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False
        titikTerpilih[indeks] = titik

    lebarTelapak = _jarak2DAspek(titikTerpilih[5], titikTerpilih[17], rasioAspek)
    skalaEfektif = max(skalaTelapak, lebarTelapak) if math.isfinite(lebarTelapak) else skalaTelapak
    if not math.isfinite(skalaEfektif) or skalaEfektif <= _BATAS_SKALA_TELAPAK_MIN:
        return False

    pergelangan = titikTerpilih[0]
    for indeksPip, indeksTip in ((6, 8), (10, 12), (14, 16), (18, 20)):
        jarakPip = _jarak2DAspek(titikTerpilih[indeksPip], pergelangan, rasioAspek)
        jarakTip = _jarak2DAspek(titikTerpilih[indeksTip], pergelangan, rasioAspek)
        rasioMaks = _RASIO_KEPAL_TELUNJUK_PIP if indeksTip == 8 else _RASIO_KEPAL_TIP_PIP
        if jarakTip > (jarakPip * rasioMaks):
            return False

    jarakTelunjukTengah = _jarak2DAspek(titikTerpilih[8], titikTerpilih[12], rasioAspek)
    jarakTelunjukWrist = _jarak2DAspek(titikTerpilih[8], pergelangan, rasioAspek)
    jarakTengahWrist = _jarak2DAspek(titikTerpilih[12], pergelangan, rasioAspek)
    jarakTelunjukMcpWrist = _jarak2DAspek(titikTerpilih[5], pergelangan, rasioAspek)

    # telunjuk menekuk yang menyentuh jempol jauh di depan jari tengah adalah cubit, bukan kepalan
    # telunjuk yang menjulur jauh sekali juga bukan kepalan walau jempol terbuka, misalnya menunjuk ke kamera
    jempolMenyentuhTelunjuk = _jarak2DAspek(titikTerpilih[4], titikTerpilih[8], rasioAspek) <= (
        skalaTelapak * _RASIO_CUBIT_MENEKUK_JEMPOL
    )
    rasioMenjulur = (
        _RASIO_CUBIT_MENEKUK_TERHADAP_TENGAH if jempolMenyentuhTelunjuk else _RASIO_TELUNJUK_JAUH_DARI_TENGAH
    )
    if (
        jarakTelunjukWrist >= (jarakTengahWrist * rasioMenjulur)
        and jarakTelunjukTengah >= (skalaTelapak * _RASIO_CUBIT_MENEKUK_JARAK_TENGAH)
    ):
        return False

    # bedakan kepalan penuh (telunjuk sejajar kepalan atau jempol menutup telapak) dari cubit klik kiri
    barisanKepalRapat = (
        jarakTelunjukTengah <= (skalaEfektif * _RASIO_KEPAL_JARAK_TELUNJUK_TENGAH)
        and jarakTelunjukWrist <= (jarakTengahWrist * _RASIO_KEPAL_TELUNJUK_TERHADAP_TENGAH)
    )
    jarakJempolKeTengah = min(
        _jarak2DAspek(titikTerpilih[4], titikTerpilih[10], rasioAspek),
        _jarak2DAspek(titikTerpilih[4], titikTerpilih[11], rasioAspek),
    )
    jempolMelintangKepal = (
        jarakTelunjukWrist <= (jarakTelunjukMcpWrist * _RASIO_KEPAL_TELUNJUK_MCP)
        and jarakJempolKeTengah <= (skalaEfektif * _RASIO_KEPAL_JEMPOL_TENGAH)
    )
    # cubit depan sejati (ujung telunjuk dan jempol menjulur bersama ke depan kamera) bukan kepalan
    if (
        math.isfinite(titikTerpilih[8][2])
        and math.isfinite(titikTerpilih[5][2])
        and math.isfinite(titikTerpilih[12][2])
        and math.isfinite(titikTerpilih[4][2])
        and ((titikTerpilih[5][2] - titikTerpilih[8][2]) * rasioAspek) > (skalaEfektif * 0.22)
        and ((titikTerpilih[12][2] - titikTerpilih[8][2]) * rasioAspek) > (skalaEfektif * 0.20)
        and _jarak2DAspek(titikTerpilih[4], titikTerpilih[8], rasioAspek) <= (skalaEfektif * 0.25)
        and (abs(titikTerpilih[4][2] - titikTerpilih[8][2]) * rasioAspek) <= (skalaEfektif * 0.15)
    ):
        return False

    jarakTelunjukKeMcp = _jarak2DAspek(titikTerpilih[8], titikTerpilih[5], rasioAspek)
    telunjukMelipatKeTelapak = (
        jarakTelunjukWrist <= (jarakTelunjukMcpWrist * _RASIO_KEPAL_TELUNJUK_MCP)
        and jarakTelunjukKeMcp <= (skalaEfektif * _RASIO_KEPAL_TELUNJUK_KE_MCP)
    )
    jarakJempolPipTelunjuk = _jarak2DAspek(titikTerpilih[4], titikTerpilih[6], rasioAspek)
    jarakJempolUjungTelunjuk = _jarak2DAspek(titikTerpilih[4], titikTerpilih[8], rasioAspek)
    jempolMenutupTelunjuk = (
        jarakJempolPipTelunjuk <= (skalaEfektif * _RASIO_KEPAL_JEMPOL_PIP_TELUNJUK)
        and jarakJempolPipTelunjuk <= (jarakJempolUjungTelunjuk * 1.05)
    )
    return (
        barisanKepalRapat
        or telunjukMelipatKeTelapak
        or jempolMelintangKepal
        or jempolMenutupTelunjuk
    )


def hitungStatusJari(
    titikLandmark: Sequence[tuple[float, float, float]],
    rasioAspek: float = 1.0,
    statusSebelumnya: StatusJari | None = None,
) -> StatusJari:
    if len(titikLandmark) < 21:
        return StatusJari(
            telunjukLurus=False,
            tengahLurus=False,
            manisLurus=False,
            kelingkingLurus=False,
            jempolLurus=False,
            telapakTerangkat=False,
            menggenggam=False,
        )

    pergelangan = titikLandmark[0]
    titikPergelangan = _ambilKoordinatTitik(pergelangan)
    titikTengahMcp = _ambilKoordinatTitik(titikLandmark[9])
    if (
        titikPergelangan is not None
        and titikTengahMcp is not None
        and math.isfinite(titikPergelangan[0])
        and math.isfinite(titikPergelangan[1])
        and math.isfinite(titikTengahMcp[0])
        and math.isfinite(titikTengahMcp[1])
    ):
        panjangTelapak = _jarak2DAspek(titikTengahMcp, titikPergelangan, rasioAspek)
    else:
        panjangTelapak = 0.0

    titikTelunjukMcp = _ambilKoordinatTitik(titikLandmark[5])
    titikKelingkingMcp = _ambilKoordinatTitik(titikLandmark[17])
    if (
        titikTelunjukMcp is not None
        and titikKelingkingMcp is not None
        and math.isfinite(titikTelunjukMcp[0])
        and math.isfinite(titikTelunjukMcp[1])
        and math.isfinite(titikKelingkingMcp[0])
        and math.isfinite(titikKelingkingMcp[1])
    ):
        lebarTelapak = _jarak2DAspek(titikTelunjukMcp, titikKelingkingMcp, rasioAspek)
    else:
        lebarTelapak = 0.0

    # gunakan ukuran terbesar antara panjang dan lebar telapak agar konsisten saat tangan miring
    skalaTelapak = max(panjangTelapak, lebarTelapak)

    telunjukLurus = _apakahJariLurus(
        pergelangan, titikLandmark[5], titikLandmark[6], titikLandmark[7], titikLandmark[8], rasioAspek, skalaTelapak,
        statusSebelumnya is not None and statusSebelumnya.telunjukLurus,
    )
    tengahLurus = _apakahJariLurus(
        pergelangan, titikLandmark[9], titikLandmark[10], titikLandmark[11], titikLandmark[12], rasioAspek, skalaTelapak,
        statusSebelumnya is not None and statusSebelumnya.tengahLurus,
    )
    manisLurus = _apakahJariLurus(
        pergelangan, titikLandmark[13], titikLandmark[14], titikLandmark[15], titikLandmark[16], rasioAspek, skalaTelapak,
        statusSebelumnya is not None and statusSebelumnya.manisLurus,
    )
    kelingkingLurus = _apakahJariLurus(
        pergelangan, titikLandmark[17], titikLandmark[18], titikLandmark[19], titikLandmark[20], rasioAspek, skalaTelapak,
        statusSebelumnya is not None and statusSebelumnya.kelingkingLurus,
    )

    return StatusJari(
        telunjukLurus=telunjukLurus,
        tengahLurus=tengahLurus,
        manisLurus=manisLurus,
        kelingkingLurus=kelingkingLurus,
        jempolLurus=_apakahJempolLurus(
            titikLandmark[2],
            titikLandmark[3],
            titikLandmark[4],
            titikLandmark[5],
            titikLandmark[17],
            skalaTelapak,
            rasioAspek,
        ),
        telapakTerangkat=_apakahTelapakTerbukaTerangkat(
            titikLandmark,
            skalaTelapak,
            rasioAspek,
        ),
        menggenggam=_apakahTanganMenggenggam(
            titikLandmark,
            skalaTelapak,
            telunjukLurus,
            tengahLurus,
            manisLurus,
            kelingkingLurus,
            rasioAspek,
        ),
    )


def ekstrakDataTangan(
    titikLandmark: Sequence[tuple[float, float, float]],
    waktuMs: int,
    rasioAspek: float = 1.0,
    statusSebelumnya: StatusJari | None = None,
) -> DataTangan | None:
    if isinstance(rasioAspek, bool) or not isinstance(rasioAspek, (int, float)):
        return None
    rasioFloat = float(rasioAspek)
    if not math.isfinite(rasioFloat) or rasioFloat <= 0.0:
        return None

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

    jarakPergelanganTengah = _jarak2DAspek(daftarTitik[9], daftarTitik[0], rasioFloat)
    if not math.isfinite(jarakPergelanganTengah) or jarakPergelanganTengah <= _BATAS_SKALA_TELAPAK_MIN:
        return None
    lebarTelapak = _jarak2DAspek(daftarTitik[5], daftarTitik[17], rasioFloat)
    skalaTelapak = max(jarakPergelanganTengah, lebarTelapak) if math.isfinite(lebarTelapak) else jarakPergelanganTengah

    statusJari = hitungStatusJari(daftarTitik, rasioFloat, statusSebelumnya)
    return DataTangan(
        titikLandmark=tuple(daftarTitik),
        skalaTelapak=skalaTelapak,
        statusJari=statusJari,
        waktuMs=int(waktuMs),
        rasioAspek=rasioFloat,
    )


def _hitungPusatTelapak(titikLandmark: Sequence[tuple[float, float, float]]) -> tuple[float, float]:
    indeksTelapak = (0, 5, 9, 13, 17)
    rataX = sum(titikLandmark[i][0] for i in indeksTelapak) / len(indeksTelapak)
    rataY = sum(titikLandmark[i][1] for i in indeksTelapak) / len(indeksTelapak)
    return (rataX, rataY)


def _ambilLabelSisiTangan(hasil: Any, indeks: int) -> str | None:
    daftarSisi = getattr(hasil, "handedness", None)
    if not daftarSisi or indeks >= len(daftarSisi):
        return None
    kandidat = daftarSisi[indeks]
    if not kandidat:
        return None
    label = getattr(kandidat[0], "category_name", None)
    return str(label) if label else None


class PelacakTangan:
    # pembungkus HandLandmarker MediaPipe Tasks mode VIDEO dengan kunci 1 tangan pertama
    def __init__(
        self,
        pathModel: Path,
        minDeteksi: float = 0.6,
        minHadir: float = 0.6,
        minLacak: float = 0.6,
        detector: Any = None,
        batasFrameLepasKunci: int = 5,
        jarakMaksKunciTangan: float = 0.35,
        maksTangan: int = 1,
    ) -> None:
        self._minDeteksi = _validasiConfidence("minDeteksi", minDeteksi)
        self._minHadir = _validasiConfidence("minHadir", minHadir)
        self._minLacak = _validasiConfidence("minLacak", minLacak)
        if isinstance(batasFrameLepasKunci, bool) or not isinstance(batasFrameLepasKunci, int) or batasFrameLepasKunci <= 0:
            raise ValueError("batasFrameLepasKunci harus berupa bilangan bulat positif")
        if (
            isinstance(jarakMaksKunciTangan, bool)
            or not isinstance(jarakMaksKunciTangan, (int, float))
            or not math.isfinite(jarakMaksKunciTangan)
            or jarakMaksKunciTangan <= 0.0
        ):
            raise ValueError("jarakMaksKunciTangan harus lebih besar dari 0")
        if isinstance(maksTangan, bool) or not isinstance(maksTangan, int) or maksTangan not in (1, 2):
            raise ValueError("maksTangan harus bernilai 1 atau 2")

        self._batasFrameLepasKunci = batasFrameLepasKunci
        self._jarakMaksKunciTangan = float(jarakMaksKunciTangan)
        self._maksTangan = maksTangan
        self._bufferRgb: np.ndarray | None = None
        self._waktuTerakhirMs: int | None = None
        self._pusatTanganTerkunci: tuple[float, float] | None = None
        self._sisiTanganTerkunci: str | None = None
        self._jumlahFrameHilangKunci = 0
        self._statusJariTerkunci: StatusJari | None = None

        if detector is not None:
            self._detector = detector
            return

        pathTarget = Path(pathModel)
        if not pathTarget.is_file():
            raise FileNotFoundError(f"File model pelacak tangan tidak ditemukan: {pathTarget}")

        # muat model lewat buffer bytes sesuai jumlah tangan yang dilacak
        opsi = vision.HandLandmarkerOptions(
            base_options=mpPython.BaseOptions(model_asset_buffer=pathTarget.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=self._maksTangan,
            min_hand_detection_confidence=self._minDeteksi,
            min_hand_presence_confidence=self._minHadir,
            min_tracking_confidence=self._minLacak,
        )
        self._detector = vision.HandLandmarker.create_from_options(opsi)

    @property
    def maksTangan(self) -> int:
        return self._maksTangan

    def _resetKunciTangan(self) -> None:
        self._pusatTanganTerkunci = None
        self._sisiTanganTerkunci = None
        self._jumlahFrameHilangKunci = 0
        self._statusJariTerkunci = None

    def _kunciKeKandidat(self, kandidat: tuple[DataTangan, tuple[float, float], str | None]) -> DataTangan:
        dataTangan, pusatTelapak, sisiTangan = kandidat
        self._pusatTanganTerkunci = pusatTelapak
        if sisiTangan is not None:
            self._sisiTanganTerkunci = sisiTangan
        self._jumlahFrameHilangKunci = 0
        # nilai ulang dengan histeresis hanya untuk tangan yang sedang dikunci
        if self._statusJariTerkunci is not None:
            dataTangan = replace(
                dataTangan,
                statusJari=hitungStatusJari(
                    dataTangan.titikLandmark,
                    dataTangan.rasioAspek,
                    self._statusJariTerkunci,
                ),
            )
        self._statusJariTerkunci = dataTangan.statusJari
        return dataTangan

    def _pilihTanganTerkunci(
        self,
        daftarKandidat: list[tuple[DataTangan, tuple[float, float], str | None]],
        rasioAspek: float,
    ) -> DataTangan | None:
        if self._pusatTanganTerkunci is None:
            if not daftarKandidat:
                return None
            return self._kunciKeKandidat(daftarKandidat[0])

        batasJarak = (
            self._jarakMaksKunciTangan * _FAKTOR_JARAK_SATU_TANGAN
            if len(daftarKandidat) == 1
            else self._jarakMaksKunciTangan
        )
        kandidatCocok: list[tuple[float, float, tuple[DataTangan, tuple[float, float], str | None]]] = []
        for kandidat in daftarKandidat:
            _, pusatTelapak, sisiTangan = kandidat
            jarak = _jarak2DAspek(pusatTelapak, self._pusatTanganTerkunci, rasioAspek)
            if jarak <= batasJarak:
                # bonus kecil menjaga prioritas sisi tangan saat jarak seimbang tanpa kalahkan jarak nyata
                bonusSisi = (
                    _BONUS_SISI_TANGAN
                    if self._sisiTanganTerkunci is not None and sisiTangan == self._sisiTanganTerkunci
                    else 0.0
                )
                skor = jarak - bonusSisi
                kandidatCocok.append((skor, jarak, kandidat))

        if kandidatCocok:
            kandidatCocok.sort(key=lambda item: (item[0], item[1]))
            return self._kunciKeKandidat(kandidatCocok[0][2])

        # tahan kunci beberapa frame sebelum pindah agar tangan kedua tidak langsung merebut fokus
        self._jumlahFrameHilangKunci += 1
        if self._jumlahFrameHilangKunci < self._batasFrameLepasKunci:
            return None

        self._resetKunciTangan()
        if daftarKandidat:
            return self._kunciKeKandidat(daftarKandidat[0])
        return None

    def deteksiMentah(self, frameBgr: Any, waktuMs: int) -> tuple[Any, int, float] | None:
        if self._detector is None or frameBgr is None or getattr(frameBgr, "size", 0) == 0:
            return None

        bentuk = getattr(frameBgr, "shape", ())
        rasioAspek = float(bentuk[1]) / float(bentuk[0]) if len(bentuk) >= 2 and bentuk[0] > 0 else 1.0

        tinggiFrame = int(bentuk[0]) if len(bentuk) >= 2 else 0
        lebarFrame = int(bentuk[1]) if len(bentuk) >= 2 else 0
        if tinggiFrame > 0 and lebarFrame > 0 and hasattr(frameBgr, "dtype"):
            bentukRgb = (tinggiFrame, lebarFrame, 3)
            if (
                self._bufferRgb is None
                or self._bufferRgb.shape != bentukRgb
                or self._bufferRgb.dtype != frameBgr.dtype
            ):
                self._bufferRgb = np.empty(bentukRgb, dtype=frameBgr.dtype)
            frameRgb = cv2.cvtColor(frameBgr, cv2.COLOR_BGR2RGB, dst=self._bufferRgb)
        else:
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

        return self._detector.detect_for_video(mpImage, waktuKirim), waktuKirim, rasioAspek

    def prosesFrame(self, frameBgr: Any, waktuMs: int) -> DataTangan | None:
        mentah = self.deteksiMentah(frameBgr, waktuMs)
        if mentah is None:
            return None
        return self.prosesHasilDeteksi(*mentah)

    def prosesHasilDeteksi(self, hasil: Any, waktuKirim: int, rasioAspek: float) -> DataTangan | None:
        # terpisah dari kamera agar rekaman landmark bisa diputar ulang lewat jalur yang sama
        daftarTangan = getattr(hasil, "hand_landmarks", None) or []

        daftarKandidat: list[tuple[DataTangan, tuple[float, float], str | None]] = []
        for indeks, tanganMentah in enumerate(daftarTangan):
            dataTangan = ekstrakDataTangan(tanganMentah, waktuKirim, rasioAspek)
            if dataTangan is None:
                continue
            pusatTelapak = _hitungPusatTelapak(dataTangan.titikLandmark)
            sisiTangan = _ambilLabelSisiTangan(hasil, indeks)
            daftarKandidat.append((dataTangan, pusatTelapak, sisiTangan))

        return self._pilihTanganTerkunci(daftarKandidat, rasioAspek)

    def tutup(self) -> None:
        self._resetKunciTangan()
        self._bufferRgb = None
        if self._detector is not None:
            if hasattr(self._detector, "close"):
                self._detector.close()
            self._detector = None
