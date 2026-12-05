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

_RASIO_JARI_LURUS = 1.18
_RASIO_TIP_TERHADAP_DIP = 1.02
_COS_MIN_LURUS_PIP = 0.65
_RASIO_JARI_LURUS_3D_PIP = 1.50
_RASIO_JARI_LURUS_3D_DIP = 1.10
_RASIO_JARI_LURUS_3D_MCP = 1.05
_COS_MIN_LURUS_DIP_3D = 0.55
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
_RASIO_KEPAL_TIP_PIP = 1.05
_RASIO_KEPAL_TELUNJUK_PIP = 0.98
_RASIO_KEPAL_JARAK_TELUNJUK_TENGAH = 0.38
_RASIO_KEPAL_TELUNJUK_TERHADAP_TENGAH = 1.18
_RASIO_KEPAL_TELUNJUK_MCP = 1.05
_RASIO_KEPAL_JEMPOL_TENGAH = 0.32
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


def _ekstrakDaftarTitik(titikLandmark: Sequence[Any]) -> list[tuple[float, float, float]] | None:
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
    return daftarTitik


def _hitungSkalaTelapak3D(daftarTitik: Sequence[tuple[float, float, float]]) -> float:
    panjangTelapak = _jarak3DAspek(daftarTitik[9], daftarTitik[0], 1.0)
    lebarTelapak = _jarak3DAspek(daftarTitik[5], daftarTitik[17], 1.0)
    return max(panjangTelapak, lebarTelapak)


def _apakahJariLurus3D(
    pergelangan: Any,
    sendiMcp: Any,
    sendiPip: Any,
    sendiDip: Any,
    ujungJari: Any,
) -> bool:
    # evaluasi kelurusan jari berbasis koordinat 3D agar kebal terhadap arah hadap kamera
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
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1]) and math.isfinite(titik[2])):
            return False

    jarakPipMcp = _jarak3DAspek(titikPip, titikMcp)
    jarakDipMcp = _jarak3DAspek(titikDip, titikMcp)
    jarakTipMcp = _jarak3DAspek(titikTip, titikMcp)
    if jarakPipMcp <= _BATAS_JARAK_PIP_MIN or jarakDipMcp <= _BATAS_JARAK_PIP_MIN:
        return False
    if (
        jarakTipMcp <= (jarakPipMcp * _RASIO_JARI_LURUS_3D_PIP)
        or jarakTipMcp <= (jarakDipMcp * _RASIO_JARI_LURUS_3D_DIP)
    ):
        return False

    jarakMcpWrist = _jarak3DAspek(titikMcp, titikPergelangan)
    jarakTipWrist = _jarak3DAspek(titikTip, titikPergelangan)
    if jarakMcpWrist <= _BATAS_JARAK_PIP_MIN or jarakTipWrist <= (jarakMcpWrist * _RASIO_JARI_LURUS_3D_MCP):
        return False

    v1x = titikPip[0] - titikMcp[0]
    v1y = titikPip[1] - titikMcp[1]
    v1z = titikPip[2] - titikMcp[2]
    v2x = titikTip[0] - titikPip[0]
    v2y = titikTip[1] - titikPip[1]
    v2z = titikTip[2] - titikPip[2]
    panjang1 = math.hypot(v1x, v1y, v1z)
    panjang2 = math.hypot(v2x, v2y, v2z)
    if panjang1 <= _BATAS_JARAK_PIP_MIN or panjang2 <= _BATAS_JARAK_PIP_MIN:
        return False
    cosPip = ((v1x * v2x) + (v1y * v2y) + (v1z * v2z)) / (panjang1 * panjang2)
    if cosPip < _COS_MIN_LURUS_PIP:
        return False

    u1x = titikDip[0] - titikPip[0]
    u1y = titikDip[1] - titikPip[1]
    u1z = titikDip[2] - titikPip[2]
    u2x = titikTip[0] - titikDip[0]
    u2y = titikTip[1] - titikDip[1]
    u2z = titikTip[2] - titikDip[2]
    panjangU1 = math.hypot(u1x, u1y, u1z)
    panjangU2 = math.hypot(u2x, u2y, u2z)
    if panjangU1 <= _BATAS_JARAK_PIP_MIN or panjangU2 <= _BATAS_JARAK_PIP_MIN:
        return False
    cosDip = ((u1x * u2x) + (u1y * u2y) + (u1z * u2z)) / (panjangU1 * panjangU2)
    return cosDip >= _COS_MIN_LURUS_DIP_3D


def _apakahJariLurus(
    pergelangan: Any,
    sendiMcp: Any,
    sendiPip: Any,
    sendiDip: Any,
    ujungJari: Any,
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

    jarakPip = _jarak2DAspek(titikPip, titikPergelangan, rasioAspek)
    jarakDip = _jarak2DAspek(titikDip, titikPergelangan, rasioAspek)
    jarakTip = _jarak2DAspek(titikTip, titikPergelangan, rasioAspek)
    if not (math.isfinite(jarakPip) and math.isfinite(jarakDip) and math.isfinite(jarakTip)):
        return False
    if jarakPip <= _BATAS_JARAK_PIP_MIN or jarakDip <= _BATAS_JARAK_PIP_MIN:
        return False
    if jarakTip <= (jarakPip * _RASIO_JARI_LURUS) or jarakTip <= (jarakDip * _RASIO_TIP_TERHADAP_DIP):
        return False

    # pastikan sendi PIP tidak menekuk agar jari setengah kepal tidak terbaca lurus
    v1x = (titikPip[0] - titikMcp[0]) * rasioAspek
    v1y = titikPip[1] - titikMcp[1]
    v2x = (titikTip[0] - titikPip[0]) * rasioAspek
    v2y = titikTip[1] - titikPip[1]
    panjang1 = math.hypot(v1x, v1y)
    panjang2 = math.hypot(v2x, v2y)
    if panjang1 <= _BATAS_JARAK_PIP_MIN or panjang2 <= _BATAS_JARAK_PIP_MIN:
        return False
    cosSudut = ((v1x * v2x) + (v1y * v2y)) / (panjang1 * panjang2)
    return cosSudut >= _COS_MIN_LURUS_PIP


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
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1]) and math.isfinite(titik[2])):
            return False

    if not math.isfinite(skalaTelapak) or skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return False

    jarakTipKeKelingking = _jarak3DAspek(titikTip, titikKelingkingMcp, rasioAspek)
    jarakIpKeKelingking = _jarak3DAspek(titikIp, titikKelingkingMcp, rasioAspek)
    jarakTipKeTelunjuk = _jarak3DAspek(titikTip, titikTelunjukMcp, rasioAspek)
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
    v1z = (titikIp[2] - titikMcp[2]) * rasioAspek
    v2x = (titikTip[0] - titikIp[0]) * rasioAspek
    v2y = titikTip[1] - titikIp[1]
    v2z = (titikTip[2] - titikIp[2]) * rasioAspek
    panjang1 = math.hypot(v1x, v1y, v1z)
    panjang2 = math.hypot(v2x, v2y, v2z)
    if panjang1 <= _BATAS_JARAK_PIP_MIN or panjang2 <= _BATAS_JARAK_PIP_MIN:
        return False
    cosSudut = ((v1x * v2x) + (v1y * v2y) + (v1z * v2z)) / (panjang1 * panjang2)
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
        if titik is None or not (math.isfinite(titik[0]) and math.isfinite(titik[1]) and math.isfinite(titik[2])):
            return False
        titikTerpilih[indeks] = titik

    lebarTelapak = _jarak3DAspek(titikTerpilih[5], titikTerpilih[17], rasioAspek)
    skalaEfektif = max(skalaTelapak, lebarTelapak) if math.isfinite(lebarTelapak) else skalaTelapak
    if not math.isfinite(skalaEfektif) or skalaEfektif <= _BATAS_SKALA_TELAPAK_MIN:
        return False

    pergelangan = titikTerpilih[0]
    for indeksPip, indeksTip in ((6, 8), (10, 12), (14, 16), (18, 20)):
        jarakPip = _jarak3DAspek(titikTerpilih[indeksPip], pergelangan, rasioAspek)
        jarakTip = _jarak3DAspek(titikTerpilih[indeksTip], pergelangan, rasioAspek)
        rasioMaks = _RASIO_KEPAL_TELUNJUK_PIP if indeksTip == 8 else _RASIO_KEPAL_TIP_PIP
        if jarakTip > (jarakPip * rasioMaks):
            return False

    jarakTelunjukTengah = _jarak3DAspek(titikTerpilih[8], titikTerpilih[12], rasioAspek)
    jarakTelunjukWrist = _jarak3DAspek(titikTerpilih[8], pergelangan, rasioAspek)
    jarakTengahWrist = _jarak3DAspek(titikTerpilih[12], pergelangan, rasioAspek)
    jarakTelunjukMcpWrist = _jarak3DAspek(titikTerpilih[5], pergelangan, rasioAspek)

    # bedakan kepalan penuh (telunjuk sejajar kepalan atau jempol menutup telapak) dari cubit klik kiri
    barisanKepalRapat = (
        jarakTelunjukTengah <= (skalaEfektif * _RASIO_KEPAL_JARAK_TELUNJUK_TENGAH)
        and jarakTelunjukWrist <= (jarakTengahWrist * _RASIO_KEPAL_TELUNJUK_TERHADAP_TENGAH)
    )
    jarakJempolKeTengah = min(
        _jarak3DAspek(titikTerpilih[4], titikTerpilih[10], rasioAspek),
        _jarak3DAspek(titikTerpilih[4], titikTerpilih[11], rasioAspek),
    )
    jempolMelintangKepal = (
        jarakTelunjukWrist <= (jarakTelunjukMcpWrist * _RASIO_KEPAL_TELUNJUK_MCP)
        and jarakJempolKeTengah <= (skalaEfektif * _RASIO_KEPAL_JEMPOL_TENGAH)
    )
    return barisanKepalRapat or jempolMelintangKepal


def hitungStatusJari(
    titikLandmark: Sequence[tuple[float, float, float]],
    rasioAspek: float = 1.0,
    titikDunia: Sequence[Any] | None = None,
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

    daftarDunia = _ekstrakDaftarTitik(titikDunia) if titikDunia is not None else None
    skalaDunia = _hitungSkalaTelapak3D(daftarDunia) if daftarDunia is not None else 0.0
    pakaiDunia3D = (
        daftarDunia is not None
        and math.isfinite(skalaDunia)
        and skalaDunia > _BATAS_SKALA_TELAPAK_MIN
    )

    if pakaiDunia3D:
        assert daftarDunia is not None
        pergelangan3D = daftarDunia[0]
        telunjukLurus = _apakahJariLurus3D(
            pergelangan3D, daftarDunia[5], daftarDunia[6], daftarDunia[7], daftarDunia[8]
        )
        tengahLurus = _apakahJariLurus3D(
            pergelangan3D, daftarDunia[9], daftarDunia[10], daftarDunia[11], daftarDunia[12]
        )
        manisLurus = _apakahJariLurus3D(
            pergelangan3D, daftarDunia[13], daftarDunia[14], daftarDunia[15], daftarDunia[16]
        )
        kelingkingLurus = _apakahJariLurus3D(
            pergelangan3D, daftarDunia[17], daftarDunia[18], daftarDunia[19], daftarDunia[20]
        )
        jempolLurus = _apakahJempolLurus(
            daftarDunia[2],
            daftarDunia[3],
            daftarDunia[4],
            daftarDunia[5],
            daftarDunia[17],
            skalaDunia,
            1.0,
        )
        menggenggam = _apakahTanganMenggenggam(
            daftarDunia,
            skalaDunia,
            telunjukLurus,
            tengahLurus,
            manisLurus,
            kelingkingLurus,
            1.0,
        )
    else:
        telunjukLurus = _apakahJariLurus(
            pergelangan, titikLandmark[5], titikLandmark[6], titikLandmark[7], titikLandmark[8], rasioAspek
        )
        tengahLurus = _apakahJariLurus(
            pergelangan, titikLandmark[9], titikLandmark[10], titikLandmark[11], titikLandmark[12], rasioAspek
        )
        manisLurus = _apakahJariLurus(
            pergelangan, titikLandmark[13], titikLandmark[14], titikLandmark[15], titikLandmark[16], rasioAspek
        )
        kelingkingLurus = _apakahJariLurus(
            pergelangan, titikLandmark[17], titikLandmark[18], titikLandmark[19], titikLandmark[20], rasioAspek
        )
        jempolLurus = _apakahJempolLurus(
            titikLandmark[2],
            titikLandmark[3],
            titikLandmark[4],
            titikLandmark[5],
            titikLandmark[17],
            skalaTelapak,
            rasioAspek,
        )
        menggenggam = _apakahTanganMenggenggam(
            titikLandmark,
            skalaTelapak,
            telunjukLurus,
            tengahLurus,
            manisLurus,
            kelingkingLurus,
            rasioAspek,
        )

    return StatusJari(
        telunjukLurus=telunjukLurus,
        tengahLurus=tengahLurus,
        manisLurus=manisLurus,
        kelingkingLurus=kelingkingLurus,
        jempolLurus=jempolLurus,
        telapakTerangkat=_apakahTelapakTerbukaTerangkat(
            titikLandmark,
            skalaTelapak,
            rasioAspek,
        ),
        menggenggam=menggenggam,
    )


def ekstrakDataTangan(
    titikLandmark: Sequence[tuple[float, float, float]],
    waktuMs: int,
    rasioAspek: float = 1.0,
    titikDuniaMentah: Sequence[Any] | None = None,
) -> DataTangan | None:
    if isinstance(rasioAspek, bool) or not isinstance(rasioAspek, (int, float)):
        return None
    rasioFloat = float(rasioAspek)
    if not math.isfinite(rasioFloat) or rasioFloat <= 0.0:
        return None

    daftarTitik = _ekstrakDaftarTitik(titikLandmark)
    if daftarTitik is None:
        return None

    jarakPergelanganTengah = _jarak2DAspek(daftarTitik[9], daftarTitik[0], rasioFloat)
    if not math.isfinite(jarakPergelanganTengah) or jarakPergelanganTengah <= _BATAS_SKALA_TELAPAK_MIN:
        return None
    lebarTelapak = _jarak2DAspek(daftarTitik[5], daftarTitik[17], rasioFloat)
    skalaTelapak = max(jarakPergelanganTengah, lebarTelapak) if math.isfinite(lebarTelapak) else jarakPergelanganTengah

    titikDuniaTuple: tuple[tuple[float, float, float], ...] | None = None
    skalaTelapakDunia: float | None = None
    if titikDuniaMentah is not None:
        daftarDunia = _ekstrakDaftarTitik(titikDuniaMentah)
        if daftarDunia is not None:
            skalaDunia = _hitungSkalaTelapak3D(daftarDunia)
            if math.isfinite(skalaDunia) and skalaDunia > _BATAS_SKALA_TELAPAK_MIN:
                titikDuniaTuple = tuple(daftarDunia)
                skalaTelapakDunia = skalaDunia

    statusJari = hitungStatusJari(daftarTitik, rasioFloat, titikDunia=titikDuniaTuple)
    return DataTangan(
        titikLandmark=tuple(daftarTitik),
        skalaTelapak=skalaTelapak,
        statusJari=statusJari,
        waktuMs=int(waktuMs),
        rasioAspek=rasioFloat,
        titikDunia=titikDuniaTuple,
        skalaTelapakDunia=skalaTelapakDunia,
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

        self._batasFrameLepasKunci = batasFrameLepasKunci
        self._jarakMaksKunciTangan = float(jarakMaksKunciTangan)
        self._waktuTerakhirMs: int | None = None
        self._pusatTanganTerkunci: tuple[float, float] | None = None
        self._sisiTanganTerkunci: str | None = None
        self._jumlahFrameHilangKunci = 0

        if detector is not None:
            self._detector = detector
            return

        pathTarget = Path(pathModel)
        if not pathTarget.is_file():
            raise FileNotFoundError(f"File model pelacak tangan tidak ditemukan: {pathTarget}")

        # muat model lewat buffer bytes dan lacak hingga 2 tangan untuk penguncian internal
        opsi = vision.HandLandmarkerOptions(
            base_options=mpPython.BaseOptions(model_asset_buffer=pathTarget.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=self._minDeteksi,
            min_hand_presence_confidence=self._minHadir,
            min_tracking_confidence=self._minLacak,
        )
        self._detector = vision.HandLandmarker.create_from_options(opsi)

    def _resetKunciTangan(self) -> None:
        self._pusatTanganTerkunci = None
        self._sisiTanganTerkunci = None
        self._jumlahFrameHilangKunci = 0

    def _kunciKeKandidat(self, kandidat: tuple[DataTangan, tuple[float, float], str | None]) -> DataTangan:
        dataTangan, pusatTelapak, sisiTangan = kandidat
        self._pusatTanganTerkunci = pusatTelapak
        if sisiTangan is not None:
            self._sisiTanganTerkunci = sisiTangan
        self._jumlahFrameHilangKunci = 0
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

    def prosesFrame(self, frameBgr: Any, waktuMs: int) -> DataTangan | None:
        if self._detector is None or frameBgr is None or getattr(frameBgr, "size", 0) == 0:
            return None

        bentuk = getattr(frameBgr, "shape", ())
        rasioAspek = float(bentuk[1]) / float(bentuk[0]) if len(bentuk) >= 2 and bentuk[0] > 0 else 1.0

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
        daftarTangan = getattr(hasil, "hand_landmarks", None) or []
        daftarDunia = getattr(hasil, "hand_world_landmarks", None) or []

        daftarKandidat: list[tuple[DataTangan, tuple[float, float], str | None]] = []
        for indeks, tanganMentah in enumerate(daftarTangan):
            duniaMentah = daftarDunia[indeks] if indeks < len(daftarDunia) else None
            dataTangan = ekstrakDataTangan(
                tanganMentah,
                waktuKirim,
                rasioAspek,
                titikDuniaMentah=duniaMentah,
            )
            if dataTangan is None:
                continue
            pusatTelapak = _hitungPusatTelapak(dataTangan.titikLandmark)
            sisiTangan = _ambilLabelSisiTangan(hasil, indeks)
            daftarKandidat.append((dataTangan, pusatTelapak, sisiTangan))

        return self._pilihTanganTerkunci(daftarKandidat, rasioAspek)

    def tutup(self) -> None:
        self._resetKunciTangan()
        if self._detector is not None:
            if hasattr(self._detector, "close"):
                self._detector.close()
            self._detector = None
