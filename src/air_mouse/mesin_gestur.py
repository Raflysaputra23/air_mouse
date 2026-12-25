from dataclasses import dataclass, replace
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
_BATAS_BEDA_Z_DRAG = 0.40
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
_DURASI_TAHAN_PASCA_SCROLL_MS = 150
_MARGIN_CUBIT_JELAS = 0.05
_RASIO_JEMPOL_MIN_SCROLL = 0.50
_JEDA_PUTUS_TUNJUK_MS = 150
_DURASI_TELAPAK_HAPUS_TUNJUK_MS = 100
_RASIO_UJUNG_BERTEMU = 0.20
_ARAH_MENUNDUK = 0.0
_ARAH_MENUNDUK_TAJAM = 0.65
_RASIO_DUA_JARI_RAPAT = 0.70
_RASIO_DUA_JARI_TETAP_RAPAT = 1.10
_RASIO_JARAK_TENGAH_MANIS = 0.30
_DURASI_TAHAN_SCROLL_MS = 150
_RASIO_TELUNJUK_MENJULUR = 1.45
_RASIO_TELUNJUK_MENUNJUK_CONDONG = 1.70
_RASIO_CUBIT_MEMBUKA = 0.20
_NAIK_CUBIT_MEMBUKA = 0.15
_MAKS_TUNDA_DRAG_MEMBUKA_MS = 250
_RASIO_TENGAH_SETENGAH_TERANGKAT = 0.98
_DURASI_SETENGAH_DUA_JARI_MS = 200
_RASIO_PUNCAK_CUBIT_ULANG = 0.26
_NAIK_MIN_CUBIT_ULANG = 0.24
_TURUN_MIN_CUBIT_ULANG = 0.12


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


def _apakahUjungBertemuMenjulur(
    landmark: tuple[tuple[float, float, float], ...],
    rasioAspek: float,
    skalaTelapak: float,
) -> bool:
    # telunjuk condong ke kamera tampak pendek, jadi posisi jempol terhadap sendi tidak bisa jadi patokan
    return _jarak2D(landmark[4], landmark[8], rasioAspek) <= (
        skalaTelapak * _RASIO_UJUNG_BERTEMU
    ) and _jarak2D(landmark[8], landmark[0], rasioAspek) >= (
        _jarak2D(landmark[12], landmark[0], rasioAspek) * _RASIO_TELUNJUK_MENJULUR
    )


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
    if jarakUjung > (jarakSendi * 1.15) and not _apakahUjungBertemuMenjulur(
        landmark, rasioAspek, skalaTelapak
    ):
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
    if _selisihKedalamanNorm(landmark[4], landmark[8], skalaTelapak, rasioAspek) > _BATAS_BEDA_Z_DRAG:
        return False
    majuKeKamera = _apakahUjungMajuKeKamera(
        landmark[5], landmark[8], skalaTelapak, rasioAspek, 0.18
    ) and _apakahUjungMajuKeKamera(landmark[6], landmark[8], skalaTelapak, rasioAspek, 0.12)
    jarakFn = _jarak3D if majuKeKamera else _jarak2D
    # pastikan tangan tetap dalam postur cubit jempol-telunjuk bukan tergenggam
    jarakUjung = _jarak2D(landmark[4], landmark[8], rasioAspek)
    jarakSendi = jarakFn(landmark[4], landmark[6], rasioAspek)
    if jarakUjung > (jarakSendi * 1.15) and not _apakahUjungBertemuMenjulur(
        landmark, rasioAspek, skalaTelapak
    ):
        return False
    jarakTipKeWrist = jarakFn(landmark[8], landmark[0], rasioAspek)
    jarakMcpKeWrist = jarakFn(landmark[5], landmark[0], rasioAspek)
    jarakPipKeWrist = jarakFn(landmark[6], landmark[0], rasioAspek)
    return jarakTipKeWrist > (jarakMcpKeWrist * 0.82) and jarakTipKeWrist >= (jarakPipKeWrist * 0.65)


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
    abaikanJempol: bool = False,
) -> bool:
    return (
        statusJari.telunjukLurus
        and statusJari.tengahLurus
        and not statusJari.manisLurus
        and not statusJari.kelingkingLurus
        and (
            abaikanJempol
            or (rasioCubitKiri > config.ambangCubitMasuk and rasioCubitKanan > config.ambangKlikKananKeluar)
        )
    )


def _hitungArahTelunjuk(dataTangan: DataTangan) -> float:
    # seberapa jauh ujung telunjuk berada di bawah pangkalnya, dalam satuan lebar telapak
    titik = dataTangan.titikLandmark
    return (titik[8][1] - titik[5][1]) / dataTangan.skalaTelapak


def _apakahDuaJariRapat(dataTangan: DataTangan, rasioMaks: float = _RASIO_DUA_JARI_RAPAT) -> bool:
    # telunjuk dan tengah berdekatan sementara jari manis jauh: ciri dua jari yang bertahan walau tangan condong
    titik = dataTangan.titikLandmark
    jarakTengahManis = _jarak2D(titik[12], titik[16], dataTangan.rasioAspek)
    return (
        jarakTengahManis >= dataTangan.skalaTelapak * _RASIO_JARAK_TENGAH_MANIS
        and _jarak2D(titik[8], titik[12], dataTangan.rasioAspek) <= jarakTengahManis * rasioMaks
    )


def _betulkanStatusJari(dataTangan: DataTangan, arahTelunjuk: float, duaJariRapat: bool) -> DataTangan:
    # jari yang menunduk ke kamera tampak pendek sehingga lurus atau tidaknya sering salah terbaca
    statusJari = dataTangan.statusJari
    if duaJariRapat and (
        arahTelunjuk >= _ARAH_MENUNDUK or not (statusJari.manisLurus and statusJari.kelingkingLurus)
    ):
        return replace(
            dataTangan,
            statusJari=replace(
                statusJari,
                telunjukLurus=True,
                tengahLurus=True,
                manisLurus=False,
                kelingkingLurus=False,
                telapakTerangkat=False,
                menggenggam=False,
            ),
        )
    if (
        arahTelunjuk >= _ARAH_MENUNDUK_TAJAM
        and not statusJari.telunjukLurus
        and not (
            statusJari.tengahLurus
            or statusJari.manisLurus
            or statusJari.kelingkingLurus
            or statusJari.menggenggam
        )
    ):
        return replace(dataTangan, statusJari=replace(statusJari, telunjukLurus=True))
    return dataTangan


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
        self._waktuMulaiTunjukMs: int | None = None
        self._waktuTunjukTerakhirMs: int | None = None
        self._bolehCubitKiri: bool = False
        self._waktuMulaiKepalMs: int | None = None
        self._waktuPosturScrollTerakhirMs: int | None = None
        self._waktuMulaiSetengahDuaJariMs: int | None = None
        self._rasioMinCubitTahan: float | None = None
        self._rasioPuncakCubitTahan: float = 0.0
        self._waktuMulaiTelapakBukaMs: int | None = None
        self._waktuMulaiDuaJariMs: int | None = None
        self._waktuDuaJariTerakhirMs: int | None = None
        self._bolehKlikKanan: bool = False
        self._waktuMulaiKedipMs: int | None = None
        self._waktuMulaiLepasCubitMs: int | None = None
        self._waktuMulaiPosturScrollMs: int | None = None
        self._waktuSelesaiScrollMs: int | None = None

    def _resetSyaratTunjuk(self) -> None:
        self._waktuMulaiTunjukMs = None
        self._waktuTunjukTerakhirMs = None
        self._bolehCubitKiri = False

    def _perbaruiSyaratTunjuk(
        self, statusJari: StatusJari, sedangTercubit: bool, waktuMs: int, menunjukCondong: bool
    ) -> None:
        # telapak yang terbuka terus berarti tangan sedang tidak menunjuk
        if statusJari.manisLurus and statusJari.kelingkingLurus:
            if self._waktuMulaiTelapakBukaMs is None:
                self._waktuMulaiTelapakBukaMs = waktuMs
            if (waktuMs - self._waktuMulaiTelapakBukaMs) >= _DURASI_TELAPAK_HAPUS_TUNJUK_MS:
                self._resetSyaratTunjuk()
                return
        else:
            self._waktuMulaiTelapakBukaMs = None
        # klik kiri hanya sah bila tangan baru saja menunjuk dengan jempol terbuka
        if _apakahPosturGerak(statusJari) and not sedangTercubit:
            if (
                self._waktuMulaiTunjukMs is None
                or self._waktuTunjukTerakhirMs is None
                or not 0 <= (waktuMs - self._waktuTunjukTerakhirMs) <= _JEDA_PUTUS_TUNJUK_MS
            ):
                self._waktuMulaiTunjukMs = waktuMs
            self._waktuTunjukTerakhirMs = waktuMs
            if (waktuMs - self._waktuMulaiTunjukMs) >= self._config.durasiKonfirmasiTunjukMs:
                self._bolehCubitKiri = True
            return
        if not self._bolehCubitKiri:
            return
        if self._statusSekarang in (
            StatusGestur.SIAP_CUBIT,
            StatusGestur.CUBIT_KIRI_TAHAN,
            StatusGestur.DRAG,
        ) or menunjukCondong:
            self._waktuTunjukTerakhirMs = waktuMs
        elif (
            self._waktuTunjukTerakhirMs is None
            or (waktuMs - self._waktuTunjukTerakhirMs) > self._config.masaBerlakuTunjukMs
        ):
            self._resetSyaratTunjuk()

    def _resetSyaratDuaJari(self) -> None:
        self._waktuMulaiSetengahDuaJariMs = None
        self._waktuMulaiDuaJariMs = None
        self._waktuDuaJariTerakhirMs = None
        self._bolehKlikKanan = False

    def _apakahSetengahDuaJariBertahan(self, tengahTerangkat: bool, waktuMs: int) -> bool:
        # saat tangan condong ke kamera jari tengah tidak terbaca lurus, jadi posenya cukup bertahan lebih lama
        if not tengahTerangkat:
            self._waktuMulaiSetengahDuaJariMs = None
            return False
        if self._waktuMulaiSetengahDuaJariMs is None:
            self._waktuMulaiSetengahDuaJariMs = waktuMs
        return (waktuMs - self._waktuMulaiSetengahDuaJariMs) >= _DURASI_SETENGAH_DUA_JARI_MS

    def _apakahCubitUlang(self, rasioCubitKiri: float) -> bool:
        # dua cubitan cepat kadang tidak terbuka penuh di antaranya: rasio naik jelas lalu menutup lagi
        if self._rasioMinCubitTahan is None:
            self._rasioMinCubitTahan = rasioCubitKiri
            self._rasioPuncakCubitTahan = rasioCubitKiri
            return False
        self._rasioPuncakCubitTahan = max(self._rasioPuncakCubitTahan, rasioCubitKiri)
        if (
            self._rasioPuncakCubitTahan >= _RASIO_PUNCAK_CUBIT_ULANG
            and (self._rasioPuncakCubitTahan - self._rasioMinCubitTahan) >= _NAIK_MIN_CUBIT_ULANG
            and (self._rasioPuncakCubitTahan - rasioCubitKiri) >= _TURUN_MIN_CUBIT_ULANG
        ):
            return True
        if rasioCubitKiri < self._rasioMinCubitTahan:
            self._rasioMinCubitTahan = rasioCubitKiri
            self._rasioPuncakCubitTahan = rasioCubitKiri
        return False

    def _catatKlikKiri(self, anchorKlik: tuple[int, int] | None, waktuMs: int) -> None:
        # cek double click sebelum memperbarui posisi dan waktu klik terakhir
        if self._cocokJendelaDoubleClick(anchorKlik, waktuMs):
            self._waktuMulaiBadgeDoubleClickMs = waktuMs
        self._posisiKlikTerakhir = anchorKlik
        self._waktuKlikTerakhirMs = waktuMs

    def _perbaruiSyaratDuaJari(
        self, statusJari: StatusJari, rasioCubitKanan: float, waktuMs: int, tengahSetengahTerangkat: bool
    ) -> None:
        # jempol wajar menempel di jari tengah terlipat saat menunjuk, jadi klik kanan wajib diawali dua jari
        jempolTerbuka = (
            statusJari.telunjukLurus
            and not statusJari.manisLurus
            and not statusJari.kelingkingLurus
            and rasioCubitKanan > self._config.ambangKlikKananKeluar
        )
        setengahBertahan = self._apakahSetengahDuaJariBertahan(
            jempolTerbuka and (tengahSetengahTerangkat or statusJari.tengahLurus), waktuMs
        )
        if setengahBertahan:
            self._waktuDuaJariTerakhirMs = waktuMs
            self._bolehKlikKanan = True
        elif jempolTerbuka and statusJari.tengahLurus:
            if (
                self._waktuMulaiDuaJariMs is None
                or self._waktuDuaJariTerakhirMs is None
                or not 0 <= (waktuMs - self._waktuDuaJariTerakhirMs) <= _JEDA_PUTUS_TUNJUK_MS
            ):
                self._waktuMulaiDuaJariMs = waktuMs
            self._waktuDuaJariTerakhirMs = waktuMs
            if (waktuMs - self._waktuMulaiDuaJariMs) >= self._config.durasiKonfirmasiTunjukMs:
                self._bolehKlikKanan = True
        elif (
            self._waktuDuaJariTerakhirMs is not None
            and (waktuMs - self._waktuDuaJariTerakhirMs) > self._config.masaBerlakuDuaJariMs
        ):
            self._resetSyaratDuaJari()

    def _apakahKedipanDeteksi(self, waktuMs: int) -> bool:
        # toleransi salah baca singkat agar klik dan drag tidak putus sendiri
        if self._waktuMulaiKedipMs is None:
            self._waktuMulaiKedipMs = waktuMs
        self._waktuMulaiLepasDragMs = None
        self._waktuMulaiLepasCubitMs = None
        return (waktuMs - self._waktuMulaiKedipMs) < self._config.durasiToleransiKedipMs

    def _apakahSedangTahanPascaScroll(self, waktuMs: int) -> bool:
        if self._waktuSelesaiScrollMs is None:
            return False
        if 0 <= (waktuMs - self._waktuSelesaiScrollMs) < _DURASI_TAHAN_PASCA_SCROLL_MS:
            return True
        self._waktuSelesaiScrollMs = None
        return False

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
        self._waktuMulaiKedipMs = None
        self._waktuMulaiLepasCubitMs = None
        self._waktuMulaiPosturScrollMs = None
        self._waktuSelesaiScrollMs = None
        self._resetSyaratTunjuk()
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
            if self._statusSekarang == StatusGestur.SCROLL:
                # masa bertahan di SCROLL sudah termasuk dalam tahan kursor
                self._waktuSelesaiScrollMs = (
                    waktuMs if self._waktuPosturScrollTerakhirMs is None else self._waktuPosturScrollTerakhirMs
                )
        if status != StatusGestur.CUBIT_KIRI_TAHAN:
            self._rasioMinCubitTahan = None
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
        self._resetSyaratDuaJari()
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

        menundukTajam = False
        dukungScroll = False
        if dataValid:
            assert dataTangan is not None
            arahTelunjuk = _hitungArahTelunjuk(dataTangan)
            # scroll yang sudah berjalan lebih sulit lepas saat jari menunduk
            sedangScrollMenunduk = self._statusSekarang == StatusGestur.SCROLL and arahTelunjuk >= _ARAH_MENUNDUK
            # tangan santai bisa mirip dua jari, jadi pose jelasnya harus terlihat lebih dulu
            duaJariRapat = (
                self._statusSekarang == StatusGestur.SCROLL or self._bolehKlikKanan
            ) and _apakahDuaJariRapat(
                dataTangan, _RASIO_DUA_JARI_TETAP_RAPAT if sedangScrollMenunduk else _RASIO_DUA_JARI_RAPAT
            )
            dataTangan = _betulkanStatusJari(dataTangan, arahTelunjuk, duaJariRapat)
            menundukTajam = arahTelunjuk >= _ARAH_MENUNDUK_TAJAM
            # saat dua jari menunduk jempol tampak menempel, jadi jaraknya diabaikan
            dukungScroll = duaJariRapat and arahTelunjuk >= _ARAH_MENUNDUK

        # rasio cubit tidak bisa dipercaya saat jari menunduk tajam: jangan klik dan jangan mulai drag
        if menundukTajam or dukungScroll:
            self._resetSyaratTunjuk()
            if self._statusSekarang in (StatusGestur.CUBIT_KIRI_TAHAN, StatusGestur.CUBIT_KANAN):
                self._anchorCubit = None
                self._waktuMulaiCubitMs = None
                self._waktuMulaiLepasCubitMs = None
                self._waktuMulaiKedipMs = None
                return self._buatHasil(StatusGestur.DIAM, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        # jempol yang akhirnya menuju jari tengah berarti klik kanan, jadi cubit kiri dibatalkan
        if (
            self._statusSekarang == StatusGestur.CUBIT_KIRI_TAHAN
            and dataValid
            and self._bolehKlikKanan
            and rasioCubitKanan <= self._config.ambangKlikKananMasuk
            and rasioCubitKanan < rasioCubitKiri
        ):
            self._anchorCubit = None
            self._waktuMulaiCubitMs = None
            self._waktuMulaiLepasCubitMs = None
            self._waktuMulaiKedipMs = None
            self._resetSyaratTunjuk()
            return self._buatHasil(StatusGestur.DIAM, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        sedangMencubit = self._statusSekarang in (StatusGestur.CUBIT_KIRI_TAHAN, StatusGestur.DRAG)
        if sedangMencubit:
            deteksiTerganggu = (
                not dataValid
                or dataTangan.statusJari.menggenggam
                or (
                    self._statusSekarang == StatusGestur.DRAG
                    and rasioCubitKiri < (self._config.ambangDragKeluar + _MARGIN_LEPAS_DRAG_INSTAN)
                    and not _apakahPosturDragValid(landmark, rasioAspek, dataTangan.skalaTelapak)
                    # cubitan yang terbuka ke arah kamera adalah lepas sengaja, bukan salah baca
                    and _selisihKedalamanNorm(
                        landmark[4], landmark[8], dataTangan.skalaTelapak, rasioAspek
                    ) <= _BATAS_BEDA_Z_DRAG
                )
            )
            if not deteksiTerganggu:
                self._waktuMulaiKedipMs = None
            elif self._apakahKedipanDeteksi(waktuMs):
                return self._buatHasil(self._statusSekarang, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        if not dataValid:
            perintah: list[PerintahAksi] = (
                [LepasDrag()] if self._statusSekarang == StatusGestur.DRAG else []
            )
            self._resetStateAktif(resetRiwayatKlik=True)
            self._resetSyaratDuaJari()
            self._waktuMulaiKepalMs = None
            self._waktuMulaiTelapakBukaMs = None
            self._posisiKursorTerakhir = None
            return self._buatHasil(StatusGestur.TIDAK_ADA_TANGAN, perintah, None, None, waktuMs)

        assert dataTangan is not None
        assert rasioCubitKiri is not None
        assert rasioCubitKanan is not None
        statusJari = dataTangan.statusJari
        landmark = dataTangan.titikLandmark
        pusatTelapak = _hitungPusatTelapakStabil(landmark)

        posturScroll = _apakahPosturScroll(
            statusJari, rasioCubitKiri, rasioCubitKanan, self._config, abaikanJempol=dukungScroll
        ) and self._melewatiCooldownScrollPascaKlikKanan(waktuMs)
        if posturScroll:
            self._waktuPosturScrollTerakhirMs = waktuMs
        elif (
            self._statusSekarang == StatusGestur.SCROLL
            and self._waktuPosturScrollTerakhirMs is not None
            and (waktuMs - self._waktuPosturScrollTerakhirMs) < _DURASI_TAHAN_SCROLL_MS
            and rasioCubitKanan > self._config.ambangKlikKananKeluar
            and rasioCubitKiri > self._config.ambangCubitMasuk
        ):
            # salah baca singkat tidak memutus scroll, tetapi cubitan boleh keluar seketika
            return self._buatHasil(StatusGestur.SCROLL, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        # kepalan penuh tanpa jari terangkat menahan kursor tetap DIAM untuk membenahi posisi tangan
        if statusJari.menggenggam:
            perintahKepal: list[PerintahAksi] = (
                [LepasDrag()] if self._statusSekarang == StatusGestur.DRAG else []
            )
            # telunjuk yang menekuk untuk mencubit bisa sesaat terbaca kepal, jadi izin klik jangan langsung hilang
            if self._waktuMulaiKepalMs is None:
                self._waktuMulaiKepalMs = waktuMs
            if not sedangMencubit and (
                (waktuMs - self._waktuMulaiKepalMs) < self._config.durasiToleransiKedipMs
            ):
                self._anchorCubit = None
                self._waktuMulaiKonfirmasiCubitKiriMs = None
                self._waktuMulaiKonfirmasiKlikKananMs = None
                self._waktuMulaiPosturScrollMs = None
            else:
                self._resetStateAktif(resetRiwayatKlik=True)
            return self._buatHasil(StatusGestur.DIAM, perintahKepal, rasioCubitKiri, rasioCubitKanan, waktuMs)

        self._waktuMulaiKepalMs = None
        cubitKiriValid = _apakahCubitKiriValid(
            landmark,
            rasioAspek,
            dataTangan.skalaTelapak,
            telunjukLurus=statusJari.telunjukLurus,
        )
        self._perbaruiSyaratDuaJari(
            statusJari,
            rasioCubitKanan,
            waktuMs,
            tengahSetengahTerangkat=_jarak2D(landmark[12], landmark[0], rasioAspek)
            >= _jarak2D(landmark[10], landmark[0], rasioAspek) * _RASIO_TENGAH_SETENGAH_TERANGKAT,
        )
        self._perbaruiSyaratTunjuk(
            statusJari,
            menundukTajam or (cubitKiriValid and rasioCubitKiri <= self._config.ambangPreCubit),
            waktuMs,
            # telunjuk ke arah kamera tidak terbaca lurus, tetapi masih menjulur jauh melewati jari tengah
            menunjukCondong=not (statusJari.tengahLurus or statusJari.manisLurus or statusJari.kelingkingLurus)
            and _jarak2D(landmark[8], landmark[0], rasioAspek)
            >= _jarak2D(landmark[12], landmark[0], rasioAspek) * _RASIO_TELUNJUK_MENUNJUK_CONDONG,
        )

        # DRAG kebal terhadap telapak-pause agar drag lama tidak terputus
        if self._statusSekarang == StatusGestur.DRAG:
            self._waktuMulaiTelapakPauseMs = None
            self._wajibLepasTelapakPause = False
            lepasJelas = (
                (not _apakahPosturDragValid(landmark, rasioAspek, dataTangan.skalaTelapak))
                or (rasioCubitKiri >= (self._config.ambangDragKeluar + _MARGIN_LEPAS_DRAG_INSTAN))
            )
            if lepasJelas:
                self._waktuMulaiKedipMs = None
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
            cubitUlang = self._apakahCubitUlang(rasioCubitKiri)
            if rasioCubitKiri >= self._config.ambangCubitKeluar:
                # bukaan tipis perlu bertahan sesaat agar noise tidak menjadi klik ganda
                if self._waktuMulaiLepasCubitMs is None:
                    self._waktuMulaiLepasCubitMs = waktuMs
                if (
                    rasioCubitKiri < (self._config.ambangCubitKeluar + _MARGIN_LEPAS_DRAG_INSTAN)
                    and (waktuMs - self._waktuMulaiLepasCubitMs) < self._config.durasiKonfirmasiLepasDragMs
                ):
                    return self._buatHasil(
                        StatusGestur.CUBIT_KIRI_TAHAN, [], rasioCubitKiri, rasioCubitKanan, waktuMs
                    )
                self._waktuMulaiLepasCubitMs = None
                anchorKlik = self._anchorCubit if self._anchorCubit is not None else posisiLayar
                self._catatKlikKiri(anchorKlik, waktuMs)
                self._anchorCubit = None
                self._waktuMulaiCubitMs = None
                self._riwayatGerak.clear()
                self._resetFreezeMenutup()
                # tahan kursor sesaat setelah klik agar tarikan balik jari tidak menggeser kursor
                self._waktuMulaiTahanPascaKlikMs = waktuMs
                self._pusatTelapakPascaKlik = pusatTelapak
                statusBerikut = StatusGestur.GERAK if _apakahPosturGerak(statusJari) else StatusGestur.DIAM
                return self._buatHasil(statusBerikut, [KlikKiri()], rasioCubitKiri, rasioCubitKanan, waktuMs)

            self._waktuMulaiLepasCubitMs = None
            if cubitUlang:
                self._rasioMinCubitTahan = None
                self._waktuMulaiCubitMs = waktuMs
                self._catatKlikKiri(self._anchorCubit, waktuMs)
                return self._buatHasil(
                    StatusGestur.CUBIT_KIRI_TAHAN, [KlikKiri()], rasioCubitKiri, rasioCubitKanan, waktuMs
                )
            # jari yang sedang membuka berarti klik, jadi mulai drag ditunda sebentar
            sedangMembuka = (
                self._rasioMinCubitTahan is not None
                and rasioCubitKiri >= _RASIO_CUBIT_MEMBUKA
                and (rasioCubitKiri - self._rasioMinCubitTahan) >= _NAIK_CUBIT_MEMBUKA
            )
            batasDragMs = self._config.durasiDragMs + (_MAKS_TUNDA_DRAG_MEMBUKA_MS if sedangMembuka else 0)
            if (
                self._waktuMulaiCubitMs is not None
                and (waktuMs - self._waktuMulaiCubitMs) >= batasDragMs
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
            self._resetSyaratDuaJari()
            self._wajibLepasTelapakPause = True
            self._waktuTogglePauseTerakhirMs = waktuMs
            return self._buatHasil(StatusGestur.PAUSE, [], rasioCubitKiri, rasioCubitKanan, waktuMs)

        if not posturScroll:
            self._waktuMulaiPosturScrollMs = None

        # saat klik kiri asli jari manis dan kelingking tidak pernah lurus bersamaan
        cubitKiriDiizinkan = (
            cubitKiriValid
            and self._bolehCubitKiri
            and not (statusJari.manisLurus and statusJari.kelingkingLurus)
            and not menundukTajam
        )
        cubitKiriTerpenuhi = cubitKiriDiizinkan and (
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
                (
                    self._statusSekarang == StatusGestur.SIAP_CUBIT
                    and rasioCubitKiri <= (self._config.ambangCubitMasuk - _MARGIN_CUBIT_JELAS)
                )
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
        if posturScroll:
            # tahan kursor sampai postur dua jari terbukti bertahan agar satu frame salah baca diabaikan
            if self._statusSekarang != StatusGestur.SCROLL:
                if self._waktuMulaiPosturScrollMs is None:
                    self._waktuMulaiPosturScrollMs = waktuMs
                if (waktuMs - self._waktuMulaiPosturScrollMs) < self._config.durasiKonfirmasiScrollMs:
                    statusTunggu = (
                        StatusGestur.GERAK
                        if self._statusSekarang == StatusGestur.GERAK
                        else StatusGestur.DIAM
                    )
                    return self._buatHasil(statusTunggu, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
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

            # tahan titik netral di deadzone, juga saat jempol mendekat karena bersiap klik kanan
            if abs(simpanganY) <= self._config.deadzoneScroll or (
                rasioCubitKanan < _RASIO_JEMPOL_MIN_SCROLL and not dukungScroll
            ):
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
        if rasioCubitKiri <= self._config.ambangPreCubit and cubitKiriDiizinkan:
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
            and self._bolehKlikKanan
            and arahTelunjuk < _ARAH_MENUNDUK
            and _selisihKedalamanNorm(landmark[4], landmark[12], dataTangan.skalaTelapak, rasioAspek)
            <= _BATAS_BEDA_Z_CUBIT_MAKS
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
            if self._statusSekarang == StatusGestur.SCROLL or self._apakahSedangTahanPascaScroll(waktuMs):
                return self._buatHasil(StatusGestur.GERAK, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            if self._apakahSedangTahanPascaKlik(
                rasioCubitKiri,
                pusatTelapak,
                dataTangan.skalaTelapak,
                rasioAspek,
                waktuMs,
            ):
                return self._buatHasil(StatusGestur.GERAK, [], rasioCubitKiri, rasioCubitKanan, waktuMs)
            if not menundukTajam and self._apakahSedangMenutupCubit(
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
