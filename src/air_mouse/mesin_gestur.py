from dataclasses import dataclass
from enum import Enum
import math

from air_mouse.config import ConfigAplikasi

_BATAS_SKALA_TELAPAK_MIN = 1e-4
_DURASI_BADGE_DOUBLE_CLICK_MS = 500


class StatusGestur(Enum):
    TIDAK_ADA_TANGAN = "TIDAK_ADA_TANGAN"
    PAUSE = "PAUSE"
    GERAK = "GERAK"
    SIAP_CUBIT = "SIAP_CUBIT"
    CUBIT_KIRI_TAHAN = "CUBIT_KIRI_TAHAN"
    DRAG = "DRAG"
    CUBIT_KANAN = "CUBIT_KANAN"
    SCROLL = "SCROLL"


@dataclass(frozen=True)
class StatusJari:
    telunjukLurus: bool
    tengahLurus: bool
    manisLurus: bool
    kelingkingLurus: bool


@dataclass(frozen=True)
class DataTangan:
    titikLandmark: tuple[tuple[float, float, float], ...]
    skalaTelapak: float
    statusJari: StatusJari
    waktuMs: int


@dataclass(frozen=True)
class PindahKursor:
    x: int
    y: int


@dataclass(frozen=True)
class KlikKiri:
    pass


@dataclass(frozen=True)
class MulaiDrag:
    pass


@dataclass(frozen=True)
class LepasDrag:
    pass


@dataclass(frozen=True)
class KlikKanan:
    pass


@dataclass(frozen=True)
class ScrollVertikal:
    deltaTick: int


PerintahAksi = PindahKursor | KlikKiri | MulaiDrag | LepasDrag | KlikKanan | ScrollVertikal


@dataclass(frozen=True)
class HasilEvaluasi:
    status: StatusGestur
    labelHud: str
    daftarPerintah: list[PerintahAksi]
    rasioCubitKiri: float | None
    rasioCubitKanan: float | None


def _jarak2D(titikA: tuple[float, float, float], titikB: tuple[float, float, float]) -> float:
    return math.hypot(titikA[0] - titikB[0], titikA[1] - titikB[1])


def _jarakPx(titikA: tuple[int, int], titikB: tuple[int, int]) -> float:
    return math.hypot(titikA[0] - titikB[0], titikA[1] - titikB[1])


def _apakahDataTanganValid(dataTangan: DataTangan | None) -> bool:
    if dataTangan is None:
        return False
    if not math.isfinite(dataTangan.skalaTelapak) or dataTangan.skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return False
    if len(dataTangan.titikLandmark) < 21:
        return False
    for indeks in (4, 8, 12):
        titik = dataTangan.titikLandmark[indeks]
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False
    return True


def _apakahKepal(statusJari: StatusJari) -> bool:
    return (
        not statusJari.telunjukLurus
        and not statusJari.tengahLurus
        and not statusJari.manisLurus
        and not statusJari.kelingkingLurus
    )


def _apakahPosturScroll(
    statusJari: StatusJari,
    rasioCubitKiri: float,
    rasioCubitKanan: float,
    config: ConfigAplikasi,
) -> bool:
    return (
        statusJari.telunjukLurus
        and statusJari.tengahLurus
        and not statusJari.manisLurus
        and not statusJari.kelingkingLurus
        and rasioCubitKiri > config.ambangCubitMasuk
        and rasioCubitKanan > config.ambangKlikKananMasuk
    )


class MesinGestur:
    # ini state machine murni pengubah gestur tangan menjadi aksi mouse
    def __init__(self, config: ConfigAplikasi) -> None:
        self._config = config
        self._statusSekarang = StatusGestur.TIDAK_ADA_TANGAN
        self._posisiKursorTerakhir: tuple[int, int] | None = None
        self._anchorCubit: tuple[int, int] | None = None
        self._waktuMulaiCubitMs: int | None = None
        self._waktuKlikTerakhirMs: int | None = None
        self._posisiKlikTerakhir: tuple[int, int] | None = None
        self._waktuMulaiBadgeDoubleClickMs: int | None = None
        self._anchorScrollY: float | None = None
        self._waktuMulaiKepalMs: int | None = None
        self._waktuTogglePauseTerakhirMs: int | None = None

    def _resetStateAktif(self, resetRiwayatKlik: bool = False) -> None:
        self._anchorCubit = None
        self._waktuMulaiCubitMs = None
        self._anchorScrollY = None
        self._waktuMulaiKepalMs = None
        if resetRiwayatKlik:
            self._waktuKlikTerakhirMs = None
            self._posisiKlikTerakhir = None
            self._waktuMulaiBadgeDoubleClickMs = None

    def _melewatiCooldownPause(self, waktuMs: int) -> bool:
        if self._waktuTogglePauseTerakhirMs is None:
            return True
        return (waktuMs - self._waktuTogglePauseTerakhirMs) >= self._config.cooldownPauseMs

    def _perbaruiTimerKepal(self, statusJari: StatusJari, waktuMs: int) -> bool:
        if not _apakahKepal(statusJari) or not self._melewatiCooldownPause(waktuMs):
            self._waktuMulaiKepalMs = None
            return False
        if self._waktuMulaiKepalMs is None:
            self._waktuMulaiKepalMs = waktuMs
        return (waktuMs - self._waktuMulaiKepalMs) >= self._config.durasiKepalPauseMs

    def _cocokJendelaDoubleClick(self, posisiLayar: tuple[int, int] | None, waktuMs: int) -> bool:
        if posisiLayar is None or self._waktuKlikTerakhirMs is None or self._posisiKlikTerakhir is None:
            return False
        selisihMs = waktuMs - self._waktuKlikTerakhirMs
        return (
            0 <= selisihMs <= self._config.jedaDoubleClickMs
            and _jarakPx(posisiLayar, self._posisiKlikTerakhir) <= self._config.radiusDoubleClickPx
        )

    def _tentukanLabelHud(self, status: StatusGestur, waktuMs: int) -> str:
        if status == StatusGestur.GERAK and self._waktuMulaiBadgeDoubleClickMs is not None:
            selisihBadge = waktuMs - self._waktuMulaiBadgeDoubleClickMs
            if 0 <= selisihBadge < _DURASI_BADGE_DOUBLE_CLICK_MS:
                return "DBL-CLICK"
            self._waktuMulaiBadgeDoubleClickMs = None
        return status.value

    def _buatHasil(
        self,
        status: StatusGestur,
        daftarPerintah: list[PerintahAksi],
        rasioCubitKiri: float | None,
        rasioCubitKanan: float | None,
        waktuMs: int,
    ) -> HasilEvaluasi:
        # pastikan anchorScrollY di-reset setiap keluar dari state SCROLL
        if status != StatusGestur.SCROLL:
            self._anchorScrollY = None
        self._statusSekarang = status
        return HasilEvaluasi(
            status=status,
            labelHud=self._tentukanLabelHud(status, waktuMs),
            daftarPerintah=daftarPerintah,
            rasioCubitKiri=rasioCubitKiri,
            rasioCubitKanan=rasioCubitKanan,
        )

    def togglePauseManual(self, waktuMs: int) -> list[PerintahAksi]:
        if self._statusSekarang == StatusGestur.PAUSE:
            self._statusSekarang = StatusGestur.TIDAK_ADA_TANGAN
            self._waktuTogglePauseTerakhirMs = waktuMs
            self._waktuMulaiKepalMs = None
            return []

        daftarPerintah: list[PerintahAksi] = (
            [LepasDrag()] if self._statusSekarang == StatusGestur.DRAG else []
        )
        self._resetStateAktif(resetRiwayatKlik=True)
        self._statusSekarang = StatusGestur.PAUSE
        self._waktuTogglePauseTerakhirMs = waktuMs
        return daftarPerintah

    def evaluasi(
        self,
        dataTangan: DataTangan | None,
        posisiLayar: tuple[int, int] | None,
        waktuMs: int,
    ) -> HasilEvaluasi:
        dataValid = _apakahDataTanganValid(dataTangan)
        if dataValid:
            assert dataTangan is not None
            landmark = dataTangan.titikLandmark
            rasioCubitKiri: float | None = _jarak2D(landmark[4], landmark[8]) / dataTangan.skalaTelapak
            rasioCubitKanan: float | None = _jarak2D(landmark[4], landmark[12]) / dataTangan.skalaTelapak
        else:
            rasioCubitKiri = None
            rasioCubitKanan = None

        if self._statusSekarang == StatusGestur.PAUSE:
            if dataValid:
                assert dataTangan is not None
                if self._perbaruiTimerKepal(dataTangan.statusJari, waktuMs):
                    self._waktuMulaiKepalMs = None
                    self._waktuTogglePauseTerakhirMs = waktuMs
                    self._posisiKursorTerakhir = posisiLayar
                    return self._buatHasil(StatusGestur.GERAK, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            else:
                self._waktuMulaiKepalMs = None
            return self._buatHasil(StatusGestur.PAUSE, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        if not dataValid:
            perintah: list[PerintahAksi] = (
                [LepasDrag()] if self._statusSekarang == StatusGestur.DRAG else []
            )
            self._resetStateAktif(resetRiwayatKlik=True)
            self._posisiKursorTerakhir = None
            return self._buatHasil(StatusGestur.TIDAK_ADA_TANGAN, perintah, None, None, waktuMs)

        assert dataTangan is not None
        assert rasioCubitKiri is not None
        assert rasioCubitKanan is not None
        statusJari = dataTangan.statusJari
        landmark = dataTangan.titikLandmark

        # DRAG kebal terhadap kepal-pause agar drag lama tidak terputus
        if self._statusSekarang == StatusGestur.DRAG:
            self._waktuMulaiKepalMs = None
            if rasioCubitKiri >= self._config.ambangCubitKeluar:
                self._anchorCubit = None
                self._waktuMulaiCubitMs = None
                return self._buatHasil(StatusGestur.GERAK, [LepasDrag()], rasioCubitKiri, rasioCubitKanan, waktuMs)
            perintahDrag: list[PerintahAksi] = []
            if posisiLayar is not None:
                self._posisiKursorTerakhir = posisiLayar
                perintahDrag = [PindahKursor(posisiLayar[0], posisiLayar[1])]
            return self._buatHasil(StatusGestur.DRAG, perintahDrag, rasioCubitKiri, rasioCubitKanan, waktuMs)

        if self._statusSekarang == StatusGestur.CUBIT_KIRI_TAHAN:
            self._waktuMulaiKepalMs = None
            if rasioCubitKiri >= self._config.ambangCubitKeluar:
                anchorKlik = self._anchorCubit if self._anchorCubit is not None else posisiLayar
                # cek double click sebelum memperbarui posisi dan waktu klik terakhir
                if (
                    self._waktuKlikTerakhirMs is not None
                    and 0 <= (waktuMs - self._waktuKlikTerakhirMs) <= self._config.jedaDoubleClickMs
                    and (
                        anchorKlik is None
                        or self._posisiKlikTerakhir is None
                        or _jarakPx(anchorKlik, self._posisiKlikTerakhir) <= self._config.radiusDoubleClickPx
                    )
                ):
                    self._waktuMulaiBadgeDoubleClickMs = waktuMs
                self._posisiKlikTerakhir = anchorKlik
                self._waktuKlikTerakhirMs = waktuMs
                self._anchorCubit = None
                self._waktuMulaiCubitMs = None
                return self._buatHasil(StatusGestur.GERAK, [KlikKiri()], rasioCubitKiri, rasioCubitKanan, waktuMs)

            if (
                self._waktuMulaiCubitMs is not None
                and (waktuMs - self._waktuMulaiCubitMs) >= self._config.durasiDragMs
            ):
                self._waktuKlikTerakhirMs = None
                self._posisiKlikTerakhir = None
                self._waktuMulaiBadgeDoubleClickMs = None
                return self._buatHasil(StatusGestur.DRAG, [MulaiDrag()], rasioCubitKiri, rasioCubitKanan, waktuMs)

            return self._buatHasil(StatusGestur.CUBIT_KIRI_TAHAN, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        if self._statusSekarang == StatusGestur.CUBIT_KANAN:
            self._waktuMulaiKepalMs = None
            if rasioCubitKanan >= self._config.ambangKlikKananKeluar:
                return self._buatHasil(StatusGestur.GERAK, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            return self._buatHasil(StatusGestur.CUBIT_KANAN, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        if self._perbaruiTimerKepal(statusJari, waktuMs):
            self._resetStateAktif(resetRiwayatKlik=True)
            self._waktuTogglePauseTerakhirMs = waktuMs
            return self._buatHasil(StatusGestur.PAUSE, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        if rasioCubitKiri <= self._config.ambangCubitMasuk:
            perintahCubit: list[PerintahAksi] = []
            if self._cocokJendelaDoubleClick(posisiLayar, waktuMs):
                assert self._posisiKlikTerakhir is not None
                anchor = self._posisiKlikTerakhir
                if self._statusSekarang != StatusGestur.SIAP_CUBIT or self._anchorCubit != anchor:
                    perintahCubit = [PindahKursor(anchor[0], anchor[1])]
                self._anchorCubit = anchor
                self._posisiKursorTerakhir = anchor
            else:
                if self._statusSekarang == StatusGestur.SIAP_CUBIT and self._anchorCubit is not None:
                    anchor = self._anchorCubit
                elif self._posisiKursorTerakhir is not None:
                    anchor = self._posisiKursorTerakhir
                else:
                    anchor = posisiLayar
                self._anchorCubit = anchor
            self._waktuMulaiCubitMs = waktuMs
            return self._buatHasil(
                StatusGestur.CUBIT_KIRI_TAHAN,
                perintahCubit,
                rasioCubitKiri,
                rasioCubitKanan,
                waktuMs,
            )

        # SCROLL dievaluasi sebelum SIAP_CUBIT agar jari tengah terangkat tidak membekukan kursor
        if _apakahPosturScroll(statusJari, rasioCubitKiri, rasioCubitKanan, self._config):
            self._anchorCubit = None
            self._waktuMulaiCubitMs = None
            self._waktuMulaiBadgeDoubleClickMs = None
            posisiScrollY = (landmark[8][1] + landmark[12][1]) / 2.0
            if self._anchorScrollY is None:
                self._anchorScrollY = posisiScrollY
                return self._buatHasil(StatusGestur.SCROLL, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

            deltaY = posisiScrollY - self._anchorScrollY
            perintahScroll: list[PerintahAksi] = []
            if abs(deltaY) > self._config.deadzoneScroll:
                faktorArah = 1.0 if self._config.invertScroll else -1.0
                deltaTick = round(faktorArah * deltaY * self._config.sensitivitasScroll)
                if deltaTick != 0:
                    perintahScroll = [ScrollVertikal(deltaTick)]
                    self._anchorScrollY = posisiScrollY
            return self._buatHasil(StatusGestur.SCROLL, perintahScroll, rasioCubitKiri, rasioCubitKanan, waktuMs)

        # zona pre-cubit membekukan kursor sebelum jari telunjuk menyentuh jempol
        if rasioCubitKiri <= self._config.ambangPreCubit:
            perintahSiap: list[PerintahAksi] = []
            if self._statusSekarang != StatusGestur.SIAP_CUBIT:
                if self._cocokJendelaDoubleClick(posisiLayar, waktuMs):
                    assert self._posisiKlikTerakhir is not None
                    anchorSiap = self._posisiKlikTerakhir
                    self._anchorCubit = anchorSiap
                    self._posisiKursorTerakhir = anchorSiap
                    perintahSiap = [PindahKursor(anchorSiap[0], anchorSiap[1])]
                else:
                    self._anchorCubit = (
                        self._posisiKursorTerakhir if self._posisiKursorTerakhir is not None else posisiLayar
                    )
            return self._buatHasil(StatusGestur.SIAP_CUBIT, perintahSiap, rasioCubitKiri, rasioCubitKanan, waktuMs)

        if rasioCubitKanan <= self._config.ambangKlikKananMasuk and (
            rasioCubitKiri > self._config.ambangPreCubit or statusJari.telunjukLurus
        ):
            self._anchorCubit = None
            self._waktuMulaiCubitMs = None
            self._waktuMulaiBadgeDoubleClickMs = None
            return self._buatHasil(StatusGestur.CUBIT_KANAN, [KlikKanan()], rasioCubitKiri, rasioCubitKanan, waktuMs)

        self._anchorCubit = None
        self._waktuMulaiCubitMs = None
        perintahGerak: list[PerintahAksi] = []
        if statusJari.telunjukLurus and posisiLayar is not None:
            self._posisiKursorTerakhir = posisiLayar
            perintahGerak = [PindahKursor(posisiLayar[0], posisiLayar[1])]
        return self._buatHasil(StatusGestur.GERAK, perintahGerak, rasioCubitKiri, rasioCubitKanan, waktuMs)
