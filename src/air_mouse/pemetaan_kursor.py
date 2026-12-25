from typing import Any

from air_mouse.config import ConfigAplikasi
from air_mouse.filter_halus import petakanKeLayarHalus
from air_mouse.mesin_gestur import DataTangan, StatusGestur

_STATUS_RESET_FILTER = (
    StatusGestur.TIDAK_ADA_TANGAN,
    StatusGestur.PAUSE,
    StatusGestur.DIAM,
    StatusGestur.SCROLL,
    StatusGestur.SIAP_CUBIT,
    StatusGestur.CUBIT_KIRI_TAHAN,
    StatusGestur.CUBIT_KANAN,
)


def hitungPosisiLayar(
    dataTangan: DataTangan | None,
    statusSebelumnya: StatusGestur,
    config: ConfigAplikasi,
    filterHalus: Any,
    lebarLayar: int,
    tinggiLayar: int,
    waktuMs: int,
) -> tuple[int, int] | None:
    if dataTangan is None or len(dataTangan.titikLandmark) < 21:
        return None
    ujungTelunjuk = dataTangan.titikLandmark[8]
    xMentah, yMentah = petakanKeLayarHalus(
        ujungTelunjuk[0],
        ujungTelunjuk[1],
        config.areaAktif,
        lebarLayar,
        tinggiLayar,
    )
    # reset filter saat tangan masuk atau keluar dari gestur non-kursor agar tidak melompat
    if statusSebelumnya in _STATUS_RESET_FILTER:
        filterHalus.reset()
    xHalus, yHalus = filterHalus.saring(xMentah, yMentah, waktuMs / 1000.0)
    return (int(round(xHalus)), int(round(yHalus)))
