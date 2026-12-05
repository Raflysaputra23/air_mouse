from dataclasses import dataclass
from enum import Enum
import math

from air_mouse.config import ConfigAplikasi

_BATAS_SKALA_TELAPAK_MIN = 1e-4
_DURASI_BADGE_DOUBLE_CLICK_MS = 500
_BATAS_DT_SCROLL_MS = 150
_AMBANG_AKUMULATOR_SCROLL = 24.0
_MARGIN_LEPAS_DRAG_INSTAN = 0.06
_BATAS_BEDA_Z_CUBIT_LURUS = 0.38
_BATAS_BEDA_Z_CUBIT_MAKS = 0.45
_JENDELA_RIWAYAT_CUBIT_MS = 220
_JENDELA_ROLLBACK_CUBIT_MS = 200
_JENDELA_DETEKSI_MENUTUP_MS = 140
_MAKS_DURASI_FREEZE_MENUTUP_MS = 180
_AMBANG_ZONA_MENUTUP = 0.58
_DELTA_RASIO_MENUTUP = 0.14
_DELTA_RASIO_ROLLBACK = 0.12
_TOLERANSI_PUNCAK_ROLLBACK = 0.06
_BATAS_GESER_TELAPAK_FREEZE = 0.16
_BATAS_GESER_TELAPAK_ROLLBACK = 0.20
_RADIUS_MAKS_ROLLBACK_PX = 240.0
_DURASI_TAHAN_PASCA_KLIK_MS = 110
_AMBANG_BUKA_PASCA_KLIK = 0.65
_COOLDOWN_SCROLL_PASCA_KLIK_KANAN_MS = 300


class StatusGestur(Enum):
    TIDAK_ADA_TANGAN = "TIDAK_ADA_TANGAN"
    PAUSE = "PAUSE"
    DIAM = "DIAM"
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
    jempolLurus: bool = True
    telapakTerangkat: bool = False
    menggenggam: bool = False


@dataclass(frozen=True)
class DataTangan:
    titikLandmark: tuple[tuple[float, float, float], ...]
    skalaTelapak: float
    statusJari: StatusJari
    waktuMs: int
    rasioAspek: float = 1.0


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
    anchorScrollY: float | None = None
    posisiScrollY: float | None = None
    progresPause: float = 0.0


@dataclass(frozen=True)
class _RekamGerak:
    waktuMs: int
    posisiLayar: tuple[int, int]
    rasioCubitKiri: float
    pusatTelapak: tuple[float, float]


def _jarak2DTitik(
    titikA: tuple[float, float],
    titikB: tuple[float, float],
    rasioAspek: float = 1.0,
) -> float:
    return math.hypot((titikA[0] - titikB[0]) * rasioAspek, titikA[1] - titikB[1])


def _hitungPusatTelapakStabil(
    landmark: tuple[tuple[float, float, float], ...],
) -> tuple[float, float]:
    return (
        (landmark[0][0] + landmark[5][0] + landmark[9][0]) / 3.0,
        (landmark[0][1] + landmark[5][1] + landmark[9][1]) / 3.0,
    )


def _jarak2D(
    titikA: tuple[float, float, float],
    titikB: tuple[float, float, float],
    rasioAspek: float = 1.0,
) -> float:
    return math.hypot((titikA[0] - titikB[0]) * rasioAspek, titikA[1] - titikB[1])


def _jarak3D(
    titikA: tuple[float, float, float],
    titikB: tuple[float, float, float],
    rasioAspek: float = 1.0,
) -> float:
    return math.hypot(
        (titikA[0] - titikB[0]) * rasioAspek,
        titikA[1] - titikB[1],
        (titikA[2] - titikB[2]) * rasioAspek,
    )


def _selisihKedalamanNorm(
    titikA: tuple[float, float, float],
    titikB: tuple[float, float, float],
    skalaTelapak: float,
    rasioAspek: float,
) -> float:
    if (
        skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN
        or not math.isfinite(titikA[2])
        or not math.isfinite(titikB[2])
    ):
        return 0.0
    return (abs(titikA[2] - titikB[2]) * rasioAspek) / skalaTelapak


def _apakahTerpisahKedalaman(
    titikJempol: tuple[float, float, float],
    titikUjung: tuple[float, float, float],
    skalaTelapak: float,
    rasioAspek: float,
    jariLurus: bool = False,
) -> bool:
    if (
        skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN
        or not math.isfinite(titikJempol[2])
        or not math.isfinite(titikUjung[2])
    ):
        return False
    # cegah klik/drag palsu saat jari menunjuk jauh di depan jempol ke arah kamera
    if jariLurus:
        majuKeKamera = ((titikJempol[2] - titikUjung[2]) * rasioAspek) / skalaTelapak
        if majuKeKamera > _BATAS_BEDA_Z_CUBIT_LURUS:
            return True
    return _selisihKedalamanNorm(titikJempol, titikUjung, skalaTelapak, rasioAspek) > _BATAS_BEDA_Z_CUBIT_MAKS


def _jarakPx(titikA: tuple[int, int], titikB: tuple[int, int]) -> float:
    return math.hypot(titikA[0] - titikB[0], titikA[1] - titikB[1])


def _apakahDataTanganValid(dataTangan: DataTangan | None) -> bool:
    if dataTangan is None:
        return False
    if not math.isfinite(dataTangan.skalaTelapak) or dataTangan.skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN:
        return False
    if not math.isfinite(dataTangan.rasioAspek) or dataTangan.rasioAspek <= 0.0:
        return False
    if len(dataTangan.titikLandmark) < 21:
        return False
    for indeks in (0, 4, 5, 6, 8, 9, 10, 12):
        titik = dataTangan.titikLandmark[indeks]
        if not (math.isfinite(titik[0]) and math.isfinite(titik[1])):
            return False
    return True


def _apakahPosturGerak(statusJari: StatusJari) -> bool:
    # hanya izinkan kursor bergerak ketika telunjuk saja lurus dan jari lain terlipat
    return (
        statusJari.telunjukLurus
        and not statusJari.tengahLurus
        and not statusJari.manisLurus
        and not statusJari.kelingkingLurus
    )


def _apakahUjungMajuKeKamera(
    titikPangkal: tuple[float, float, float],
    titikUjung: tuple[float, float, float],
    skalaTelapak: float,
    rasioAspek: float,
    ambang: float = 0.18,
) -> bool:
    if (
        skalaTelapak <= _BATAS_SKALA_TELAPAK_MIN
        or not math.isfinite(titikPangkal[2])
        or not math.isfinite(titikUjung[2])
    ):
        return False
    return (((titikPangkal[2] - titikUjung[2]) * rasioAspek) / skalaTelapak) > ambang


def _apakahCubitKiriValid(
    landmark: tuple[tuple[float, float, float], ...],
    rasioAspek: float,
    skalaTelapak: float = 0.0,
    telunjukLurus: bool = False,
) -> bool:
    if _apakahTerpisahKedalaman(
        landmark[4], landmark[8], skalaTelapak, rasioAspek, jariLurus=telunjukLurus
    ):
        return False
    # gunakan jarak 3D hanya bila ujung telunjuk benar-benar maju ke depan kamera agar kepalan tidak ikut lolos
    majuKeKamera = _apakahUjungMajuKeKamera(
        landmark[5], landmark[8], skalaTelapak, rasioAspek, 0.18
    ) and _apakahUjungMajuKeKamera(landmark[6], landmark[8], skalaTelapak, rasioAspek, 0.12)
    jarakFn = _jarak3D if majuKeKamera else _jarak2D
    # pastikan jempol menuju ujung telunjuk dan ujung telunjuk tidak terlipat ke dalam telapak
    jarakUjung = _jarak2D(landmark[4], landmark[8], rasioAspek)
    jarakSendi = jarakFn(landmark[4], landmark[6], rasioAspek)
    if jarakUjung > (jarakSendi * 1.15):
        return False
    jarakTipKeWrist = jarakFn(landmark[8], landmark[0], rasioAspek)
    jarakMcpKeWrist = jarakFn(landmark[5], landmark[0], rasioAspek)
    jarakPipKeWrist = jarakFn(landmark[6], landmark[0], rasioAspek)
    return jarakTipKeWrist > (jarakMcpKeWrist * 0.82) and jarakTipKeWrist >= (jarakPipKeWrist * 0.65)


def _apakahPosturDragValid(
    landmark: tuple[tuple[float, float, float], ...],
    rasioAspek: float,
    skalaTelapak: float = 0.0,
) -> bool:
    if _selisihKedalamanNorm(landmark[4], landmark[8], skalaTelapak, rasioAspek) > 0.40:
        return False
    majuKeKamera = _apakahUjungMajuKeKamera(
        landmark[5], landmark[8], skalaTelapak, rasioAspek, 0.18
    ) and _apakahUjungMajuKeKamera(landmark[6], landmark[8], skalaTelapak, rasioAspek, 0.12)
    jarakFn = _jarak3D if majuKeKamera else _jarak2D
    # pastikan tangan tetap dalam postur cubit jempol-telunjuk bukan tergenggam
    jarakUjung = _jarak2D(landmark[4], landmark[8], rasioAspek)
    jarakSendi = jarakFn(landmark[4], landmark[6], rasioAspek)
    if jarakUjung > (jarakSendi * 1.15):
        return False
    jarakTipKeWrist = jarakFn(landmark[8], landmark[0], rasioAspek)
    jarakMcpKeWrist = jarakFn(landmark[5], landmark[0], rasioAspek)
    jarakPipKeWrist = jarakFn(landmark[6], landmark[0], rasioAspek)
    return jarakTipKeWrist > (jarakMcpKeWrist * 0.82) and jarakTipKeWrist >= (jarakPipKeWrist * 0.65)


def _apakahTengahTerbukaUntukCubit(
    landmark: tuple[tuple[float, float, float], ...],
    rasioAspek: float,
    skalaTelapak: float = 0.0,
) -> bool:
    if _selisihKedalamanNorm(landmark[4], landmark[12], skalaTelapak, rasioAspek) > _BATAS_BEDA_Z_CUBIT_MAKS:
        return False
    # jari tengah tidak terlipat penuh ke dalam telapak agar kepalan tidak memicu klik kanan
    jarakUjung = _jarak3D(landmark[12], landmark[0], rasioAspek)
    jarakSendi = _jarak3D(landmark[10], landmark[0], rasioAspek)
    return jarakUjung > (jarakSendi * 0.88)


def _apakahTelapakTerbuka(statusJari: StatusJari) -> bool:
    return (
        statusJari.telapakTerangkat
        and statusJari.jempolLurus
        and statusJari.telunjukLurus
        and statusJari.tengahLurus
        and statusJari.manisLurus
        and statusJari.kelingkingLurus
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
        and rasioCubitKanan > config.ambangKlikKananKeluar
    )


class MesinGestur:
    # ini state machine murni pengubah gestur tangan menjadi aksi mouse
    def __init__(self, config: ConfigAplikasi) -> None:
        self._config = config
        self._statusSekarang = StatusGestur.TIDAK_ADA_TANGAN
        self._posisiKursorTerakhir: tuple[int, int] | None = None
        self._anchorCubit: tuple[int, int] | None = None
        self._waktuMulaiCubitMs: int | None = None
        self._waktuMulaiLepasDragMs: int | None = None
        self._waktuKlikTerakhirMs: int | None = None
        self._posisiKlikTerakhir: tuple[int, int] | None = None
        self._waktuMulaiBadgeDoubleClickMs: int | None = None
        self._anchorScrollY: float | None = None
        self._waktuScrollTerakhirMs: int | None = None
        self._akumulatorTickScroll: float = 0.0
        self._labelScrollAktif: str = "SCROLL"
        self._waktuMulaiTelapakPauseMs: int | None = None
        self._wajibLepasTelapakPause: bool = False
        self._waktuTogglePauseTerakhirMs: int | None = None
        self._waktuMulaiKonfirmasiCubitKiriMs: int | None = None
        self._waktuMulaiKonfirmasiKlikKananMs: int | None = None
        self._riwayatGerak: list[_RekamGerak] = []
        self._waktuMulaiFreezeMenutupMs: int | None = None
        self._pusatTelapakFreezeMenutup: tuple[float, float] | None = None
        self._rasioMinFreezeMenutup: float | None = None
        self._offsetDrag: tuple[int, int] = (0, 0)
        self._waktuMulaiTahanPascaKlikMs: int | None = None
        self._pusatTelapakPascaKlik: tuple[float, float] | None = None
        self._waktuSelesaiKlikKananMs: int | None = None

    def _resetFreezeMenutup(self) -> None:
        self._waktuMulaiFreezeMenutupMs = None
        self._pusatTelapakFreezeMenutup = None
        self._rasioMinFreezeMenutup = None

    def _resetTahanPascaKlik(self) -> None:
        self._waktuMulaiTahanPascaKlikMs = None
        self._pusatTelapakPascaKlik = None

    def _apakahSedangTahanPascaKlik(
        self,
        rasioCubitKiri: float,
        pusatTelapak: tuple[float, float],
        skalaTelapak: float,
        rasioAspek: float,
        waktuMs: int,
    ) -> bool:
        if self._waktuMulaiTahanPascaKlikMs is None:
            return False
        durasiTahan = max(0, waktuMs - self._waktuMulaiTahanPascaKlikMs)
        batasGeser = skalaTelapak * _BATAS_GESER_TELAPAK_FREEZE
        telapakBergeser = (
            self._pusatTelapakPascaKlik is not None
            and _jarak2DTitik(self._pusatTelapakPascaKlik, pusatTelapak, rasioAspek) > batasGeser
        )
        if (
            durasiTahan >= _DURASI_TAHAN_PASCA_KLIK_MS
            or rasioCubitKiri >= _AMBANG_BUKA_PASCA_KLIK
            or telapakBergeser
        ):
            self._resetTahanPascaKlik()
            return False
        return True

    def _melewatiCooldownScrollPascaKlikKanan(self, waktuMs: int) -> bool:
        if self._waktuSelesaiKlikKananMs is None:
            return True
        if waktuMs < self._waktuSelesaiKlikKananMs:
            self._waktuSelesaiKlikKananMs = None
            return True
        return (waktuMs - self._waktuSelesaiKlikKananMs) >= _COOLDOWN_SCROLL_PASCA_KLIK_KANAN_MS

    def _catatRiwayatGerak(
        self,
        waktuMs: int,
        posisiLayar: tuple[int, int],
        rasioCubitKiri: float,
        pusatTelapak: tuple[float, float],
    ) -> None:
        if self._riwayatGerak and waktuMs < self._riwayatGerak[-1].waktuMs:
            self._riwayatGerak.clear()
        self._riwayatGerak.append(
            _RekamGerak(
                waktuMs=waktuMs,
                posisiLayar=posisiLayar,
                rasioCubitKiri=rasioCubitKiri,
                pusatTelapak=pusatTelapak,
            )
        )
        batasWaktuMs = waktuMs - _JENDELA_RIWAYAT_CUBIT_MS
        self._riwayatGerak = [rekam for rekam in self._riwayatGerak if rekam.waktuMs >= batasWaktuMs]

    def _cariAnchorRollbackCubit(
        self,
        pusatTelapak: tuple[float, float],
        skalaTelapak: float,
        rasioAspek: float,
        rasioCubitKiri: float,
        waktuMs: int,
    ) -> tuple[int, int] | None:
        batasGeser = skalaTelapak * _BATAS_GESER_TELAPAK_ROLLBACK
        kandidat = [
            rekam
            for rekam in self._riwayatGerak
            if 0 <= (waktuMs - rekam.waktuMs) <= _JENDELA_ROLLBACK_CUBIT_MS
            and _jarak2DTitik(rekam.pusatTelapak, pusatTelapak, rasioAspek) <= batasGeser
        ]
        if not kandidat:
            return None

        rasioMaks = max(rekam.rasioCubitKiri for rekam in kandidat)
        if (rasioMaks - rasioCubitKiri) < _DELTA_RASIO_ROLLBACK:
            return None

        ambangPuncak = rasioMaks - _TOLERANSI_PUNCAK_ROLLBACK
        terpilih: _RekamGerak | None = None
        for rekam in reversed(kandidat):
            if rekam.rasioCubitKiri >= ambangPuncak:
                terpilih = rekam
                break
        if terpilih is None:
            return None

        if (
            self._posisiKursorTerakhir is not None
            and _jarakPx(terpilih.posisiLayar, self._posisiKursorTerakhir) > _RADIUS_MAKS_ROLLBACK_PX
        ):
            return None
        return terpilih.posisiLayar

    def _apakahSedangMenutupCubit(
        self,
        landmark: tuple[tuple[float, float, float], ...],
        rasioCubitKiri: float,
        pusatTelapak: tuple[float, float],
        skalaTelapak: float,
        rasioAspek: float,
        waktuMs: int,
        telunjukLurus: bool = False,
    ) -> bool:
        batasGeser = skalaTelapak * _BATAS_GESER_TELAPAK_FREEZE
        if self._waktuMulaiFreezeMenutupMs is not None:
            durasiFreeze = max(0, waktuMs - self._waktuMulaiFreezeMenutupMs)
            telapakBergeser = (
                self._pusatTelapakFreezeMenutup is not None
                and _jarak2DTitik(self._pusatTelapakFreezeMenutup, pusatTelapak, rasioAspek) > batasGeser
            )
            batalCubit = (
                self._rasioMinFreezeMenutup is not None
                and rasioCubitKiri > (self._rasioMinFreezeMenutup + 0.04)
            )
            if (
                durasiFreeze >= _MAKS_DURASI_FREEZE_MENUTUP_MS
                or not _apakahCubitKiriValid(
                    landmark, rasioAspek, skalaTelapak, telunjukLurus=telunjukLurus
                )
                or rasioCubitKiri > _AMBANG_ZONA_MENUTUP
                or batalCubit
                or telapakBergeser
            ):
                self._resetFreezeMenutup()
                return False
            self._rasioMinFreezeMenutup = (
                rasioCubitKiri
                if self._rasioMinFreezeMenutup is None
                else min(self._rasioMinFreezeMenutup, rasioCubitKiri)
            )
            return True

        if (
            self._posisiKursorTerakhir is None
            or not self._riwayatGerak
            or rasioCubitKiri > _AMBANG_ZONA_MENUTUP
            or not _apakahCubitKiriValid(
                landmark, rasioAspek, skalaTelapak, telunjukLurus=telunjukLurus
            )
        ):
            return False

        kandidat = [
            rekam
            for rekam in self._riwayatGerak
            if 0 <= (waktuMs - rekam.waktuMs) <= _JENDELA_DETEKSI_MENUTUP_MS
            and _jarak2DTitik(rekam.pusatTelapak, pusatTelapak, rasioAspek) <= batasGeser
        ]
        if not kandidat:
            return False

        rasioPuncak = max(rekam.rasioCubitKiri for rekam in kandidat)
        if (rasioPuncak - rasioCubitKiri) >= _DELTA_RASIO_MENUTUP and rasioCubitKiri < (
            self._riwayatGerak[-1].rasioCubitKiri - 0.02
        ):
            self._waktuMulaiFreezeMenutupMs = waktuMs
            self._pusatTelapakFreezeMenutup = pusatTelapak
            self._rasioMinFreezeMenutup = rasioCubitKiri
            return True
        return False

    def _resetScroll(self) -> None:
        self._anchorScrollY = None
        self._waktuScrollTerakhirMs = None
        self._akumulatorTickScroll = 0.0
        self._labelScrollAktif = "SCROLL"

    def _resetStateAktif(self, resetRiwayatKlik: bool = False) -> None:
        self._anchorCubit = None
        self._waktuMulaiCubitMs = None
        self._waktuMulaiLepasDragMs = None
        self._resetScroll()
        self._waktuMulaiTelapakPauseMs = None
        self._wajibLepasTelapakPause = False
        self._waktuMulaiKonfirmasiCubitKiriMs = None
        self._waktuMulaiKonfirmasiKlikKananMs = None
        self._offsetDrag = (0, 0)
        self._waktuSelesaiKlikKananMs = None
        self._resetTahanPascaKlik()
        self._resetFreezeMenutup()
        self._riwayatGerak.clear()
        if resetRiwayatKlik:
            self._waktuKlikTerakhirMs = None
            self._posisiKlikTerakhir = None
            self._waktuMulaiBadgeDoubleClickMs = None

    def _melewatiCooldownPause(self, waktuMs: int) -> bool:
        if self._waktuTogglePauseTerakhirMs is None:
            return True
        return (waktuMs - self._waktuTogglePauseTerakhirMs) >= self._config.cooldownPauseMs

    def _perbaruiTimerTelapakPause(
        self,
        dataTangan: DataTangan,
        rasioCubitKiri: float,
        rasioCubitKanan: float,
        waktuMs: int,
    ) -> tuple[bool, float]:
        landmark = dataTangan.titikLandmark
        telapakTerangkatValid = (
            _apakahTelapakTerbuka(dataTangan.statusJari)
            and (landmark[9][1] < landmark[0][1])
            and (rasioCubitKiri > self._config.ambangPreCubit)
            and (rasioCubitKanan > self._config.ambangKlikKananMasuk)
        )
        if not telapakTerangkatValid:
            self._waktuMulaiTelapakPauseMs = None
            self._wajibLepasTelapakPause = False
            return (False, 0.0)
        if self._wajibLepasTelapakPause or not self._melewatiCooldownPause(waktuMs):
            self._waktuMulaiTelapakPauseMs = None
            return (False, 0.0)
        if self._waktuMulaiTelapakPauseMs is None:
            self._waktuMulaiTelapakPauseMs = waktuMs
        durasiMs = max(0, waktuMs - self._waktuMulaiTelapakPauseMs)
        targetMs = self._config.durasiPauseTelapakMs
        if targetMs <= 0:
            return (True, 1.0)
        progres = min(1.0, durasiMs / targetMs)
        return (durasiMs >= targetMs, progres)

    def _cocokJendelaDoubleClick(self, posisiLayar: tuple[int, int] | None, waktuMs: int) -> bool:
        if posisiLayar is None or self._waktuKlikTerakhirMs is None or self._posisiKlikTerakhir is None:
            return False
        selisihMs = waktuMs - self._waktuKlikTerakhirMs
        return (
            0 <= selisihMs <= self._config.jedaDoubleClickMs
            and _jarakPx(posisiLayar, self._posisiKlikTerakhir) <= self._config.radiusDoubleClickPx
        )

    def _tentukanLabelHud(self, status: StatusGestur, waktuMs: int) -> str:
        if status == StatusGestur.SCROLL:
            return self._labelScrollAktif
        if status in (StatusGestur.GERAK, StatusGestur.DIAM) and self._waktuMulaiBadgeDoubleClickMs is not None:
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
        anchorScrollY: float | None = None,
        posisiScrollY: float | None = None,
        progresPause: float = 0.0,
    ) -> HasilEvaluasi:
        # pastikan seluruh state scroll di-reset setiap keluar dari state SCROLL
        if status != StatusGestur.SCROLL:
            self._resetScroll()
        self._statusSekarang = status
        return HasilEvaluasi(
            status=status,
            labelHud=self._tentukanLabelHud(status, waktuMs),
            daftarPerintah=daftarPerintah,
            rasioCubitKiri=rasioCubitKiri,
            rasioCubitKanan=rasioCubitKanan,
            anchorScrollY=anchorScrollY,
            posisiScrollY=posisiScrollY,
            progresPause=progresPause,
        )

    def togglePauseManual(self, waktuMs: int) -> list[PerintahAksi]:
        if self._statusSekarang == StatusGestur.PAUSE:
            self._statusSekarang = StatusGestur.TIDAK_ADA_TANGAN
            self._waktuTogglePauseTerakhirMs = waktuMs
            self._waktuMulaiTelapakPauseMs = None
            self._wajibLepasTelapakPause = False
            self._posisiKursorTerakhir = None
            return []

        daftarPerintah: list[PerintahAksi] = (
            [LepasDrag()] if self._statusSekarang == StatusGestur.DRAG else []
        )
        self._resetStateAktif(resetRiwayatKlik=True)
        self._statusSekarang = StatusGestur.PAUSE
        self._waktuTogglePauseTerakhirMs = waktuMs
        return daftarPerintah

    def _masukAtauPertahankanSiapCubit(
        self,
        posisiLayar: tuple[int, int] | None,
        waktuMs: int,
        rasioCubitKiri: float,
        rasioCubitKanan: float,
        pusatTelapak: tuple[float, float],
        skalaTelapak: float,
        rasioAspek: float,
    ) -> HasilEvaluasi:
        perintahSiap: list[PerintahAksi] = []
        if self._statusSekarang != StatusGestur.SIAP_CUBIT:
            anchorRollback = self._cariAnchorRollbackCubit(
                pusatTelapak,
                skalaTelapak,
                rasioAspek,
                rasioCubitKiri,
                waktuMs,
            )
            posisiReferensi = anchorRollback if anchorRollback is not None else posisiLayar
            if self._cocokJendelaDoubleClick(posisiReferensi, waktuMs):
                assert self._posisiKlikTerakhir is not None
                anchorSiap = self._posisiKlikTerakhir
                self._anchorCubit = anchorSiap
                self._posisiKursorTerakhir = anchorSiap
                perintahSiap = [PindahKursor(anchorSiap[0], anchorSiap[1])]
            elif anchorRollback is not None:
                self._anchorCubit = anchorRollback
                if self._posisiKursorTerakhir is not None and anchorRollback != self._posisiKursorTerakhir:
                    perintahSiap = [PindahKursor(anchorRollback[0], anchorRollback[1])]
                self._posisiKursorTerakhir = anchorRollback
            else:
                self._anchorCubit = (
                    self._posisiKursorTerakhir if self._posisiKursorTerakhir is not None else posisiLayar
                )
        self._resetFreezeMenutup()
        return self._buatHasil(StatusGestur.SIAP_CUBIT, perintahSiap, rasioCubitKiri, rasioCubitKanan, waktuMs)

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
            rasioAspek = dataTangan.rasioAspek
            rasioCubitKiri: float | None = _jarak2D(landmark[4], landmark[8], rasioAspek) / dataTangan.skalaTelapak
            rasioCubitKanan: float | None = _jarak2D(landmark[4], landmark[12], rasioAspek) / dataTangan.skalaTelapak
        else:
            rasioAspek = 1.0
            rasioCubitKiri = None
            rasioCubitKanan = None

        if self._statusSekarang == StatusGestur.PAUSE:
            progresPause = 0.0
            if dataValid:
                assert dataTangan is not None
                assert rasioCubitKiri is not None
                assert rasioCubitKanan is not None
                terpicuResume, progresPause = self._perbaruiTimerTelapakPause(
                    dataTangan,
                    rasioCubitKiri,
                    rasioCubitKanan,
                    waktuMs,
                )
                if terpicuResume:
                    self._waktuMulaiTelapakPauseMs = None
                    self._wajibLepasTelapakPause = True
                    self._waktuTogglePauseTerakhirMs = waktuMs
                    self._posisiKursorTerakhir = posisiLayar
                    return self._buatHasil(StatusGestur.DIAM, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            else:
                self._waktuMulaiTelapakPauseMs = None
                self._wajibLepasTelapakPause = False
            return self._buatHasil(
                StatusGestur.PAUSE,
                [],
                rasioCubitKiri,
                rasioCubitKanan,
                waktuMs,
                progresPause=progresPause,
            )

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
        pusatTelapak = _hitungPusatTelapakStabil(landmark)

        # kepalan penuh tanpa jari terangkat menahan kursor tetap DIAM untuk membenahi posisi tangan
        if statusJari.menggenggam:
            perintahKepal: list[PerintahAksi] = (
                [LepasDrag()] if self._statusSekarang == StatusGestur.DRAG else []
            )
            self._resetStateAktif(resetRiwayatKlik=True)
            return self._buatHasil(StatusGestur.DIAM, perintahKepal, rasioCubitKiri, rasioCubitKanan, waktuMs)

        # DRAG kebal terhadap telapak-pause agar drag lama tidak terputus
        if self._statusSekarang == StatusGestur.DRAG:
            self._waktuMulaiTelapakPauseMs = None
            self._wajibLepasTelapakPause = False
            lepasJelas = (
                (not _apakahPosturDragValid(landmark, rasioAspek, dataTangan.skalaTelapak))
                or (rasioCubitKiri >= (self._config.ambangDragKeluar + _MARGIN_LEPAS_DRAG_INSTAN))
            )
            if lepasJelas:
                self._anchorCubit = None
                self._waktuMulaiCubitMs = None
                self._waktuMulaiLepasDragMs = None
                self._offsetDrag = (0, 0)
                statusBerikut = StatusGestur.GERAK if _apakahPosturGerak(statusJari) else StatusGestur.DIAM
                return self._buatHasil(statusBerikut, [LepasDrag()], rasioCubitKiri, rasioCubitKanan, waktuMs)
            if rasioCubitKiri >= self._config.ambangDragKeluar:
                if self._waktuMulaiLepasDragMs is None:
                    self._waktuMulaiLepasDragMs = waktuMs
                if max(0, waktuMs - self._waktuMulaiLepasDragMs) >= self._config.durasiKonfirmasiLepasDragMs:
                    self._anchorCubit = None
                    self._waktuMulaiCubitMs = None
                    self._waktuMulaiLepasDragMs = None
                    self._offsetDrag = (0, 0)
                    statusBerikut = StatusGestur.GERAK if _apakahPosturGerak(statusJari) else StatusGestur.DIAM
                    return self._buatHasil(statusBerikut, [LepasDrag()], rasioCubitKiri, rasioCubitKanan, waktuMs)
                return self._buatHasil(StatusGestur.DRAG, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            self._waktuMulaiLepasDragMs = None
            perintahDrag: list[PerintahAksi] = []
            if posisiLayar is not None:
                posisiDrag = (
                    max(0, posisiLayar[0] + self._offsetDrag[0]),
                    max(0, posisiLayar[1] + self._offsetDrag[1]),
                )
                self._posisiKursorTerakhir = posisiDrag
                perintahDrag = [PindahKursor(posisiDrag[0], posisiDrag[1])]
            return self._buatHasil(StatusGestur.DRAG, perintahDrag, rasioCubitKiri, rasioCubitKanan, waktuMs)

        if self._statusSekarang == StatusGestur.CUBIT_KIRI_TAHAN:
            self._waktuMulaiTelapakPauseMs = None
            self._wajibLepasTelapakPause = False
            if rasioCubitKiri >= self._config.ambangCubitKeluar:
                anchorKlik = self._anchorCubit if self._anchorCubit is not None else posisiLayar
                # cek double click sebelum memperbarui posisi dan waktu klik terakhir
                if (
                    self._waktuKlikTerakhirMs is not None
                    and 0 <= (waktuMs - self._waktuKlikTerakhirMs) <= self._config.jedaDoubleClickMs
                    and anchorKlik is not None
                    and self._posisiKlikTerakhir is not None
                    and _jarakPx(anchorKlik, self._posisiKlikTerakhir) <= self._config.radiusDoubleClickPx
                ):
                    self._waktuMulaiBadgeDoubleClickMs = waktuMs
                self._posisiKlikTerakhir = anchorKlik
                self._waktuKlikTerakhirMs = waktuMs
                self._anchorCubit = None
                self._waktuMulaiCubitMs = None
                self._riwayatGerak.clear()
                self._resetFreezeMenutup()
                # tahan kursor sesaat setelah klik agar tarikan balik jari tidak menggeser kursor
                self._waktuMulaiTahanPascaKlikMs = waktuMs
                self._pusatTelapakPascaKlik = pusatTelapak
                statusBerikut = StatusGestur.GERAK if _apakahPosturGerak(statusJari) else StatusGestur.DIAM
                return self._buatHasil(statusBerikut, [KlikKiri()], rasioCubitKiri, rasioCubitKanan, waktuMs)

            if (
                self._waktuMulaiCubitMs is not None
                and (waktuMs - self._waktuMulaiCubitMs) >= self._config.durasiDragMs
            ):
                if self._anchorCubit is not None and posisiLayar is not None:
                    self._offsetDrag = (
                        self._anchorCubit[0] - posisiLayar[0],
                        self._anchorCubit[1] - posisiLayar[1],
                    )
                else:
                    self._offsetDrag = (0, 0)
                self._waktuKlikTerakhirMs = None
                self._posisiKlikTerakhir = None
                self._waktuMulaiBadgeDoubleClickMs = None
                self._waktuMulaiLepasDragMs = None
                self._riwayatGerak.clear()
                self._resetFreezeMenutup()
                self._resetTahanPascaKlik()
                return self._buatHasil(StatusGestur.DRAG, [MulaiDrag()], rasioCubitKiri, rasioCubitKanan, waktuMs)

            return self._buatHasil(StatusGestur.CUBIT_KIRI_TAHAN, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        if self._statusSekarang == StatusGestur.CUBIT_KANAN:
            self._waktuMulaiTelapakPauseMs = None
            self._wajibLepasTelapakPause = False
            self._riwayatGerak.clear()
            self._resetFreezeMenutup()
            self._resetTahanPascaKlik()
            if rasioCubitKanan >= self._config.ambangKlikKananKeluar:
                self._waktuSelesaiKlikKananMs = waktuMs
                statusBerikut = StatusGestur.GERAK if _apakahPosturGerak(statusJari) else StatusGestur.DIAM
                return self._buatHasil(statusBerikut, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            return self._buatHasil(StatusGestur.CUBIT_KANAN, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        terpicuPause, progresPause = self._perbaruiTimerTelapakPause(
            dataTangan,
            rasioCubitKiri,
            rasioCubitKanan,
            waktuMs,
        )
        if terpicuPause:
            self._resetStateAktif(resetRiwayatKlik=True)
            self._wajibLepasTelapakPause = True
            self._waktuTogglePauseTerakhirMs = waktuMs
            return self._buatHasil(StatusGestur.PAUSE, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        cubitKiriValid = _apakahCubitKiriValid(
            landmark,
            rasioAspek,
            dataTangan.skalaTelapak,
            telunjukLurus=statusJari.telunjukLurus,
        )
        cubitKiriTerpenuhi = cubitKiriValid and (
            rasioCubitKiri <= self._config.ambangCubitMasuk
            or (
                self._waktuMulaiKonfirmasiCubitKiriMs is not None
                and rasioCubitKiri < self._config.ambangCubitKeluar
            )
        )
        if cubitKiriTerpenuhi:
            self._waktuMulaiKonfirmasiKlikKananMs = None
            self._resetTahanPascaKlik()
            konfirmasiCepat = self._waktuMulaiKonfirmasiCubitKiriMs is None and (
                self._statusSekarang == StatusGestur.SIAP_CUBIT
                or self._waktuMulaiFreezeMenutupMs is not None
            )
            if self._waktuMulaiKonfirmasiCubitKiriMs is None:
                self._waktuMulaiKonfirmasiCubitKiriMs = waktuMs
            if konfirmasiCepat or (waktuMs - self._waktuMulaiKonfirmasiCubitKiriMs) >= self._config.durasiKonfirmasiCubitMs:
                self._waktuMulaiKonfirmasiCubitKiriMs = None
                perintahCubit: list[PerintahAksi] = []
                if self._statusSekarang == StatusGestur.SIAP_CUBIT:
                    anchorRollback = None
                    posisiReferensi = self._anchorCubit if self._anchorCubit is not None else posisiLayar
                else:
                    anchorRollback = self._cariAnchorRollbackCubit(
                        pusatTelapak,
                        dataTangan.skalaTelapak,
                        rasioAspek,
                        rasioCubitKiri,
                        waktuMs,
                    )
                    posisiReferensi = anchorRollback if anchorRollback is not None else posisiLayar

                if self._cocokJendelaDoubleClick(posisiReferensi, waktuMs):
                    assert self._posisiKlikTerakhir is not None
                    anchor = self._posisiKlikTerakhir
                    if (
                        self._statusSekarang != StatusGestur.SIAP_CUBIT
                        or self._anchorCubit != anchor
                        or self._posisiKursorTerakhir != anchor
                    ):
                        perintahCubit = [PindahKursor(anchor[0], anchor[1])]
                    self._anchorCubit = anchor
                    self._posisiKursorTerakhir = anchor
                else:
                    if self._statusSekarang == StatusGestur.SIAP_CUBIT and self._anchorCubit is not None:
                        anchor = self._anchorCubit
                    elif anchorRollback is not None:
                        anchor = anchorRollback
                        if self._posisiKursorTerakhir is not None and anchor != self._posisiKursorTerakhir:
                            perintahCubit = [PindahKursor(anchor[0], anchor[1])]
                        self._posisiKursorTerakhir = anchor
                    elif self._posisiKursorTerakhir is not None:
                        anchor = self._posisiKursorTerakhir
                    else:
                        anchor = posisiLayar
                    self._anchorCubit = anchor
                self._riwayatGerak.clear()
                self._resetFreezeMenutup()
                self._waktuMulaiCubitMs = waktuMs
                return self._buatHasil(
                    StatusGestur.CUBIT_KIRI_TAHAN,
                    perintahCubit,
                    rasioCubitKiri,
                    rasioCubitKanan,
                    waktuMs,
                )
            return self._masukAtauPertahankanSiapCubit(
                posisiLayar,
                waktuMs,
                rasioCubitKiri,
                rasioCubitKanan,
                pusatTelapak,
                dataTangan.skalaTelapak,
                rasioAspek,
            )

        self._waktuMulaiKonfirmasiCubitKiriMs = None

        # SCROLL dievaluasi sebelum SIAP_CUBIT agar jari tengah terangkat tidak membekukan kursor
        if _apakahPosturScroll(
            statusJari, rasioCubitKiri, rasioCubitKanan, self._config
        ) and self._melewatiCooldownScrollPascaKlikKanan(waktuMs):
            self._anchorCubit = None
            self._waktuMulaiCubitMs = None
            self._waktuMulaiBadgeDoubleClickMs = None
            self._waktuMulaiKonfirmasiKlikKananMs = None
            self._riwayatGerak.clear()
            self._resetFreezeMenutup()
            self._resetTahanPascaKlik()
            posisiScrollY = (landmark[8][1] + landmark[12][1]) / 2.0
            if self._anchorScrollY is None:
                self._anchorScrollY = posisiScrollY
                self._waktuScrollTerakhirMs = waktuMs
                self._akumulatorTickScroll = 0.0
                self._labelScrollAktif = "SCROLL"
                return self._buatHasil(
                    StatusGestur.SCROLL,
                    [],
                    rasioCubitKiri,
                    rasioCubitKanan,
                    waktuMs,
                    anchorScrollY=self._anchorScrollY,
                    posisiScrollY=posisiScrollY,
                )

            dtMs = (
                0
                if self._waktuScrollTerakhirMs is None
                else max(0, min(_BATAS_DT_SCROLL_MS, waktuMs - self._waktuScrollTerakhirMs))
            )
            self._waktuScrollTerakhirMs = waktuMs
            simpanganY = posisiScrollY - self._anchorScrollY

            # tahan titik netral di deadzone agar tangan diam tidak memicu scroll liar
            if abs(simpanganY) <= self._config.deadzoneScroll:
                self._akumulatorTickScroll = 0.0
                self._labelScrollAktif = "SCROLL"
                return self._buatHasil(
                    StatusGestur.SCROLL,
                    [],
                    rasioCubitKiri,
                    rasioCubitKanan,
                    waktuMs,
                    anchorScrollY=self._anchorScrollY,
                    posisiScrollY=posisiScrollY,
                )

            jarakAktif = abs(simpanganY) - self._config.deadzoneScroll
            kekuatan = min(1.0, jarakAktif / self._config.rentangScrollPenuh)
            faktorKecepatan = 0.35 * kekuatan + 0.65 * (kekuatan * kekuatan)

            faktorArah = 1.0 if self._config.invertScroll else -1.0
            tandaSimpangan = 1.0 if simpanganY > 0.0 else -1.0
            arahTick = faktorArah * tandaSimpangan
            self._labelScrollAktif = "SCROLL UP" if arahTick > 0.0 else "SCROLL DOWN"

            if self._akumulatorTickScroll != 0.0 and (self._akumulatorTickScroll * arahTick) < 0.0:
                self._akumulatorTickScroll = 0.0

            self._akumulatorTickScroll += (
                arahTick * faktorKecepatan * self._config.sensitivitasScroll * (dtMs / 1000.0)
            )
            perintahScroll: list[PerintahAksi] = []
            if abs(self._akumulatorTickScroll) >= _AMBANG_AKUMULATOR_SCROLL:
                deltaTick = int(math.trunc(self._akumulatorTickScroll))
                self._akumulatorTickScroll -= deltaTick
                perintahScroll = [ScrollVertikal(deltaTick)]

            return self._buatHasil(
                StatusGestur.SCROLL,
                perintahScroll,
                rasioCubitKiri,
                rasioCubitKanan,
                waktuMs,
                anchorScrollY=self._anchorScrollY,
                posisiScrollY=posisiScrollY,
            )

        # zona pre-cubit membekukan kursor sebelum jari telunjuk menyentuh jempol
        if rasioCubitKiri <= self._config.ambangPreCubit and cubitKiriValid:
            self._waktuMulaiKonfirmasiKlikKananMs = None
            return self._masukAtauPertahankanSiapCubit(
                posisiLayar,
                waktuMs,
                rasioCubitKiri,
                rasioCubitKanan,
                pusatTelapak,
                dataTangan.skalaTelapak,
                rasioAspek,
            )

        if (
            rasioCubitKanan <= self._config.ambangKlikKananMasuk
            and (rasioCubitKiri > self._config.ambangPreCubit or not cubitKiriValid)
            and statusJari.telunjukLurus
            and not statusJari.manisLurus
            and not statusJari.kelingkingLurus
            and _apakahTengahTerbukaUntukCubit(landmark, rasioAspek, dataTangan.skalaTelapak)
        ):
            self._anchorCubit = None
            self._waktuMulaiCubitMs = None
            self._waktuMulaiBadgeDoubleClickMs = None
            self._riwayatGerak.clear()
            self._resetFreezeMenutup()
            self._resetTahanPascaKlik()
            if self._waktuMulaiKonfirmasiKlikKananMs is None:
                self._waktuMulaiKonfirmasiKlikKananMs = waktuMs
            if (waktuMs - self._waktuMulaiKonfirmasiKlikKananMs) >= self._config.durasiKonfirmasiKlikKananMs:
                self._waktuMulaiKonfirmasiKlikKananMs = None
                return self._buatHasil(StatusGestur.CUBIT_KANAN, [KlikKanan()], rasioCubitKiri, rasioCubitKanan, waktuMs)
            return self._buatHasil(StatusGestur.DIAM, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        self._waktuMulaiKonfirmasiKlikKananMs = None
        self._anchorCubit = None
        self._waktuMulaiCubitMs = None
        self._waktuMulaiLepasDragMs = None
        if _apakahPosturGerak(statusJari):
            if self._apakahSedangTahanPascaKlik(
                rasioCubitKiri,
                pusatTelapak,
                dataTangan.skalaTelapak,
                rasioAspek,
                waktuMs,
            ):
                return self._buatHasil(StatusGestur.GERAK, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            if self._apakahSedangMenutupCubit(
                landmark,
                rasioCubitKiri,
                pusatTelapak,
                dataTangan.skalaTelapak,
                rasioAspek,
                waktuMs,
                telunjukLurus=statusJari.telunjukLurus,
            ):
                return self._buatHasil(StatusGestur.GERAK, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            perintahGerak: list[PerintahAksi] = []
            if posisiLayar is not None:
                self._posisiKursorTerakhir = posisiLayar
                self._catatRiwayatGerak(waktuMs, posisiLayar, rasioCubitKiri, pusatTelapak)
                perintahGerak = [PindahKursor(posisiLayar[0], posisiLayar[1])]
            return self._buatHasil(StatusGestur.GERAK, perintahGerak, rasioCubitKiri, rasioCubitKanan, waktuMs)
        self._resetFreezeMenutup()
        self._resetTahanPascaKlik()
        return self._buatHasil(
            StatusGestur.DIAM,
            [],
            rasioCubitKiri,
            rasioCubitKanan,
            waktuMs,
            progresPause=progresPause,
        )
