from dataclasses import dataclass, fields
import json
import math
from pathlib import Path


def _validasiAngka(namaField: str, nilaiField: object, wajibInt: bool = False) -> None:
    if isinstance(nilaiField, bool):
        raise ValueError(f"{namaField} harus berupa angka, bukan boolean")
    if wajibInt:
        if not isinstance(nilaiField, int):
            raise ValueError(f"{namaField} harus berupa bilangan bulat")
        return
    if not isinstance(nilaiField, (int, float)) or not math.isfinite(nilaiField):
        raise ValueError(f"{namaField} harus berupa angka valid")


@dataclass(frozen=True)
class AreaAktif:
    marginKiri: float = 0.18
    marginKanan: float = 0.18
    marginAtas: float = 0.08
    marginBawah: float = 0.32

    def __post_init__(self) -> None:
        daftarMargin = (
            ("marginKiri", self.marginKiri),
            ("marginKanan", self.marginKanan),
            ("marginAtas", self.marginAtas),
            ("marginBawah", self.marginBawah),
        )
        for namaMargin, nilaiMargin in daftarMargin:
            _validasiAngka(namaMargin, nilaiMargin)
            if nilaiMargin < 0.0:
                raise ValueError(f"{namaMargin} tidak boleh negatif")

        # pastikan area aktif tidak terbalik atau nol
        if self.marginKiri + self.marginKanan >= 1.0:
            raise ValueError("Jumlah marginKiri dan marginKanan harus kurang dari 1.0")
        if self.marginAtas + self.marginBawah >= 1.0:
            raise ValueError("Jumlah marginAtas dan marginBawah harus kurang dari 1.0")


@dataclass(frozen=True)
class ConfigAplikasi:
    indexKamera: int = 0
    lebarFrame: int = 640
    tinggiFrame: int = 480
    targetFps: int = 30
    mirrorHorizontal: bool = True
    areaAktif: AreaAktif = AreaAktif()
    minCutoff: float = 0.55
    beta: float = 0.007
    dCutoff: float = 1.0
    deadzoneKursorPx: float = 3.5
    ambangPreCubit: float = 0.29
    ambangCubitMasuk: float = 0.23
    ambangCubitKeluar: float = 0.28
    ambangDragKeluar: float = 0.29
    ambangKlikKananMasuk: float = 0.25
    ambangKlikKananKeluar: float = 0.32
    durasiDragMs: int = 450
    durasiKonfirmasiLepasDragMs: int = 40
    durasiKonfirmasiCubitMs: int = 20
    durasiKonfirmasiKlikKananMs: int = 60
    durasiKonfirmasiTunjukMs: int = 60
    masaBerlakuTunjukMs: int = 500
    masaBerlakuDuaJariMs: int = 2000
    durasiToleransiKedipMs: int = 100
    durasiKonfirmasiScrollMs: int = 60
    jedaDoubleClickMs: int = 500
    radiusDoubleClickPx: int = 90
    durasiPauseTelapakMs: int = 1500
    cooldownPauseMs: int = 1000
    batasFrameLepasKunciTangan: int = 5
    deadzoneScroll: float = 0.045
    sensitivitasScroll: float = 1800.0
    rentangScrollPenuh: float = 0.16
    invertScroll: bool = False
    pakaiSemuaMonitor: bool = False
    lebarHud: int = 360
    tinggiHud: int = 270
    tampilHudAwal: bool = True
    tampilMiniStatus: bool = True
    durasiPudarMiniStatusMs: int = 2500
    maksTangan: int = 1
    jedaMasukIdleMs: int = 1500
    intervalInferensiIdleMs: int = 85
    pathModel: str = "models/hand_landmarker.task"

    def __post_init__(self) -> None:
        if not isinstance(self.areaAktif, AreaAktif):
            raise ValueError("areaAktif harus berupa instance AreaAktif")

        fieldInt = (
            "indexKamera",
            "lebarFrame",
            "tinggiFrame",
            "targetFps",
            "durasiDragMs",
            "durasiKonfirmasiLepasDragMs",
            "durasiKonfirmasiCubitMs",
            "durasiKonfirmasiKlikKananMs",
            "durasiKonfirmasiTunjukMs",
            "masaBerlakuTunjukMs",
            "masaBerlakuDuaJariMs",
            "durasiToleransiKedipMs",
            "durasiKonfirmasiScrollMs",
            "jedaDoubleClickMs",
            "radiusDoubleClickPx",
            "durasiPauseTelapakMs",
            "cooldownPauseMs",
            "batasFrameLepasKunciTangan",
            "lebarHud",
            "tinggiHud",
            "durasiPudarMiniStatusMs",
            "maksTangan",
            "jedaMasukIdleMs",
            "intervalInferensiIdleMs",
        )
        for namaField in fieldInt:
            _validasiAngka(namaField, getattr(self, namaField), wajibInt=True)

        fieldFloat = (
            "minCutoff",
            "beta",
            "dCutoff",
            "deadzoneKursorPx",
            "ambangPreCubit",
            "ambangCubitMasuk",
            "ambangCubitKeluar",
            "ambangDragKeluar",
            "ambangKlikKananMasuk",
            "ambangKlikKananKeluar",
            "deadzoneScroll",
            "sensitivitasScroll",
            "rentangScrollPenuh",
        )
        for namaField in fieldFloat:
            _validasiAngka(namaField, getattr(self, namaField))

        for namaField in (
            "mirrorHorizontal",
            "invertScroll",
            "pakaiSemuaMonitor",
            "tampilHudAwal",
            "tampilMiniStatus",
        ):
            if not isinstance(getattr(self, namaField), bool):
                raise ValueError(f"{namaField} harus berupa boolean")

        if not isinstance(self.pathModel, str) or not self.pathModel.strip():
            raise ValueError("pathModel harus berupa teks path yang tidak kosong")

        if self.indexKamera < 0:
            raise ValueError("indexKamera tidak boleh negatif")
        if self.lebarFrame <= 0 or self.tinggiFrame <= 0 or self.targetFps <= 0:
            raise ValueError("Dimensi kamera dan targetFps harus lebih besar dari 0")
        if self.lebarHud <= 0 or self.tinggiHud <= 0:
            raise ValueError("Dimensi HUD harus lebih besar dari 0")
        if self.durasiPudarMiniStatusMs < 0:
            raise ValueError("durasiPudarMiniStatusMs tidak boleh negatif")
        if self.maksTangan not in (1, 2):
            raise ValueError("maksTangan harus bernilai 1 atau 2")
        if self.jedaMasukIdleMs < 0 or self.intervalInferensiIdleMs < 0:
            raise ValueError("Parameter idle tidak boleh negatif")

        # validasi histeresis gestur agar state machine tidak berosilasi
        if not (0.0 < self.ambangCubitMasuk < self.ambangCubitKeluar <= self.ambangPreCubit):
            raise ValueError(
                "Harus memenuhi 0 < ambangCubitMasuk < ambangCubitKeluar <= ambangPreCubit"
            )
        if self.ambangDragKeluar < self.ambangCubitKeluar:
            raise ValueError("Harus memenuhi ambangCubitKeluar <= ambangDragKeluar")
        if not (0.0 < self.ambangKlikKananMasuk < self.ambangKlikKananKeluar):
            raise ValueError(
                "Harus memenuhi 0 < ambangKlikKananMasuk < ambangKlikKananKeluar"
            )

        if self.minCutoff <= 0.0 or self.dCutoff <= 0.0 or self.beta < 0.0 or self.deadzoneKursorPx < 0.0:
            raise ValueError("Parameter One-Euro Filter tidak valid")
        if (
            self.durasiDragMs < 0
            or self.durasiKonfirmasiLepasDragMs < 0
            or self.durasiKonfirmasiCubitMs < 0
            or self.durasiKonfirmasiKlikKananMs < 0
            or self.durasiKonfirmasiTunjukMs < 0
            or self.masaBerlakuTunjukMs < 0
            or self.masaBerlakuDuaJariMs < 0
            or self.durasiToleransiKedipMs < 0
            or self.durasiKonfirmasiScrollMs < 0
            or self.jedaDoubleClickMs < 0
            or self.radiusDoubleClickPx < 0
            or self.durasiPauseTelapakMs < 0
            or self.cooldownPauseMs < 0
        ):
            raise ValueError("Durasi dan radius gestur tidak boleh negatif")
        if self.batasFrameLepasKunciTangan <= 0:
            raise ValueError("batasFrameLepasKunciTangan harus lebih besar dari 0")
        if self.deadzoneScroll < 0.0 or self.sensitivitasScroll <= 0.0 or self.rentangScrollPenuh <= 0.0:
            raise ValueError("Parameter scroll tidak valid")


def muatConfig(pathConfig: Path | None = None) -> ConfigAplikasi:
    if pathConfig is None:
        return ConfigAplikasi()

    pathTarget = Path(pathConfig)
    if not pathTarget.exists():
        return ConfigAplikasi()

    try:
        teksJson = pathTarget.read_text(encoding="utf-8")
        dataJson = json.loads(teksJson)
    except json.JSONDecodeError as err:
        raise ValueError(f"File konfigurasi JSON rusak: {err}") from err

    if not isinstance(dataJson, dict):
        raise ValueError("Isi file konfigurasi harus berupa objek JSON")

    areaAktif = AreaAktif()
    if "areaAktif" in dataJson:
        dataAreaMentah = dataJson["areaAktif"]
        if not isinstance(dataAreaMentah, dict):
            raise ValueError("Bagian areaAktif pada konfigurasi harus berupa objek JSON")
        namaFieldArea = {itemField.name for itemField in fields(AreaAktif)}
        dataAreaValid = {
            kunci: nilai
            for kunci, nilai in dataAreaMentah.items()
            if kunci in namaFieldArea
        }
        areaAktif = AreaAktif(**dataAreaValid)

    if "durasiKepalPauseMs" in dataJson and "durasiPauseTelapakMs" not in dataJson:
        dataJson["durasiPauseTelapakMs"] = dataJson["durasiKepalPauseMs"]

    # abaikan key tak dikenal agar kompatibel dengan versi config berbeda
    namaFieldConfig = {itemField.name for itemField in fields(ConfigAplikasi)} - {"areaAktif"}
    dataConfigValid = {
        kunci: nilai
        for kunci, nilai in dataJson.items()
        if kunci in namaFieldConfig
    }
    return ConfigAplikasi(**dataConfigValid, areaAktif=areaAktif)
