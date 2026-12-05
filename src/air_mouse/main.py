import argparse
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
import sys
import time
from typing import Any, Callable

from air_mouse.config import ConfigAplikasi, muatConfig
from air_mouse.filter_halus import FilterSatuEuro2D, petakanKeLayarHalus
from air_mouse.hotkey_global import AksiHotkey, ListenerHotkeyGlobal
from air_mouse.kamera import ErrorKamera, KameraThread
from air_mouse.kinerja_win32 import PengaturKinerjaWin32
from air_mouse.kontrol_mouse import KontrolMouseWin32
from air_mouse.mesin_gestur import HasilEvaluasi, MesinGestur, StatusGestur
from air_mouse.pelacak_tangan import PelacakTangan, pastikanModelTersedia
from air_mouse.pengendali_instance import PengendaliInstance
from air_mouse.tampilan_hud import TampilanHud


def parseArgumenCli(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="air-mouse",
        description="Kontrol kursor Windows dengan gerakan tangan berbasis webcam.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.json"),
        help="Path file konfigurasi JSON (default: config.json)",
    )
    parser.add_argument(
        "--kamera",
        type=int,
        default=None,
        help="Indeks webcam yang digunakan (menimpa konfigurasi)",
    )
    parser.add_argument(
        "--tanpa-hud",
        action="store_true",
        help="Jalankan tanpa membuka jendela preview HUD di awal",
    )
    return parser.parse_args(argv)


def _ambilKomponen(sumber: Any, nama: str) -> Any:
    if isinstance(sumber, Mapping):
        return sumber[nama]
    return getattr(sumber, nama)


def _buatKomponenBawaan(config: ConfigAplikasi) -> dict[str, Any]:
    mouse = KontrolMouseWin32(pakaiSemuaMonitor=config.pakaiSemuaMonitor)
    pathModel = pastikanModelTersedia(Path(config.pathModel))
    pelacak = PelacakTangan(
        pathModel,
        batasFrameLepasKunci=config.batasFrameLepasKunciTangan,
        maksTangan=config.maksTangan,
    )
    kamera = KameraThread(
        indexKamera=config.indexKamera,
        lebar=config.lebarFrame,
        tinggi=config.tinggiFrame,
        targetFps=config.targetFps,
        mirrorHorizontal=config.mirrorHorizontal,
    )
    filterHalus = FilterSatuEuro2D(
        minCutoff=config.minCutoff,
        beta=config.beta,
        dCutoff=config.dCutoff,
        deadzonePx=config.deadzoneKursorPx,
    )
    mesin = MesinGestur(config)
    hotkey = ListenerHotkeyGlobal()
    hud = TampilanHud(config, mouse.lebarLayar, mouse.tinggiLayar)
    return {
        "mouse": mouse,
        "kamera": kamera,
        "pelacak": pelacak,
        "filterHalus": filterHalus,
        "mesin": mesin,
        "hotkey": hotkey,
        "hud": hud,
    }


def _jalankanAksiAman(aksiFn: Callable[[], Any]) -> None:
    try:
        aksiFn()
    except Exception:
        pass


def _tutupSemuaKomponen(
    mouse: Any,
    kamera: Any,
    hotkey: Any,
    pelacak: Any,
    hud: Any,
) -> None:
    # pastikan semua tombol mouse dilepas terlebih dahulu agar tidak nyangkut
    if mouse is not None:
        _jalankanAksiAman(mouse.lepasSemuaTombol)
    if kamera is not None:
        _jalankanAksiAman(kamera.berhenti)
    if hotkey is not None:
        _jalankanAksiAman(hotkey.berhenti)
    if pelacak is not None:
        _jalankanAksiAman(pelacak.tutup)
    if hud is not None:
        _jalankanAksiAman(hud.tutup)


def _jalankanLoopUtama(
    config: ConfigAplikasi,
    mouse: Any,
    kamera: Any,
    pelacak: Any,
    filterHalus: Any,
    mesin: Any,
    hotkey: Any,
    hud: Any,
    pengendaliInstance: Any | None = None,
) -> None:
    nomorFrameTerakhir = 0
    statusSebelumnya = StatusGestur.TIDAK_ADA_TANGAN
    hasilTerakhir: HasilEvaluasi | None = None
    waktuMulaiTanpaTanganMs: int | None = None
    waktuInferensiTerakhirMs: int | None = None
    fpsHalus = 0.0
    waktuFrameSebelumnya: float | None = None

    while True:
        if pengendaliInstance is not None and pengendaliInstance.dimintaBerhenti():
            break
        waktuMs = time.monotonic_ns() // 1_000_000
        keluarDiminta = False
        for aksi in hotkey.ambilSemuaEvent():
            if aksi == AksiHotkey.TOGGLE_PAUSE:
                perintahPause = mesin.togglePauseManual(waktuMs)
                mouse.eksekusiPerintah(perintahPause)
                filterHalus.reset()
                waktuInferensiTerakhirMs = None
                waktuMulaiTanpaTanganMs = None
            elif aksi == AksiHotkey.TOGGLE_HUD:
                hud.toggleTampil()
            elif aksi == AksiHotkey.KELUAR:
                keluarDiminta = True
                break
        if keluarDiminta:
            break

        if hasattr(kamera, "tungguFrameBaru"):
            frame, nomorFrame = kamera.tungguFrameBaru(nomorFrameTerakhir, 0.015)
        else:
            frame, nomorFrame = kamera.ambilFrameTerbaru()
        # lepas tombol mouse seketika bila thread kamera berhenti mendadak di tengah sesi
        if not getattr(kamera, "sedangBerjalan", True):
            mouse.lepasSemuaTombol()
            errorKamera = getattr(kamera, "errorRuntime", None)
            if errorKamera is None:
                errorKamera = ErrorKamera("Koneksi kamera terputus di tengah sesi")
            raise errorKamera
        if frame is None or nomorFrame == nomorFrameTerakhir:
            if not hasattr(kamera, "tungguFrameBaru"):
                time.sleep(0.002)
            continue
        nomorFrameTerakhir = nomorFrame

        waktuSekarang = time.perf_counter()
        if waktuFrameSebelumnya is not None:
            selisihDetik = waktuSekarang - waktuFrameSebelumnya
            if selisihDetik > 0.0:
                fpsSesaat = 1.0 / selisihDetik
                fpsHalus = (
                    fpsSesaat
                    if fpsHalus <= 0.0
                    else (0.2 * fpsSesaat + 0.8 * fpsHalus)
                )
        waktuFrameSebelumnya = waktuSekarang

        waktuMs = time.monotonic_ns() // 1_000_000
        dalamIdleTanpaTangan = (
            statusSebelumnya == StatusGestur.TIDAK_ADA_TANGAN
            and waktuMulaiTanpaTanganMs is not None
            and (waktuMs - waktuMulaiTanpaTanganMs) >= config.jedaMasukIdleMs
        )
        dalamIdlePause = (
            statusSebelumnya == StatusGestur.PAUSE
            and hasilTerakhir is not None
            and hasilTerakhir.progresPause <= 0.0
        )
        bolehLewatiInferensi = (
            config.intervalInferensiIdleMs > 0
            and hasilTerakhir is not None
            and waktuInferensiTerakhirMs is not None
            and (dalamIdleTanpaTangan or dalamIdlePause)
            and (waktuMs - waktuInferensiTerakhirMs) < config.intervalInferensiIdleMs
        )

        if bolehLewatiInferensi:
            assert hasilTerakhir is not None
            dataTangan = None
            hasil = hasilTerakhir
        else:
            dataTangan = pelacak.prosesFrame(frame, waktuMs)

            posisiLayar: tuple[int, int] | None = None
            if dataTangan is not None and len(dataTangan.titikLandmark) >= 21:
                ujungTelunjuk = dataTangan.titikLandmark[8]
                xMentah, yMentah = petakanKeLayarHalus(
                    ujungTelunjuk[0],
                    ujungTelunjuk[1],
                    config.areaAktif,
                    mouse.lebarLayar,
                    mouse.tinggiLayar,
                )
                # reset filter saat tangan masuk atau keluar dari gestur non-kursor agar tidak melompat
                if statusSebelumnya in (
                    StatusGestur.TIDAK_ADA_TANGAN,
                    StatusGestur.PAUSE,
                    StatusGestur.DIAM,
                    StatusGestur.SCROLL,
                    StatusGestur.SIAP_CUBIT,
                    StatusGestur.CUBIT_KIRI_TAHAN,
                    StatusGestur.CUBIT_KANAN,
                ):
                    filterHalus.reset()
                xHalus, yHalus = filterHalus.saring(xMentah, yMentah, waktuMs / 1000.0)
                posisiLayar = (int(round(xHalus)), int(round(yHalus)))

            hasil = mesin.evaluasi(dataTangan, posisiLayar, waktuMs)
            statusSebelumnya = hasil.status
            hasilTerakhir = hasil
            waktuInferensiTerakhirMs = waktuMs
            if hasil.status == StatusGestur.TIDAK_ADA_TANGAN:
                if waktuMulaiTanpaTanganMs is None:
                    waktuMulaiTanpaTanganMs = waktuMs
            else:
                waktuMulaiTanpaTanganMs = None
            mouse.eksekusiPerintah(hasil.daftarPerintah)

        if hasattr(hud, "aturInputTerblokir"):
            hud.aturInputTerblokir(getattr(mouse, "inputTerblokir", False))

        aksiHud = hud.tampilkan(frame, dataTangan, hasil, fpsHalus)
        if aksiHud == "hide":
            hud.toggleTampil()
        elif aksiHud == "quit":
            break


def jalankanAplikasi(
    argv: list[str] | None = None,
    *,
    pabrikKomponen: Callable[[ConfigAplikasi], Any] | None = None,
    pengendaliInstance: Any | None = None,
) -> int:
    args = parseArgumenCli(argv)

    mouse = None
    kamera = None
    pelacak = None
    filterHalus = None
    mesin = None
    hotkey = None
    hud = None
    pengaturKinerja: PengaturKinerjaWin32 | None = None
    pengendaliAktif: Any | None = pengendaliInstance
    milikSendiri = False

    try:
        if pengendaliAktif is None and pabrikKomponen is None:
            pengendaliInternal = PengendaliInstance()
            if not pengendaliInternal.cobaKunci():
                print(
                    "Air Mouse sudah berjalan. Gunakan shortcut (Ctrl+Alt+M) atau F10 untuk mematikannya.",
                    file=sys.stderr,
                )
                return 1
            pengendaliAktif = pengendaliInternal
            milikSendiri = True

        try:
            pathConfig = args.config if args.config is not None else Path("config.json")
            config = muatConfig(pathConfig)
            perubahanConfig: dict[str, Any] = {}
            if args.kamera is not None:
                perubahanConfig["indexKamera"] = args.kamera
            if args.tanpa_hud:
                perubahanConfig["tampilHudAwal"] = False
            if perubahanConfig:
                config = replace(config, **perubahanConfig)

            pembuat = pabrikKomponen if pabrikKomponen is not None else _buatKomponenBawaan
            komponen = pembuat(config)
            mouse = _ambilKomponen(komponen, "mouse")
            kamera = _ambilKomponen(komponen, "kamera")
            pelacak = _ambilKomponen(komponen, "pelacak")
            filterHalus = _ambilKomponen(komponen, "filterHalus")
            mesin = _ambilKomponen(komponen, "mesin")
            hotkey = _ambilKomponen(komponen, "hotkey")
            hud = _ambilKomponen(komponen, "hud")

            kamera.mulai()
            hotkey.mulai()
            if pabrikKomponen is None:
                pengaturKinerja = PengaturKinerjaWin32()
                pengaturKinerja.aktifkan()
        except (ErrorKamera, RuntimeError, ValueError, FileNotFoundError, OSError) as err:
            print(f"Gagal memulai Air Mouse: {err}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            return 0

        if pengendaliAktif is not None and pengendaliAktif.dimintaBerhenti():
            return 0

        try:
            _jalankanLoopUtama(
                config=config,
                mouse=mouse,
                kamera=kamera,
                pelacak=pelacak,
                filterHalus=filterHalus,
                mesin=mesin,
                hotkey=hotkey,
                hud=hud,
                pengendaliInstance=pengendaliAktif,
            )
        except ErrorKamera as err:
            print(f"Air Mouse terhenti: {err}", file=sys.stderr)
            return 1
        except KeyboardInterrupt:
            return 0
    finally:
        if pengaturKinerja is not None:
            _jalankanAksiAman(pengaturKinerja.pulihkan)
        _tutupSemuaKomponen(mouse, kamera, hotkey, pelacak, hud)
        if milikSendiri and pengendaliAktif is not None:
            _jalankanAksiAman(pengendaliAktif.lepaskan)

    return 0


if __name__ == "__main__":
    raise SystemExit(jalankanAplikasi())
