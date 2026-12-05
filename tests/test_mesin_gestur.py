import ast
from pathlib import Path
import pytest

from air_mouse.config import ConfigAplikasi
from air_mouse.mesin_gestur import (
    DataTangan,
    KlikKanan,
    KlikKiri,
    LepasDrag,
    MesinGestur,
    MulaiDrag,
    PindahKursor,
    ScrollVertikal,
    StatusGestur,
    StatusJari,
)

JARI_TUNJUK = StatusJari(
    telunjukLurus=True,
    tengahLurus=False,
    manisLurus=False,
    kelingkingLurus=False,
)
JARI_SCROLL = StatusJari(
    telunjukLurus=True,
    tengahLurus=True,
    manisLurus=False,
    kelingkingLurus=False,
)
JARI_KEPAL = StatusJari(
    telunjukLurus=False,
    tengahLurus=False,
    manisLurus=False,
    kelingkingLurus=False,
)


def buatDataTangan(
    jarakTelunjuk: float,
    jarakTengah: float,
    statusJari: StatusJari,
    yScroll: float = 0.5,
    skalaTelapak: float = 0.2,
    waktuMs: int = 0,
) -> DataTangan:
    daftarLandmark = [(0.5, 0.5, 0.0)] * 21
    daftarLandmark[0] = (0.5, 0.8, 0.0)
    daftarLandmark[9] = (0.5, 0.8 - skalaTelapak, 0.0)
    daftarLandmark[4] = (0.5, yScroll, 0.0)
    # posisi Y landmark 8 dan 12 disamakan agar rata-rata Y tepat sama dengan yScroll
    daftarLandmark[8] = (0.5 + jarakTelunjuk * skalaTelapak, yScroll, 0.0)
    daftarLandmark[12] = (0.5 - jarakTengah * skalaTelapak, yScroll, 0.0)
    return DataTangan(
        titikLandmark=tuple(daftarLandmark),
        skalaTelapak=skalaTelapak,
        statusJari=statusJari,
        waktuMs=waktuMs,
    )


def test_gerak_kursor_dan_freeze_pre_pinch_lalu_klik_kiri():
    mesin = MesinGestur(ConfigAplikasi())

    hasilGerak = mesin.evaluasi(
        buatDataTangan(0.80, 0.80, JARI_TUNJUK, waktuMs=50),
        (300, 300),
        50,
    )
    assert hasilGerak.status == StatusGestur.GERAK
    assert hasilGerak.daftarPerintah == [PindahKursor(300, 300)]

    hasilSiap = mesin.evaluasi(
        buatDataTangan(0.45, 0.80, JARI_TUNJUK, waktuMs=80),
        (305, 315),
        80,
    )
    assert hasilSiap.status == StatusGestur.SIAP_CUBIT
    assert hasilSiap.daftarPerintah == []

    hasilTahan = mesin.evaluasi(
        buatDataTangan(0.25, 0.80, JARI_TUNJUK, waktuMs=100),
        (312, 325),
        100,
    )
    assert hasilTahan.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilTahan.daftarPerintah == []

    hasilLepas = mesin.evaluasi(
        buatDataTangan(0.45, 0.80, JARI_TUNJUK, waktuMs=200),
        (318, 330),
        200,
    )
    assert hasilLepas.status == StatusGestur.GERAK
    assert hasilLepas.daftarPerintah == [KlikKiri()]


def test_double_click_mengunci_posisi_klik_pertama():
    mesin = MesinGestur(ConfigAplikasi())

    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (400, 400), 80)
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (400, 400), 100)
    hasilKlik1 = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (400, 400), 150)
    assert hasilKlik1.daftarPerintah == [KlikKiri()]

    hasilGeser = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (420, 415), 220)
    assert hasilGeser.status == StatusGestur.GERAK

    hasilCubit2 = mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (420, 415), 260)
    assert hasilCubit2.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilCubit2.daftarPerintah == [PindahKursor(400, 400)]

    hasilKlik2 = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (425, 420), 320)
    assert hasilKlik2.status == StatusGestur.GERAK
    assert hasilKlik2.daftarPerintah == [KlikKiri()]
    assert hasilKlik2.labelHud == "DBL-CLICK"

    hasilBadgeAktif = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (430, 420), 500)
    assert hasilBadgeAktif.status == StatusGestur.GERAK
    assert hasilBadgeAktif.labelHud == "DBL-CLICK"

    hasilBadgeHabis = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (430, 420), 900)
    assert hasilBadgeHabis.status == StatusGestur.GERAK
    assert hasilBadgeHabis.labelHud != "DBL-CLICK"

    # jika geser > 45 px, tidak boleh snap ke titik klik pertama
    mesinJauh = MesinGestur(ConfigAplikasi())
    mesinJauh.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (400, 400), 80)
    mesinJauh.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (400, 400), 100)
    mesinJauh.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (400, 400), 150)
    mesinJauh.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (500, 400), 220)
    hasilCubitJauh = mesinJauh.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (500, 400), 260)
    assert PindahKursor(400, 400) not in hasilCubitJauh.daftarPerintah
    hasilLepasJauh = mesinJauh.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (500, 400), 320)
    assert hasilLepasJauh.daftarPerintah == [KlikKiri()]
    assert hasilLepasJauh.labelHud != "DBL-CLICK"

    # jalur lewat SIAP_CUBIT mengunci anchor sekali di pre-cubit dan tidak duplikat saat masuk cubit
    mesinPre = MesinGestur(ConfigAplikasi())
    mesinPre.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (400, 400), 80)
    mesinPre.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (400, 400), 100)
    mesinPre.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (400, 400), 150)
    mesinPre.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (420, 415), 220)
    hasilSiapSnap = mesinPre.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (420, 415), 240)
    assert hasilSiapSnap.status == StatusGestur.SIAP_CUBIT
    assert hasilSiapSnap.daftarPerintah == [PindahKursor(400, 400)]
    hasilCubitSetelahSiap = mesinPre.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (420, 415), 260)
    assert hasilCubitSetelahSiap.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilCubitSetelahSiap.daftarPerintah == []
    hasilKlikPre = mesinPre.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (420, 415), 320)
    assert hasilKlikPre.daftarPerintah == [KlikKiri()]
    assert hasilKlikPre.labelHud == "DBL-CLICK"


def test_drag_dan_drop_kebal_kepal_pause_serta_safety_release():
    mesin = MesinGestur(ConfigAplikasi())

    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (200, 200), 50)
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (200, 200), 100)
    hasilMulaiDrag = mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (205, 205), 340)
    assert hasilMulaiDrag.status == StatusGestur.DRAG
    assert hasilMulaiDrag.daftarPerintah == [MulaiDrag()]

    hasilGeserDrag = mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (350, 260), 400)
    assert hasilGeserDrag.status == StatusGestur.DRAG
    assert hasilGeserDrag.daftarPerintah == [PindahKursor(350, 260)]

    # kepal lama saat DRAG tidak boleh memicu PAUSE
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_KEPAL), (360, 260), 450)
    hasilKepalSaatDrag = mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_KEPAL), (380, 270), 1300)
    assert hasilKepalSaatDrag.status == StatusGestur.DRAG
    assert hasilKepalSaatDrag.daftarPerintah == [PindahKursor(380, 270)]

    hasilDrop = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (380, 270), 1350)
    assert hasilDrop.status == StatusGestur.GERAK
    assert hasilDrop.daftarPerintah == [LepasDrag()]

    # safety release ketika tangan hilang tiba-tiba saat DRAG
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (400, 300), 1400)
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (400, 300), 1650)
    hasilHilang = mesin.evaluasi(None, None, 1700)
    assert hasilHilang.status == StatusGestur.TIDAK_ADA_TANGAN
    assert hasilHilang.daftarPerintah == [LepasDrag()]


def test_klik_kanan_sekali_per_cubitan_dengan_histeresis():
    mesin = MesinGestur(ConfigAplikasi())

    hasilKlikKanan = mesin.evaluasi(buatDataTangan(0.80, 0.28, JARI_TUNJUK), (500, 500), 100)
    assert hasilKlikKanan.status == StatusGestur.CUBIT_KANAN
    assert hasilKlikKanan.daftarPerintah == [KlikKanan()]

    hasilHisteresis = mesin.evaluasi(buatDataTangan(0.80, 0.38, JARI_TUNJUK), (500, 500), 140)
    assert hasilHisteresis.status == StatusGestur.CUBIT_KANAN
    assert hasilHisteresis.daftarPerintah == []

    hasilTahan = mesin.evaluasi(buatDataTangan(0.80, 0.28, JARI_TUNJUK), (500, 500), 180)
    assert hasilTahan.status == StatusGestur.CUBIT_KANAN
    assert hasilTahan.daftarPerintah == []

    hasilLepas = mesin.evaluasi(buatDataTangan(0.80, 0.42, JARI_TUNJUK), (500, 500), 220)
    assert hasilLepas.status == StatusGestur.GERAK
    assert hasilLepas.daftarPerintah == []


def test_scroll_prioritas_di_atas_pre_pinch_dan_akumulatif():
    mesin = MesinGestur(ConfigAplikasi())

    # jarakTelunjuk=0.45 harus masuk SCROLL (bukan SIAP_CUBIT) saat postur 2 jari lurus
    hasilMasuk = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_SCROLL, yScroll=0.500), (600, 400), 100)
    assert hasilMasuk.status == StatusGestur.SCROLL
    assert hasilMasuk.daftarPerintah == []

    hasil1 = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_SCROLL, yScroll=0.495), (600, 400), 133)
    assert hasil1.status == StatusGestur.SCROLL
    assert hasil1.daftarPerintah == []

    hasil2 = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_SCROLL, yScroll=0.490), (600, 400), 166)
    assert hasil2.status == StatusGestur.SCROLL
    assert hasil2.daftarPerintah == []

    hasil3 = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_SCROLL, yScroll=0.485), (600, 400), 200)
    assert hasil3.status == StatusGestur.SCROLL
    assert len(hasil3.daftarPerintah) == 1
    assert isinstance(hasil3.daftarPerintah[0], ScrollVertikal)
    assert hasil3.daftarPerintah[0].deltaTick > 0

    # keluar dari SCROLL harus mereset anchorScrollY agar masuk ulang tidak melonjak
    hasilKeluar = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK, yScroll=0.485), (600, 400), 240)
    assert hasilKeluar.status == StatusGestur.GERAK

    hasilMasukUlang = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.700), (600, 400), 280)
    assert hasilMasukUlang.status == StatusGestur.SCROLL
    assert hasilMasukUlang.daftarPerintah == []

    # keluar dari SCROLL lewat cubit, pause, dan tangan hilang juga wajib mereset anchorScrollY
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_SCROLL, yScroll=0.700), (600, 400), 310)
    mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK, yScroll=0.700), (600, 400), 350)
    hasilSetelahCubit = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.300), (600, 400), 390)
    assert hasilSetelahCubit.status == StatusGestur.SCROLL
    assert hasilSetelahCubit.daftarPerintah == []

    mesin.togglePauseManual(420)
    mesin.togglePauseManual(450)
    hasilSetelahPause = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.800), (600, 400), 480)
    assert hasilSetelahPause.status == StatusGestur.SCROLL
    assert hasilSetelahPause.daftarPerintah == []

    mesin.evaluasi(None, None, 510)
    hasilSetelahHilang = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.200), (600, 400), 550)
    assert hasilSetelahHilang.status == StatusGestur.SCROLL
    assert hasilSetelahHilang.daftarPerintah == []

    # cek invertScroll=True membalik arah tick
    mesinInvert = MesinGestur(ConfigAplikasi(invertScroll=True))
    mesinInvert.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.500), (600, 400), 100)
    hasilInvert = mesinInvert.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.480), (600, 400), 140)
    assert len(hasilInvert.daftarPerintah) == 1
    assert isinstance(hasilInvert.daftarPerintah[0], ScrollVertikal)
    assert hasilInvert.daftarPerintah[0].deltaTick < 0


def test_kepal_pause_resume_dan_toggle_manual_lepas_drag():
    mesin = MesinGestur(ConfigAplikasi())

    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (300, 300), 0)
    hasilBelum = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (300, 300), 700)
    assert hasilBelum.status != StatusGestur.PAUSE

    hasilPause = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (300, 300), 750)
    assert hasilPause.status == StatusGestur.PAUSE
    assert hasilPause.daftarPerintah == []

    # saat PAUSE gerakan kursor, cubit, dan kepal sebelum cooldown berakhir diabaikan
    hasilAbaikan = mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (700, 700), 900)
    assert hasilAbaikan.status == StatusGestur.PAUSE
    assert hasilAbaikan.daftarPerintah == []

    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (700, 700), 950)
    hasilDalamCooldown = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (700, 700), 1700)
    assert hasilDalamCooldown.status == StatusGestur.PAUSE

    # setelah cooldown 1000 ms selesai (t >= 1750), kepal 750 ms mengaktifkan kembali
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (700, 700), 1800)
    hasilResume = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (700, 700), 2550)
    assert hasilResume.status == StatusGestur.GERAK
    assert hasilResume.daftarPerintah == []

    # togglePauseManual saat DRAG harus mengembalikan LepasDrag dan masuk PAUSE
    mesinDrag = MesinGestur(ConfigAplikasi())
    mesinDrag.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (100, 100), 100)
    hasilMulai = mesinDrag.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (100, 100), 340)
    assert hasilMulai.status == StatusGestur.DRAG

    perintahPause = mesinDrag.togglePauseManual(400)
    assert perintahPause == [LepasDrag()]
    hasilSetelahPause = mesinDrag.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (200, 200), 450)
    assert hasilSetelahPause.status == StatusGestur.PAUSE
    assert hasilSetelahPause.daftarPerintah == []

    perintahResume = mesinDrag.togglePauseManual(500)
    assert perintahResume == []
    hasilAktifLagi = mesinDrag.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (200, 200), 550)
    assert hasilAktifLagi.status == StatusGestur.GERAK
    assert hasilAktifLagi.daftarPerintah == [PindahKursor(200, 200)]


def test_skala_telapak_nol_tidak_crash():
    mesin = MesinGestur(ConfigAplikasi())

    hasilNol = mesin.evaluasi(
        buatDataTangan(0.80, 0.80, JARI_TUNJUK, skalaTelapak=0.0),
        (100, 100),
        50,
    )
    assert hasilNol.status == StatusGestur.TIDAK_ADA_TANGAN
    assert hasilNol.daftarPerintah == []
    assert hasilNol.rasioCubitKiri is None
    assert hasilNol.rasioCubitKanan is None

    # saat DRAG lalu skalaTelapak <= 1e-4, wajib lepas drag tanpa ZeroDivisionError
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (200, 200), 100)
    hasilDrag = mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (200, 200), 340)
    assert hasilDrag.status == StatusGestur.DRAG

    hasilKecil = mesin.evaluasi(
        buatDataTangan(0.25, 0.80, JARI_TUNJUK, skalaTelapak=1e-4),
        (200, 200),
        380,
    )
    assert hasilKecil.status == StatusGestur.TIDAK_ADA_TANGAN
    assert hasilKecil.daftarPerintah == [LepasDrag()]
    assert hasilKecil.rasioCubitKiri is None

    # saat CUBIT_KIRI_TAHAN lalu skalaTelapak nol, kembali ke TIDAK_ADA_TANGAN tanpa LepasDrag
    mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (200, 200), 420)
    hasilTahanKecil = mesin.evaluasi(
        buatDataTangan(0.25, 0.80, JARI_TUNJUK, skalaTelapak=0.0),
        (200, 200),
        460,
    )
    assert hasilTahanKecil.status == StatusGestur.TIDAK_ADA_TANGAN
    assert hasilTahanKecil.daftarPerintah == []

    # pastikan mesin_gestur.py tidak mengimpor modul OpenCV, MediaPipe, atau Win32
    sumberModul = Path(__file__).resolve().parents[1] / "src" / "air_mouse" / "mesin_gestur.py"
    pohonAst = ast.parse(sumberModul.read_text(encoding="utf-8"))
    daftarImpor: set[str] = set()
    for node in ast.walk(pohonAst):
        if isinstance(node, ast.Import):
            daftarImpor.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            daftarImpor.add(node.module.split(".")[0])
    assert {"cv2", "mediapipe", "ctypes"}.isdisjoint(daftarImpor)
