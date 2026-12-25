import argparse
from dataclasses import dataclass
import math
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

from air_mouse.config import ConfigAplikasi, muatConfig
from air_mouse.filter_halus import FilterSatuEuro2D
from air_mouse.mesin_gestur import (
    KlikKanan,
    KlikKiri,
    MesinGestur,
    MulaiDrag,
    PindahKursor,
    ScrollVertikal,
    StatusGestur,
)
from air_mouse.pelacak_tangan import PelacakTangan
from air_mouse.pemetaan_kursor import hitungPosisiLayar
from air_mouse.perekam_gestur import muatRekaman

_LEBAR_LAYAR = 1920
_TINGGI_LAYAR = 1080
_NAMA_AKSI = ("klik", "dobel", "drag", "klikKanan", "scroll", "pause")

# aksi yang seharusnya muncul di tiap sesi, selain ini dihitung salah
_HARAPAN: dict[str, dict[str, int]] = {
    "klik_kiri": {"klik": 10},
    "double_click": {"klik": 10, "dobel": 5},
    "drag": {"drag": 5},
    "klik_kanan": {"klikKanan": 10},
    "scroll": {"scroll": 1},
    "telapak": {"pause": 1},
    "klik_depan": {"klik": 10},
    "double_depan": {"klik": 16, "dobel": 8},
    "drag_depan": {"drag": 5},
    "klik_kanan_depan": {"klikKanan": 8},
    "double_biasa": {"klik": 16, "dobel": 8},
    "klik_kanan_biasa": {"klikKanan": 8},
    "klik_taskbar": {"klik": 8},
    "drag_taskbar": {"drag": 4},
    "scroll_depan": {"scroll": 1},
    "scroll_bawah": {"scroll": 1},
}


@dataclass(frozen=True)
class HasilSesi:
    aksi: dict[str, int]
    salah: int
    terlewat: int
    pindahStatusPerDetik: float
    getaranPx: float
    persenTanpaTangan: float
    fps: float


def _keHasilMentah(frame: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        hand_landmarks=[tangan["titik"] for tangan in frame["tangan"]],
        handedness=[
            [SimpleNamespace(category_name=tangan["sisi"])] if tangan.get("sisi") else []
            for tangan in frame["tangan"]
        ],
    )


def _hitungGetaran(posisi: list[tuple[int, int]]) -> float:
    # persentil 95 langkah antar frame, sehingga geseran pelan tangan tidak dianggap getaran
    langkah = sorted(math.dist(awal, akhir) for awal, akhir in zip(posisi, posisi[1:]))
    return langkah[int(0.95 * (len(langkah) - 1))] if langkah else 0.0


def _nilaiSesi(label: str, daftarFrame: list[dict[str, Any]], config: ConfigAplikasi) -> HasilSesi:
    pelacak = PelacakTangan(
        Path(config.pathModel),
        detector=SimpleNamespace(),
        batasFrameLepasKunci=config.batasFrameLepasKunciTangan,
        maksTangan=config.maksTangan,
    )
    filterHalus = FilterSatuEuro2D(config.minCutoff, config.beta, config.dCutoff, config.deadzoneKursorPx)
    mesin = MesinGestur(config)
    status = StatusGestur.TIDAK_ADA_TANGAN
    aksi = dict.fromkeys(_NAMA_AKSI, 0)
    posisi: list[tuple[int, int]] = []
    jumlahPindah = 0
    scrollBerjalan = False

    for frame in daftarFrame:
        waktuMs = int(frame["waktuMs"])
        data = pelacak.prosesHasilDeteksi(_keHasilMentah(frame), waktuMs, float(frame["rasioAspek"]))
        posisiLayar = hitungPosisiLayar(
            data, status, config, filterHalus, _LEBAR_LAYAR, _TINGGI_LAYAR, waktuMs
        )
        hasil = mesin.evaluasi(data, posisiLayar, waktuMs)
        for perintah in hasil.daftarPerintah:
            if isinstance(perintah, KlikKiri):
                aksi["klik"] += 1
                aksi["dobel"] += hasil.labelHud == "DBL-CLICK"
            elif isinstance(perintah, MulaiDrag):
                aksi["drag"] += 1
            elif isinstance(perintah, KlikKanan):
                aksi["klikKanan"] += 1
            elif isinstance(perintah, PindahKursor):
                posisi.append((perintah.x, perintah.y))
            elif isinstance(perintah, ScrollVertikal) and not scrollBerjalan:
                # satu rangkaian scroll dihitung satu kejadian
                aksi["scroll"] += 1
                scrollBerjalan = True
        if hasil.status != StatusGestur.SCROLL:
            scrollBerjalan = False
        if hasil.status == StatusGestur.PAUSE and status != StatusGestur.PAUSE:
            aksi["pause"] += 1
        jumlahPindah += hasil.status != status
        status = hasil.status

    harapan = _HARAPAN.get(label, {})
    terlewat = sum(max(0, jumlah - aksi[nama]) for nama, jumlah in harapan.items())
    # klik ganda sudah terhitung sebagai klik, dan scroll boleh terjadi berkali-kali di sesinya
    salah = sum(
        max(0, aksi[nama] - harapan.get(nama, 0))
        for nama in _NAMA_AKSI
        if nama != "dobel" and not (nama == "scroll" and label.startswith("scroll"))
    )
    durasiDetik = (daftarFrame[-1]["waktuMs"] - daftarFrame[0]["waktuMs"]) / 1000.0
    tanpaTangan = sum(not frame["tangan"] for frame in daftarFrame)
    return HasilSesi(
        aksi=aksi,
        salah=salah,
        terlewat=terlewat,
        pindahStatusPerDetik=jumlahPindah / durasiDetik if durasiDetik > 0 else 0.0,
        getaranPx=_hitungGetaran(posisi),
        persenTanpaTangan=100.0 * tanpaTangan / len(daftarFrame),
        fps=(len(daftarFrame) - 1) / durasiDetik if durasiDetik > 0 else 0.0,
    )


def evaluasiRekaman(daftarFrame: list[dict[str, Any]], config: ConfigAplikasi) -> dict[str, HasilSesi]:
    perLabel: dict[str, list[dict[str, Any]]] = {}
    for frame in daftarFrame:
        perLabel.setdefault(frame["label"], []).append(frame)
    return {label: _nilaiSesi(label, frame, config) for label, frame in perLabel.items()}


def formatLaporan(hasilPerLabel: dict[str, HasilSesi]) -> str:
    baris = [
        f"{'sesi':<18}{'salah':>6}{'lewat':>6}{'klik':>6}{'dobel':>6}{'drag':>6}{'kanan':>6}"
        f"{'scroll':>7}{'pause':>6}{'pindah/dtk':>11}{'hilang%':>9}{'fps':>5}"
    ]
    for label, hasil in hasilPerLabel.items():
        aksi = hasil.aksi
        baris.append(
            f"{label:<18}{hasil.salah:>6}{hasil.terlewat:>6}{aksi['klik']:>6}{aksi['dobel']:>6}"
            f"{aksi['drag']:>6}{aksi['klikKanan']:>6}{aksi['scroll']:>7}{aksi['pause']:>6}"
            f"{hasil.pindahStatusPerDetik:>11.1f}{hasil.persenTanpaTangan:>9.1f}{hasil.fps:>5.0f}"
        )
    totalSalah = sum(hasil.salah for hasil in hasilPerLabel.values())
    totalLewat = sum(hasil.terlewat for hasil in hasilPerLabel.values())
    baris.append(f"{'TOTAL':<18}{totalSalah:>6}{totalLewat:>6}")
    if "tunjuk_diam" in hasilPerLabel:
        baris.append(f"Getaran kursor saat menunjuk diam: {hasilPerLabel['tunjuk_diam'].getaranPx:.1f} px per frame")
    return "\n".join(baris)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="air-mouse-evaluasi",
        description="Putar ulang rekaman gestur dan hitung aksi yang salah atau terlewat.",
    )
    parser.add_argument("berkas", type=Path, nargs="+", help="Berkas rekaman JSONL")
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    args = parser.parse_args(argv)
    try:
        config = muatConfig(args.config)
        for pathBerkas in args.berkas:
            print(f"\n=== {pathBerkas} ===")
            print(formatLaporan(evaluasiRekaman(muatRekaman(pathBerkas), config)))
    except (ValueError, OSError) as err:
        print(f"Evaluasi gagal: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
