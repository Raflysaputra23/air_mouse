import ctypes
from ctypes import wintypes
import math
from typing import Any

import cv2
import numpy as np

from air_mouse.config import ConfigAplikasi
from air_mouse.mesin_gestur import DataTangan, HasilEvaluasi, StatusGestur
from air_mouse.overlay_status_mini import OverlayStatusMini

_NAMA_JENDELA = "Air Mouse HUD"
_FIND_WINDOW_USER32: Any | None = None
_TINGGI_BAR_ATAS = 32
_TINGGI_BAR_BAWAH = 26
_ALPHA_BAR_GELAP = 0.80
_WARNA_BAR_GELAP = (16, 18, 22)
_WARNA_TEKS_TERANG = (248, 250, 252)

_KONEKSI_TANGAN: tuple[tuple[int, int], ...] = (
    (0, 1),
    (0, 5),
    (5, 9),
    (9, 13),
    (13, 17),
    (0, 17),
    (1, 2),
    (2, 3),
    (3, 4),
    (5, 6),
    (6, 7),
    (7, 8),
    (9, 10),
    (10, 11),
    (11, 12),
    (13, 14),
    (14, 15),
    (15, 16),
    (17, 18),
    (18, 19),
    (19, 20),
)

_WARNA_BADGE_STATUS: dict[StatusGestur, tuple[int, int, int]] = {
    StatusGestur.TIDAK_ADA_TANGAN: (55, 55, 60),
    StatusGestur.PAUSE: (45, 40, 145),
    StatusGestur.DIAM: (75, 78, 86),
    StatusGestur.GERAK: (85, 115, 20),
    StatusGestur.SIAP_CUBIT: (15, 95, 155),
    StatusGestur.CUBIT_KIRI_TAHAN: (45, 125, 25),
    StatusGestur.DRAG: (30, 65, 170),
    StatusGestur.CUBIT_KANAN: (155, 75, 45),
    StatusGestur.SCROLL: (140, 100, 20),
}
_WARNA_BADGE_DOUBLE_CLICK = (175, 85, 25)


def _validasiUkuranLayar(nama: str, nilai: int) -> int:
    if isinstance(nilai, bool) or not isinstance(nilai, int) or nilai <= 0:
        raise ValueError(f"{nama} harus berupa bilangan bulat positif")
    return nilai


_CACHE_HWND_JENDELA: dict[str, int] = {}
_CACHE_BAR_GELAP: dict[tuple[int, int, Any], np.ndarray] = {}


def _hapusCacheHwndJendela(namaJendela: str) -> None:
    _CACHE_HWND_JENDELA.pop(namaJendela, None)


def _apakahJendelaDiminimize(namaJendela: str) -> bool:
    global _FIND_WINDOW_USER32
    try:
        if _FIND_WINDOW_USER32 is None:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
            user32.FindWindowW.restype = wintypes.HWND
            user32.IsIconic.argtypes = [wintypes.HWND]
            user32.IsIconic.restype = wintypes.BOOL
            user32.IsWindow.argtypes = [wintypes.HWND]
            user32.IsWindow.restype = wintypes.BOOL
            _FIND_WINDOW_USER32 = user32
        hwnd = _CACHE_HWND_JENDELA.get(namaJendela)
        if not hwnd or not _FIND_WINDOW_USER32.IsWindow(hwnd):
            hwnd = _FIND_WINDOW_USER32.FindWindowW(None, namaJendela)
            if hwnd:
                _CACHE_HWND_JENDELA[namaJendela] = int(hwnd)
            else:
                _CACHE_HWND_JENDELA.pop(namaJendela, None)
                return False
        return bool(_FIND_WINDOW_USER32.IsIconic(hwnd))
    except Exception:
        return False


def _kePikselHud(xNorm: float, yNorm: float, lebarHud: int, tinggiHud: int) -> tuple[int, int]:
    px = max(0, min(lebarHud - 1, round(xNorm * (lebarHud - 1))))
    py = max(0, min(tinggiHud - 1, round(yNorm * (tinggiHud - 1))))
    return (px, py)


def _timpaBarSemiTransparan(
    kanvas: np.ndarray,
    yAwal: int,
    yAkhir: int,
) -> None:
    y0 = max(0, min(kanvas.shape[0], yAwal))
    y1 = max(y0, min(kanvas.shape[0], yAkhir))
    if y1 <= y0:
        return
    potongan = kanvas[y0:y1]
    kunciBuffer = (int(potongan.shape[0]), int(potongan.shape[1]), potongan.dtype)
    lapisanGelap = _CACHE_BAR_GELAP.get(kunciBuffer)
    if lapisanGelap is None:
        if len(_CACHE_BAR_GELAP) >= 8:
            _CACHE_BAR_GELAP.clear()
        lapisanGelap = np.empty_like(potongan)
        lapisanGelap[:] = _WARNA_BAR_GELAP
        _CACHE_BAR_GELAP[kunciBuffer] = lapisanGelap
    cv2.addWeighted(lapisanGelap, _ALPHA_BAR_GELAP, potongan, 1.0 - _ALPHA_BAR_GELAP, 0.0, dst=potongan)


def _warnaGarisCubit(status: StatusGestur) -> tuple[tuple[int, int, int], int]:
    if status == StatusGestur.SIAP_CUBIT:
        return ((0, 220, 255), 2)
    if status == StatusGestur.CUBIT_KIRI_TAHAN:
        return ((80, 255, 80), 3)
    if status == StatusGestur.DRAG:
        return ((0, 120, 255), 3)
    return ((210, 210, 210), 1)


class TampilanHud:
    # jendela preview mini OpenCV di pojok layar untuk memantau active zone dan gestur
    def __init__(
        self,
        config: ConfigAplikasi,
        lebarLayar: int,
        tinggiLayar: int,
        overlayMini: Any | None = None,
    ) -> None:
        self._config = config
        self._lebarLayar = _validasiUkuranLayar("lebarLayar", lebarLayar)
        self._tinggiLayar = _validasiUkuranLayar("tinggiLayar", tinggiLayar)
        self._namaJendela = _NAMA_JENDELA
        self._sedangTampil = bool(config.tampilHudAwal)
        self._jendelaTerbuka = False
        self._inputTerblokir = False
        self._cacheUkuranLegenda: dict[tuple[str, int], tuple[float, int, int]] = {}
        self._cacheUkuranBadge: dict[tuple[str, int], tuple[float, int, int]] = {}
        if overlayMini is not None:
            self._overlayMini = overlayMini
        elif getattr(config, "tampilMiniStatus", True):
            self._overlayMini = OverlayStatusMini(
                self._lebarLayar,
                self._tinggiLayar,
                durasiAktifMs=getattr(config, "durasiPudarMiniStatusMs", 2500),
            )
        else:
            self._overlayMini = None

    def aturInputTerblokir(self, terblokir: bool) -> None:
        self._inputTerblokir = bool(terblokir)

    @property
    def sedangTampil(self) -> bool:
        return self._sedangTampil

    def _gambarActiveZone(self, kanvas: np.ndarray, lebarHud: int, tinggiHud: int) -> None:
        area = self._config.areaAktif
        x1 = max(0, min(lebarHud - 1, round(area.marginKiri * (lebarHud - 1))))
        x2 = max(0, min(lebarHud - 1, round((1.0 - area.marginKanan) * (lebarHud - 1))))
        y1 = max(0, min(tinggiHud - 1, round(area.marginAtas * (tinggiHud - 1))))
        y2 = max(0, min(tinggiHud - 1, round((1.0 - area.marginBawah) * (tinggiHud - 1))))
        # pakai garis ganda gelap-terang agar batas active zone terbaca di latar terang maupun gelap
        cv2.rectangle(kanvas, (x1, y1), (x2, y2), (20, 25, 30), 3)
        cv2.rectangle(kanvas, (x1, y1), (x2, y2), (255, 225, 90), 1)

    def _gambarIndikatorScroll(
        self,
        kanvas: np.ndarray,
        hasil: HasilEvaluasi,
        lebarHud: int,
        tinggiHud: int,
    ) -> None:
        if hasil.anchorScrollY is None or hasil.posisiScrollY is None:
            return

        yMin = _TINGGI_BAR_ATAS + 6
        yMax = max(yMin, tinggiHud - _TINGGI_BAR_BAWAH - 6)

        def _clampY(yNorm: float) -> int:
            yMentah = _kePikselHud(0.5, yNorm, lebarHud, tinggiHud)[1]
            return max(yMin, min(yMax, yMentah))

        x2ActiveZone = max(0, min(lebarHud - 1, round((1.0 - self._config.areaAktif.marginKanan) * (lebarHud - 1))))
        xIndikator = max(18, min(lebarHud - 18, x2ActiveZone - 12))

        yNetral = _clampY(hasil.anchorScrollY)
        yPosisi = _clampY(hasil.posisiScrollY)
        yAtasZona = _clampY(hasil.anchorScrollY - self._config.deadzoneScroll)
        yBawahZona = _clampY(hasil.anchorScrollY + self._config.deadzoneScroll)

        # gambar batas zona netral dan arah panah joystick scroll
        for yGaris in (yAtasZona, yBawahZona):
            cv2.line(kanvas, (xIndikator - 8, yGaris), (xIndikator + 8, yGaris), (20, 25, 30), 3)
            cv2.line(kanvas, (xIndikator - 8, yGaris), (xIndikator + 8, yGaris), (180, 195, 210), 1)
        cv2.line(kanvas, (xIndikator - 10, yNetral), (xIndikator + 10, yNetral), (255, 255, 255), 1)
        cv2.circle(kanvas, (xIndikator, yNetral), 4, (255, 255, 255), -1, cv2.LINE_AA)

        simpangan = abs(hasil.posisiScrollY - hasil.anchorScrollY)
        if simpangan > self._config.deadzoneScroll and yPosisi != yNetral:
            cv2.arrowedLine(
                kanvas,
                (xIndikator, yNetral),
                (xIndikator, yPosisi),
                (0, 225, 255),
                2,
                cv2.LINE_AA,
                tipLength=0.35,
            )
        else:
            cv2.circle(kanvas, (xIndikator, yPosisi), 3, (210, 215, 220), -1, cv2.LINE_AA)

    def _gambarKerangkaTangan(
        self,
        kanvas: np.ndarray,
        dataTangan: DataTangan,
        status: StatusGestur,
        lebarHud: int,
        tinggiHud: int,
    ) -> None:
        titikPiksel = [
            _kePikselHud(titik[0], titik[1], lebarHud, tinggiHud)
            for titik in dataTangan.titikLandmark[:21]
        ]

        for awal, akhir in _KONEKSI_TANGAN:
            cv2.line(kanvas, titikPiksel[awal], titikPiksel[akhir], (195, 210, 220), 1, cv2.LINE_AA)

        warnaCubit, tebalCubit = _warnaGarisCubit(status)
        cv2.line(kanvas, titikPiksel[4], titikPiksel[8], warnaCubit, tebalCubit, cv2.LINE_AA)

        for indeks, koordinat in enumerate(titikPiksel):
            radius = 4 if indeks in (4, 8) else 2
            warnaTitik = warnaCubit if indeks in (4, 8) else (255, 240, 180)
            cv2.circle(kanvas, koordinat, radius, warnaTitik, -1, cv2.LINE_AA)

    def _gambarBarAtasDanBawah(
        self,
        kanvas: np.ndarray,
        hasil: HasilEvaluasi,
        fps: float,
        lebarHud: int,
        tinggiHud: int,
        inputTerblokir: bool = False,
    ) -> None:
        _timpaBarSemiTransparan(kanvas, 0, _TINGGI_BAR_ATAS)
        _timpaBarSemiTransparan(kanvas, tinggiHud - _TINGGI_BAR_BAWAH, tinggiHud)

        font = cv2.FONT_HERSHEY_SIMPLEX
        fpsAman = fps if math.isfinite(fps) and fps >= 0.0 else 0.0
        teksFps = f"{fpsAman:.0f} FPS"
        (lebarFps, tinggiFps), _ = cv2.getTextSize(teksFps, font, 0.48, 1)

        label = hasil.labelHud
        warnaBadge = (
            _WARNA_BADGE_DOUBLE_CLICK
            if label == "DBL-CLICK"
            else _WARNA_BADGE_STATUS.get(hasil.status, (55, 55, 60))
        )
        batasKananBadge = max(32, lebarHud - lebarFps - 20)
        kunciBadge = (label, batasKananBadge)
        ukuranBadge = self._cacheUkuranBadge.get(kunciBadge)
        if ukuranBadge is None:
            skalaBadge = 0.32
            lebarTeksBadge = 0
            tinggiTeksBadge = 0
            for kandidatSkala in (0.45, 0.40, 0.35, 0.32):
                (lebarTeksBadge, tinggiTeksBadge), _ = cv2.getTextSize(label, font, kandidatSkala, 1)
                skalaBadge = kandidatSkala
                if (8 + lebarTeksBadge + 14) <= batasKananBadge:
                    break
            if len(self._cacheUkuranBadge) >= 64:
                self._cacheUkuranBadge.clear()
            ukuranBadge = (skalaBadge, lebarTeksBadge, tinggiTeksBadge)
            self._cacheUkuranBadge[kunciBadge] = ukuranBadge
        else:
            skalaBadge, lebarTeksBadge, tinggiTeksBadge = ukuranBadge
        kananBadge = max(24, min(batasKananBadge, 8 + lebarTeksBadge + 14))
        cv2.rectangle(kanvas, (8, 5), (kananBadge, 27), warnaBadge, -1)
        cv2.putText(
            kanvas,
            label,
            (15, 5 + (22 + tinggiTeksBadge) // 2),
            font,
            skalaBadge,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

        cv2.putText(
            kanvas,
            teksFps,
            (max(8, lebarHud - lebarFps - 10), (32 + tinggiFps) // 2),
            font,
            0.48,
            _WARNA_TEKS_TERANG,
            1,
            cv2.LINE_AA,
        )

        # bilah progres penahanan telapak terbuka menuju PAUSE/RESUME
        if 0.0 < hasil.progresPause <= 1.0:
            lebarProgres = max(1, min(lebarHud, int(round(lebarHud * hasil.progresPause))))
            warnaProgres = (80, 230, 120) if hasil.status == StatusGestur.PAUSE else (0, 225, 255)
            cv2.rectangle(
                kanvas,
                (0, _TINGGI_BAR_ATAS - 3),
                (lebarProgres, _TINGGI_BAR_ATAS),
                warnaProgres,
                -1,
            )

        if inputTerblokir:
            teksLegenda = "Jendela Admin memblokir input (UIPI)"
            warnaLegenda = (0, 220, 255)
        else:
            teksLegenda = "[F8] Pause  [F9] Hide  [F10] Quit"
            warnaLegenda = _WARNA_TEKS_TERANG
        kunciLegenda = (teksLegenda, lebarHud)
        ukuranLegenda = self._cacheUkuranLegenda.get(kunciLegenda)
        if ukuranLegenda is None:
            skalaLegenda = 0.32
            lebarLegenda = 0
            tinggiLegenda = 0
            for kandidatSkala in (0.41, 0.36, 0.32):
                (lebarLegenda, tinggiLegenda), _ = cv2.getTextSize(teksLegenda, font, kandidatSkala, 1)
                skalaLegenda = kandidatSkala
                if lebarLegenda <= (lebarHud - 16):
                    break
            ukuranLegenda = (skalaLegenda, lebarLegenda, tinggiLegenda)
            self._cacheUkuranLegenda[kunciLegenda] = ukuranLegenda
        else:
            skalaLegenda, lebarLegenda, tinggiLegenda = ukuranLegenda
        xLegenda = max(8, (lebarHud - lebarLegenda) // 2)
        yLegenda = tinggiHud - _TINGGI_BAR_BAWAH + (_TINGGI_BAR_BAWAH + tinggiLegenda) // 2
        cv2.putText(
            kanvas,
            teksLegenda,
            (xLegenda, yLegenda),
            font,
            skalaLegenda,
            warnaLegenda,
            1,
            cv2.LINE_AA,
        )

    def gambarOverlay(
        self,
        frameBgr: Any,
        dataTangan: DataTangan | None,
        hasil: HasilEvaluasi,
        fps: float,
        inputTerblokir: bool | None = None,
    ) -> np.ndarray:
        lebarHud = self._config.lebarHud
        tinggiHud = self._config.tinggiHud
        kanvas = cv2.resize(frameBgr, (lebarHud, tinggiHud), interpolation=cv2.INTER_LINEAR)
        statusTerblokir = self._inputTerblokir if inputTerblokir is None else bool(inputTerblokir)

        self._gambarActiveZone(kanvas, lebarHud, tinggiHud)
        if dataTangan is not None and len(dataTangan.titikLandmark) >= 21:
            self._gambarKerangkaTangan(kanvas, dataTangan, hasil.status, lebarHud, tinggiHud)
        if hasil.status == StatusGestur.SCROLL:
            self._gambarIndikatorScroll(kanvas, hasil, lebarHud, tinggiHud)
        self._gambarBarAtasDanBawah(
            kanvas,
            hasil,
            fps,
            lebarHud,
            tinggiHud,
            inputTerblokir=statusTerblokir,
        )
        return kanvas

    def _bukaJendelaJikaPerlu(self) -> None:
        if self._jendelaTerbuka:
            return
        cv2.namedWindow(self._namaJendela, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(self._namaJendela, self._config.lebarHud, self._config.tinggiHud)
        cv2.setWindowProperty(self._namaJendela, cv2.WND_PROP_TOPMOST, 1)
        posX = max(0, self._lebarLayar - self._config.lebarHud - 24)
        posY = max(0, self._tinggiLayar - self._config.tinggiHud - 72)
        cv2.moveWindow(self._namaJendela, posX, posY)
        self._jendelaTerbuka = True

    def _hancurkanJendela(self) -> None:
        _hapusCacheHwndJendela(self._namaJendela)
        if not self._jendelaTerbuka:
            return
        try:
            cv2.destroyWindow(self._namaJendela)
        except cv2.error:
            pass
        self._jendelaTerbuka = False

    def tampilkan(
        self,
        frameBgr: Any,
        dataTangan: DataTangan | None,
        hasil: HasilEvaluasi,
        fps: float,
    ) -> str | None:
        if not self._sedangTampil:
            if self._overlayMini is not None:
                self._overlayMini.perbarui(hasil, inputTerblokir=self._inputTerblokir)
            return None

        if self._overlayMini is not None:
            self._overlayMini.sembunyikan()

        self._bukaJendelaJikaPerlu()
        frameOverlay = self.gambarOverlay(frameBgr, dataTangan, hasil, fps)
        cv2.imshow(self._namaJendela, frameOverlay)
        kodeTombol = cv2.waitKey(1) & 0xFF

        try:
            if cv2.getWindowProperty(self._namaJendela, cv2.WND_PROP_VISIBLE) < 1:
                self._jendelaTerbuka = False
                return "quit"
        except cv2.error:
            self._jendelaTerbuka = False
            return "quit"

        if _apakahJendelaDiminimize(self._namaJendela):
            return "hide"

        if kodeTombol in (ord("h"), ord("H")):
            return "hide"
        if kodeTombol in (ord("q"), ord("Q"), 27):
            return "quit"
        return None

    def toggleTampil(self) -> bool:
        self._sedangTampil = not self._sedangTampil
        if self._sedangTampil:
            if self._overlayMini is not None:
                self._overlayMini.sembunyikan()
        else:
            self._hancurkanJendela()
        return self._sedangTampil

    def tutup(self) -> None:
        self._sedangTampil = False
        self._hancurkanJendela()
        if self._overlayMini is not None:
            self._overlayMini.tutup()
