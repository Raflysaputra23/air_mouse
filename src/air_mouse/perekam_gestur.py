import argparse
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
import json
from pathlib import Path
import sys
import time
from typing import Any

import cv2

from air_mouse.config import muatConfig
from air_mouse.kamera import ErrorKamera, KameraThread
from air_mouse.pelacak_tangan import PelacakTangan, pastikanModelTersedia

_NAMA_JENDELA = "Air Mouse Rekam"
_DURASI_HITUNG_MUNDUR_MS = 3000
_JEDA_AWAL_ABA_MS = 1000


@dataclass(frozen=True)
class SesiRekam:
    label: str
    judul: str
    petunjuk: str
    durasiMs: int
    # jumlah pengulangan > 0 memunculkan aba-aba bernomor di layar
    jumlahAba: int = 0


def _sesiBerulang(label: str, judul: str, petunjuk: str, jumlah: int, jedaMs: int) -> SesiRekam:
    return SesiRekam(label, judul, petunjuk, _JEDA_AWAL_ABA_MS + jumlah * jedaMs, jumlah)


DAFTAR_SESI: tuple[SesiRekam, ...] = (
    SesiRekam("tunjuk_diam", "Menunjuk diam", "Angkat telunjuk saja, tahan sediam mungkin", 8000),
    SesiRekam("tunjuk_gerak", "Menunjuk bergerak", "Gerakkan telunjuk ke segala arah, jangan mencubit", 12000),
    _sesiBerulang("klik_kiri", "Klik kiri 10x", "Menunjuk, lalu cubit cepat 1x tiap aba-aba", 10, 2000),
    _sesiBerulang("double_click", "Double click 5x", "Menunjuk, lalu cubit cepat 2x tiap aba-aba", 5, 3000),
    _sesiBerulang("drag", "Drag 5x", "Cubit, tahan sambil geser 2 detik, lalu buka", 5, 4500),
    _sesiBerulang("klik_kanan", "Klik kanan 10x", "Angkat 2 jari, cubit jempol dan jari tengah", 10, 2500),
    SesiRekam("scroll", "Scroll", "Angkat 2 jari, geser naik turun perlahan", 12000),
    SesiRekam("mengepal", "Mengepal", "Kepalkan tangan sambil digeser-geser", 8000),
    SesiRekam("telapak", "Telapak terbuka", "Angkat telapak, 5 jari terbuka, tahan sampai selesai", 4000),
    SesiRekam("santai", "Tangan santai", "Mengetik, garuk, pegang gelas. Jangan beri gestur", 20000),
    SesiRekam("keluar_masuk", "Keluar masuk kamera", "Tangan santai keluar masuk kamera berulang kali", 15000),
)

# posisi telapak condong ke kamera, plus dua gestur yang paling sulit di posisi biasa
_SESI_KAMERA: tuple[SesiRekam, ...] = (
    SesiRekam("tunjuk_depan", "Menunjuk ke arah kamera", "Condongkan tangan ke kamera, gerakkan telunjuk", 12000),
    _sesiBerulang("klik_depan", "Klik kiri ke arah kamera 10x", "Tangan condong ke kamera, cubit cepat 1x", 10, 2000),
    _sesiBerulang("double_depan", "Double click ke arah kamera 8x", "Tangan condong ke kamera, cubit cepat 2x", 8, 2500),
    _sesiBerulang("drag_depan", "Drag ke arah kamera 5x", "Tangan condong, cubit tahan geser 2 detik, buka", 5, 4500),
    _sesiBerulang("klik_kanan_depan", "Klik kanan ke arah kamera 8x", "Condong: angkat 2 jari, cubit jempol-tengah", 8, 3000),
    _sesiBerulang("double_biasa", "Double click posisi biasa 8x", "Seperti sehari-hari, cubit cepat 2x", 8, 2500),
    _sesiBerulang("klik_kanan_biasa", "Klik kanan posisi biasa 8x", "Menunjuk, angkat 2 jari, cubit jempol-tengah", 8, 3000),
    SesiRekam("santai_depan", "Santai di depan kamera", "Gerakkan tangan bebas, jangan beri gestur", 15000),
)

# jari menunduk ke taskbar mudah terbaca mencubit, dan dua jari condong mudah terbaca satu jari
_SESI_TASKBAR: tuple[SesiRekam, ...] = (
    SesiRekam("tunjuk_taskbar", "Menunjuk ke taskbar", "Turun ke taskbar, geser kiri kanan, jangan cubit", 20000),
    _sesiBerulang("klik_taskbar", "Klik ikon taskbar 8x", "Tunjuk ke taskbar, lalu cubit cepat 1x", 8, 2500),
    _sesiBerulang("drag_taskbar", "Drag di bagian bawah 4x", "Di dekat taskbar: cubit, geser 2 detik, buka", 4, 4500),
    SesiRekam("scroll_depan", "Scroll condong ke kamera", "2 jari ke arah kamera, geser naik turun", 15000),
    SesiRekam("scroll_bawah", "Scroll posisi rendah", "2 jari condong dan agak turun, geser naik turun", 12000),
)

PAKET_SESI: dict[str, tuple[SesiRekam, ...]] = {
    "lengkap": DAFTAR_SESI,
    "kamera": _SESI_KAMERA,
    "taskbar": _SESI_TASKBAR,
}


class FaseRekam(Enum):
    TUNGGU = "TUNGGU"
    HITUNG_MUNDUR = "HITUNG_MUNDUR"
    REKAM = "REKAM"
    SELESAI = "SELESAI"


def _ubahTitik(daftarTitik: Any) -> list[list[float]]:
    return [[float(titik.x), float(titik.y), float(titik.z)] for titik in daftarTitik]


def _ubahHasilMentah(hasil: Any) -> list[dict[str, Any]]:
    daftarSisi = getattr(hasil, "handedness", None) or []
    daftarDunia = getattr(hasil, "hand_world_landmarks", None) or []
    daftarTangan = []
    for indeks, tangan in enumerate(getattr(hasil, "hand_landmarks", None) or []):
        kategori = daftarSisi[indeks] if indeks < len(daftarSisi) else None
        data: dict[str, Any] = {
            "titik": _ubahTitik(tangan),
            "sisi": getattr(kategori[0], "category_name", None) if kategori else None,
        }
        if indeks < len(daftarDunia):
            data["dunia"] = _ubahTitik(daftarDunia[indeks])
        daftarTangan.append(data)
    return daftarTangan


class PerekamSesi:
    # pengatur urutan sesi rekam tanpa ketergantungan kamera maupun jendela
    def __init__(
        self,
        daftarSesi: tuple[SesiRekam, ...] = DAFTAR_SESI,
        durasiHitungMundurMs: int = _DURASI_HITUNG_MUNDUR_MS,
    ) -> None:
        self._daftarSesi = daftarSesi
        self._durasiHitungMundurMs = durasiHitungMundurMs
        self._indeks = 0
        self._waktuMulaiFaseMs = 0
        self._framePerSesi: dict[str, list[dict[str, Any]]] = {}
        self.fase = FaseRekam.TUNGGU

    @property
    def sesiAktif(self) -> SesiRekam | None:
        return self._daftarSesi[self._indeks] if self._indeks < len(self._daftarSesi) else None

    @property
    def nomorSesi(self) -> int:
        return min(self._indeks + 1, len(self._daftarSesi))

    @property
    def jumlahSesi(self) -> int:
        return len(self._daftarSesi)

    def sisaFaseMs(self, waktuMs: int) -> int:
        sesi = self.sesiAktif
        if sesi is None or self.fase not in (FaseRekam.HITUNG_MUNDUR, FaseRekam.REKAM):
            return 0
        durasi = self._durasiHitungMundurMs if self.fase == FaseRekam.HITUNG_MUNDUR else sesi.durasiMs
        return max(0, durasi - (waktuMs - self._waktuMulaiFaseMs))

    def nomorAba(self, waktuMs: int) -> int:
        sesi = self.sesiAktif
        if sesi is None or sesi.jumlahAba <= 0 or self.fase != FaseRekam.REKAM:
            return 0
        berjalan = waktuMs - self._waktuMulaiFaseMs - _JEDA_AWAL_ABA_MS
        if berjalan < 0:
            return 0
        jedaMs = (sesi.durasiMs - _JEDA_AWAL_ABA_MS) // sesi.jumlahAba
        return min(sesi.jumlahAba, berjalan // jedaMs + 1)

    def semuaFrame(self) -> list[dict[str, Any]]:
        return [
            frame
            for sesi in self._daftarSesi
            for frame in self._framePerSesi.get(sesi.label, [])
        ]

    def _masukFase(self, fase: FaseRekam, waktuMs: int) -> None:
        self.fase = fase
        self._waktuMulaiFaseMs = waktuMs

    def majukan(self, waktuMs: int, aksi: str | None, hasilMentah: Any, rasioAspek: float) -> bool:
        # kembalikan True tepat saat satu sesi selesai direkam
        if aksi == "ulangi" and self.fase in (FaseRekam.TUNGGU, FaseRekam.SELESAI) and self._indeks > 0:
            self._indeks -= 1
            self._framePerSesi.pop(self._daftarSesi[self._indeks].label, None)
            self._masukFase(FaseRekam.TUNGGU, waktuMs)
            return False

        sesi = self.sesiAktif
        if sesi is None:
            return False
        if self.fase == FaseRekam.TUNGGU:
            if aksi == "mulai":
                self._masukFase(FaseRekam.HITUNG_MUNDUR, waktuMs)
            return False
        if self.fase == FaseRekam.HITUNG_MUNDUR:
            if self.sisaFaseMs(waktuMs) > 0:
                return False
            self._framePerSesi[sesi.label] = []
            self._masukFase(FaseRekam.REKAM, waktuMs)
        if self.sisaFaseMs(waktuMs) <= 0:
            self._indeks += 1
            self._masukFase(FaseRekam.SELESAI if self.sesiAktif is None else FaseRekam.TUNGGU, waktuMs)
            return True
        self._framePerSesi[sesi.label].append(
            {
                "label": sesi.label,
                "waktuMs": int(waktuMs),
                "rasioAspek": float(rasioAspek),
                "tangan": _ubahHasilMentah(hasilMentah),
            }
        )
        return False


def simpanRekaman(pathBerkas: Path, daftarFrame: list[dict[str, Any]]) -> None:
    pathBerkas.parent.mkdir(parents=True, exist_ok=True)
    with pathBerkas.open("w", encoding="utf-8") as berkas:
        for frame in daftarFrame:
            berkas.write(json.dumps(frame, separators=(",", ":")) + "\n")


def muatRekaman(pathBerkas: Path) -> list[dict[str, Any]]:
    daftarFrame = []
    with Path(pathBerkas).open(encoding="utf-8") as berkas:
        for nomor, baris in enumerate(berkas, start=1):
            if not baris.strip():
                continue
            try:
                frame = json.loads(baris)
                daftarFrame.append({kunci: frame[kunci] for kunci in ("label", "waktuMs", "rasioAspek", "tangan")})
            except (json.JSONDecodeError, KeyError, TypeError) as err:
                raise ValueError(f"Rekaman rusak pada baris {nomor}: {pathBerkas}") from err
    return daftarFrame


def _tulis(kanvas: Any, teks: str, y: int, skala: float, warna: tuple[int, int, int]) -> None:
    font = cv2.FONT_HERSHEY_SIMPLEX
    (lebar, tinggi), dasar = cv2.getTextSize(teks, font, skala, 1)
    cv2.rectangle(kanvas, (8, y - tinggi - 6), (20 + lebar, y + dasar + 2), (22, 18, 16), -1)
    cv2.putText(kanvas, teks, (14, y), font, skala, warna, 1, cv2.LINE_AA)


def _gambarPanduan(frame: Any, perekam: PerekamSesi, hasilMentah: Any, waktuMs: int, fps: float) -> Any:
    kanvas = cv2.resize(frame, (800, int(800 * frame.shape[0] / frame.shape[1])))
    tinggi, lebar = kanvas.shape[:2]
    for tangan in getattr(hasilMentah, "hand_landmarks", None) or []:
        for titik in tangan:
            cv2.circle(kanvas, (int(titik.x * lebar), int(titik.y * tinggi)), 4, (120, 230, 120), -1)

    terang = (250, 250, 250)
    kuning = (0, 225, 255)
    sesi = perekam.sesiAktif
    if sesi is None:
        _tulis(kanvas, "Semua sesi selesai dan tersimpan", 40, 0.9, terang)
        _tulis(kanvas, "[Q] Tutup   [R] Ulangi sesi terakhir", 80, 0.65, kuning)
        return kanvas

    _tulis(kanvas, f"Sesi {perekam.nomorSesi}/{perekam.jumlahSesi}: {sesi.judul}", 40, 0.9, terang)
    _tulis(kanvas, sesi.petunjuk, 74, 0.65, terang)
    sisaDetik = perekam.sisaFaseMs(waktuMs) / 1000.0
    if perekam.fase == FaseRekam.TUNGGU:
        _tulis(kanvas, "[SPASI] Mulai   [R] Ulangi sesi sebelumnya   [Q] Keluar", 110, 0.65, kuning)
    elif perekam.fase == FaseRekam.HITUNG_MUNDUR:
        _tulis(kanvas, f"Siap-siap... {sisaDetik:.0f}", 125, 1.2, kuning)
    else:
        _tulis(kanvas, f"MEREKAM, sisa {sisaDetik:.0f} detik", 110, 0.75, (80, 80, 255))
        nomor = perekam.nomorAba(waktuMs)
        if nomor > 0:
            _tulis(kanvas, f"Lakukan ke-{nomor} dari {sesi.jumlahAba}", 160, 1.3, kuning)
    _tulis(kanvas, f"{fps:.0f} FPS", tinggi - 16, 0.6, terang)
    return kanvas


def _bacaTombol() -> str | None:
    kode = cv2.waitKey(1) & 0xFF
    if kode == 32:
        return "mulai"
    if kode in (ord("r"), ord("R")):
        return "ulangi"
    if kode in (ord("q"), ord("Q"), 27):
        return "keluar"
    return None


def _jalankanLoopRekam(kamera: Any, pelacak: Any, perekam: PerekamSesi, pathBerkas: Path) -> None:
    nomorTerakhir = 0
    waktuSebelumnya: float | None = None
    fps = 0.0
    cv2.namedWindow(_NAMA_JENDELA, cv2.WINDOW_AUTOSIZE)
    while True:
        frame, nomor = kamera.tungguFrameBaru(nomorTerakhir, 0.015)
        if not kamera.sedangBerjalan:
            raise kamera.errorRuntime or ErrorKamera("Koneksi kamera terputus di tengah sesi")
        if frame is None or nomor == nomorTerakhir:
            cv2.waitKey(1)
            continue
        nomorTerakhir = nomor
        sekarang = time.perf_counter()
        if waktuSebelumnya is not None and sekarang > waktuSebelumnya:
            fps = 0.8 * fps + 0.2 / (sekarang - waktuSebelumnya)
        waktuSebelumnya = sekarang

        waktuMs = time.monotonic_ns() // 1_000_000
        mentah = pelacak.deteksiMentah(frame, waktuMs)
        if mentah is None:
            continue
        hasil, waktuKirim, rasioAspek = mentah
        cv2.imshow(_NAMA_JENDELA, _gambarPanduan(frame, perekam, hasil, waktuKirim, fps))
        aksi = _bacaTombol()
        if aksi == "keluar" or cv2.getWindowProperty(_NAMA_JENDELA, cv2.WND_PROP_VISIBLE) < 1:
            return
        # simpan tiap sesi selesai agar rekaman tidak hilang bila berhenti di tengah
        if perekam.majukan(waktuKirim, aksi, hasil, rasioAspek):
            simpanRekaman(pathBerkas, perekam.semuaFrame())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="air-mouse-rekam",
        description="Rekam koordinat titik tangan (tanpa gambar) untuk mengukur akurasi gestur.",
    )
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    parser.add_argument("--kamera", type=int, default=None, help="Indeks webcam (menimpa konfigurasi)")
    parser.add_argument(
        "--paket",
        choices=tuple(PAKET_SESI),
        default="lengkap",
        help="lengkap: semua gestur. kamera: gestur dengan tangan condong ke kamera. "
        "taskbar: menunjuk ke bawah dan scroll condong",
    )
    parser.add_argument("--keluaran", type=Path, default=None, help="Path berkas JSONL hasil rekaman")
    args = parser.parse_args(argv)
    pathBerkas = args.keluaran or Path("rekaman") / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"

    kamera = None
    pelacak = None
    try:
        config = muatConfig(args.config)
        if args.kamera is not None:
            config = replace(config, indexKamera=args.kamera)
        pelacak = PelacakTangan(
            pastikanModelTersedia(Path(config.pathModel)),
            maksTangan=config.maksTangan,
        )
        kamera = KameraThread(
            indexKamera=config.indexKamera,
            lebar=config.lebarFrame,
            tinggi=config.tinggiFrame,
            targetFps=config.targetFps,
            mirrorHorizontal=config.mirrorHorizontal,
        )
        kamera.mulai()
        _jalankanLoopRekam(kamera, pelacak, PerekamSesi(PAKET_SESI[args.paket]), pathBerkas)
    except (ErrorKamera, RuntimeError, ValueError, OSError) as err:
        print(f"Perekaman gagal: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        pass
    finally:
        if kamera is not None:
            kamera.berhenti()
        if pelacak is not None:
            pelacak.tutup()
        cv2.destroyAllWindows()

    if pathBerkas.is_file():
        print(f"Rekaman tersimpan: {pathBerkas}")
    else:
        print("Belum ada sesi yang selesai, tidak ada rekaman yang disimpan.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
