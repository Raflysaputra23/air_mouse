import math

from air_mouse.config import AreaAktif


def _hitungAlpha(dt: float, cutoff: float) -> float:
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


def _validasiParameterFilter(namaParam: str, nilaiParam: float, bolehNol: bool = False) -> None:
    if isinstance(nilaiParam, bool) or not isinstance(nilaiParam, (int, float)) or not math.isfinite(nilaiParam):
        raise ValueError(f"{namaParam} harus berupa angka valid")
    if bolehNol:
        if nilaiParam < 0.0:
            raise ValueError(f"{namaParam} tidak boleh negatif")
    elif nilaiParam <= 0.0:
        raise ValueError(f"{namaParam} harus lebih besar dari 0")


class _FilterSatuSumbu:
    def __init__(self) -> None:
        self.nilaiTerakhir: float = 0.0
        self.turunanTerakhir: float = 0.0

    def inisialisasi(self, nilaiAwal: float) -> None:
        self.nilaiTerakhir = nilaiAwal
        self.turunanTerakhir = 0.0

    def perbarui(
        self,
        nilaiMentah: float,
        dt: float,
        minCutoff: float,
        beta: float,
        dCutoff: float,
    ) -> float:
        # hitung kecepatan terfilter untuk menentukan cutoff adaptif
        turunanMentah = (nilaiMentah - self.nilaiTerakhir) / dt
        alphaTurunan = _hitungAlpha(dt, dCutoff)
        turunanHalus = alphaTurunan * turunanMentah + (1.0 - alphaTurunan) * self.turunanTerakhir
        self.turunanTerakhir = turunanHalus

        cutoffAdaptif = minCutoff + beta * abs(turunanHalus)
        alphaNilai = _hitungAlpha(dt, cutoffAdaptif)
        nilaiHalus = alphaNilai * nilaiMentah + (1.0 - alphaNilai) * self.nilaiTerakhir
        self.nilaiTerakhir = nilaiHalus
        return nilaiHalus


class FilterSatuEuro2D:
    # ini filter One-Euro 2D untuk meredam jitter tanpa mengorbankan respons gerak cepat
    def __init__(
        self,
        minCutoff: float = 0.55,
        beta: float = 0.007,
        dCutoff: float = 1.0,
        deadzonePx: float = 3.5,
    ) -> None:
        _validasiParameterFilter("minCutoff", minCutoff)
        _validasiParameterFilter("beta", beta, bolehNol=True)
        _validasiParameterFilter("dCutoff", dCutoff)
        _validasiParameterFilter("deadzonePx", deadzonePx, bolehNol=True)
        self.minCutoff = float(minCutoff)
        self.beta = float(beta)
        self.dCutoff = float(dCutoff)
        self.deadzonePx = float(deadzonePx)
        self._waktuSebelumnya: float | None = None
        self._sumbuX = _FilterSatuSumbu()
        self._sumbuY = _FilterSatuSumbu()
        self._xTampil: float = 0.0
        self._yTampil: float = 0.0

    def reset(self) -> None:
        self._waktuSebelumnya = None
        self._sumbuX.inisialisasi(0.0)
        self._sumbuY.inisialisasi(0.0)
        self._xTampil = 0.0
        self._yTampil = 0.0

    def saring(self, x: float, y: float, waktuDetik: float) -> tuple[float, float]:
        xSekarang = float(x)
        ySekarang = float(y)
        waktuSekarang = float(waktuDetik)

        if self._waktuSebelumnya is None:
            self._waktuSebelumnya = waktuSekarang
            self._sumbuX.inisialisasi(xSekarang)
            self._sumbuY.inisialisasi(ySekarang)
            self._xTampil = xSekarang
            self._yTampil = ySekarang
            return (self._xTampil, self._yTampil)

        dt = waktuSekarang - self._waktuSebelumnya
        # cegah pembagian nol saat timestamp frame duplikat atau mundur
        if not math.isfinite(dt) or dt <= 0.0:
            return (self._xTampil, self._yTampil)

        self._waktuSebelumnya = waktuSekarang
        xHalus = self._sumbuX.perbarui(xSekarang, dt, self.minCutoff, self.beta, self.dCutoff)
        yHalus = self._sumbuY.perbarui(ySekarang, dt, self.minCutoff, self.beta, self.dCutoff)

        if self.deadzonePx <= 0.0:
            self._xTampil = xHalus
            self._yTampil = yHalus
            return (self._xTampil, self._yTampil)

        # tahan getaran mikro dalam deadzone lunak lalu lepaskan mulus ke target 1:1
        dx = xHalus - self._xTampil
        dy = yHalus - self._yTampil
        jarak = math.hypot(dx, dy)
        if jarak <= self.deadzonePx:
            return (self._xTampil, self._yTampil)

        rentangTransisi = self.deadzonePx * 3.0
        progresLepas = min(1.0, (jarak - self.deadzonePx) / rentangTransisi)
        jarakGeser = jarak - (self.deadzonePx * (1.0 - progresLepas))
        rasioGeser = jarakGeser / jarak
        self._xTampil += dx * rasioGeser
        self._yTampil += dy * rasioGeser
        return (self._xTampil, self._yTampil)


def _petakanSatuSumbuHalus(
    nilaiNorm: float,
    marginAwal: float,
    marginAkhir: float,
    ukuranLayar: int,
) -> float:
    rentangAktif = 1.0 - (marginAwal + marginAkhir)
    rasio = (nilaiNorm - marginAwal) / rentangAktif
    rasioTerkunci = max(0.0, min(1.0, rasio))
    return rasioTerkunci * (ukuranLayar - 1)


def petakanKeLayarHalus(
    xNorm: float,
    yNorm: float,
    areaAktif: AreaAktif,
    lebarLayar: int,
    tinggiLayar: int,
) -> tuple[float, float]:
    if (
        isinstance(lebarLayar, bool)
        or isinstance(tinggiLayar, bool)
        or not isinstance(lebarLayar, int)
        or not isinstance(tinggiLayar, int)
        or lebarLayar <= 0
        or tinggiLayar <= 0
    ):
        raise ValueError("lebarLayar dan tinggiLayar harus bilangan bulat positif")

    xLayar = _petakanSatuSumbuHalus(xNorm, areaAktif.marginKiri, areaAktif.marginKanan, lebarLayar)
    yLayar = _petakanSatuSumbuHalus(yNorm, areaAktif.marginAtas, areaAktif.marginBawah, tinggiLayar)
    return (xLayar, yLayar)


def petakanKeLayar(
    xNorm: float,
    yNorm: float,
    areaAktif: AreaAktif,
    lebarLayar: int,
    tinggiLayar: int,
) -> tuple[int, int]:
    xHalus, yHalus = petakanKeLayarHalus(xNorm, yNorm, areaAktif, lebarLayar, tinggiLayar)
    return (round(xHalus), round(yHalus))
