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
from air_mouse.pelacak_tangan import ekstrakDataTangan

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
    jempolLurus=False,
)
JARI_TELAPAK_TERBUKA = StatusJari(
    telunjukLurus=True,
    tengahLurus=True,
    manisLurus=True,
    kelingkingLurus=True,
    jempolLurus=True,
    telapakTerangkat=True,
)
JARI_TELAPAK_LEMES_KEBAWAH = StatusJari(
    telunjukLurus=True,
    tengahLurus=True,
    manisLurus=True,
    kelingkingLurus=True,
    jempolLurus=True,
    telapakTerangkat=False,
)
JARI_EMPAT_TANPA_JEMPOL = StatusJari(
    telunjukLurus=True,
    tengahLurus=True,
    manisLurus=True,
    kelingkingLurus=True,
    jempolLurus=False,
)
JARI_MENGGENGGAM = StatusJari(
    telunjukLurus=False,
    tengahLurus=False,
    manisLurus=False,
    kelingkingLurus=False,
    jempolLurus=False,
    menggenggam=True,
)


def buatDataTangan(
    jarakTelunjuk: float,
    jarakTengah: float,
    statusJari: StatusJari,
    yScroll: float = 0.5,
    skalaTelapak: float = 0.2,
    waktuMs: int = 0,
    *,
    jarakPipTelunjuk: float = 0.50,
    tengahTerbukaUntukCubit: bool = False,
    telunjukTerlipatDalamTelapak: bool = False,
    rasioAspek: float = 1.0,
    geserX: float = 0.0,
) -> DataTangan:
    daftarLandmark = [(0.5, 0.5, 0.0)] * 21
    daftarLandmark[0] = (0.5, 0.8, 0.0)
    daftarLandmark[5] = (0.5, 0.8 - skalaTelapak, 0.0)
    daftarLandmark[9] = (0.5, 0.8 - skalaTelapak, 0.0)
    if telunjukTerlipatDalamTelapak:
        daftarLandmark[4] = (0.5, 0.66, 0.0)
        daftarLandmark[6] = (0.5, 0.52, 0.0)
        daftarLandmark[8] = (0.5 + (jarakTelunjuk * skalaTelapak) / rasioAspek, 0.66, 0.0)
    else:
        daftarLandmark[4] = (0.5, yScroll, 0.0)
        daftarLandmark[6] = (0.5 + (jarakPipTelunjuk * skalaTelapak) / rasioAspek, yScroll, 0.0)
        # posisi Y landmark 8 dan 12 disamakan agar rata-rata Y tepat sama dengan yScroll
        daftarLandmark[8] = (0.5 + (jarakTelunjuk * skalaTelapak) / rasioAspek, yScroll, 0.0)
    daftarLandmark[12] = (0.5 - (jarakTengah * skalaTelapak) / rasioAspek, yScroll, 0.0)
    daftarLandmark[10] = (0.5, 0.65 if tengahTerbukaUntukCubit else 0.40, 0.0)
    if geserX != 0.0:
        daftarLandmark = [(x + geserX, y, z) for x, y, z in daftarLandmark]
    return DataTangan(
        titikLandmark=tuple(daftarLandmark),
        skalaTelapak=skalaTelapak,
        statusJari=statusJari,
        waktuMs=waktuMs,
        rasioAspek=rasioAspek,
    )


def siapkanTunjuk(mesin: MesinGestur, waktuMs: int) -> None:
    # penuhi syarat menunjuk sebelum cubit tanpa menggeser kursor
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), None, waktuMs - 60)
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), None, waktuMs)


def siapkanDuaJari(mesin: MesinGestur, waktuMs: int) -> None:
    # penuhi syarat dua jari sebelum klik kanan
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL), None, waktuMs - 60)
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL), None, waktuMs)


# test lama menguji urutan waktu drag 360 ms, jadi durasinya ditulis tegas
KONFIG_DRAG_360 = ConfigAplikasi(durasiDragMs=360)


def buatMesinSudahMenunjuk(config: ConfigAplikasi | None = None) -> MesinGestur:
    mesin = MesinGestur(config if config is not None else ConfigAplikasi())
    siapkanTunjuk(mesin, 0)
    return mesin


def test_gerak_kursor_dan_freeze_pre_pinch_lalu_klik_kiri():
    mesin = buatMesinSudahMenunjuk()

    hasilGerak = mesin.evaluasi(
        buatDataTangan(0.32, 0.80, JARI_TUNJUK, waktuMs=50),
        (300, 300),
        50,
    )
    assert hasilGerak.status == StatusGestur.GERAK
    assert hasilGerak.daftarPerintah == [PindahKursor(300, 300)]

    # jarak stabil 0.30 masih di luar pre-cubit sehingga tetap GERAK dan memindahkan kursor
    hasilJarakSedang = mesin.evaluasi(
        buatDataTangan(0.30, 0.80, JARI_TUNJUK, waktuMs=70),
        (303, 308),
        70,
    )
    assert hasilJarakSedang.status == StatusGestur.GERAK
    assert hasilJarakSedang.daftarPerintah == [PindahKursor(303, 308)]

    hasilSiap = mesin.evaluasi(
        buatDataTangan(0.24, 0.80, JARI_TUNJUK, waktuMs=80),
        (305, 315),
        80,
    )
    assert hasilSiap.status == StatusGestur.SIAP_CUBIT
    assert hasilSiap.daftarPerintah == []

    # masuk dari SIAP_CUBIT langsung dikonfirmasi ke CUBIT_KIRI_TAHAN tanpa menunggu jeda kedua
    hasilKonfirmasi = mesin.evaluasi(
        buatDataTangan(0.15, 0.80, JARI_TUNJUK, waktuMs=100),
        (310, 320),
        100,
    )
    assert hasilKonfirmasi.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilKonfirmasi.daftarPerintah == []

    hasilTahan = mesin.evaluasi(
        buatDataTangan(0.15, 0.80, JARI_TUNJUK, waktuMs=150),
        (312, 325),
        150,
    )
    assert hasilTahan.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilTahan.daftarPerintah == []

    hasilLepas = mesin.evaluasi(
        buatDataTangan(0.35, 0.80, JARI_TUNJUK, waktuMs=220),
        (318, 330),
        220,
    )
    assert hasilLepas.status == StatusGestur.GERAK
    assert hasilLepas.daftarPerintah == [KlikKiri()]


def test_double_click_mengunci_posisi_klik_pertama():
    mesin = buatMesinSudahMenunjuk()

    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (400, 400), 80)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 100)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 150)
    hasilKlik1 = mesin.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (400, 400), 200)
    assert hasilKlik1.daftarPerintah == [KlikKiri()]

    hasilGeser = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (420, 415), 240)
    assert hasilGeser.status == StatusGestur.GERAK

    hasilSiap2 = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (420, 415), 280)
    assert hasilSiap2.status == StatusGestur.SIAP_CUBIT
    assert hasilSiap2.daftarPerintah == [PindahKursor(400, 400)]

    hasilCubit2 = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (420, 415), 330)
    assert hasilCubit2.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilCubit2.daftarPerintah == []

    hasilKlik2 = mesin.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (425, 420), 380)
    assert hasilKlik2.status == StatusGestur.GERAK
    assert hasilKlik2.daftarPerintah == [KlikKiri()]
    assert hasilKlik2.labelHud == "DBL-CLICK"

    hasilBadgeAktif = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (430, 420), 550)
    assert hasilBadgeAktif.status == StatusGestur.GERAK
    assert hasilBadgeAktif.labelHud == "DBL-CLICK"

    hasilBadgeHabis = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (430, 420), 900)
    assert hasilBadgeHabis.status == StatusGestur.GERAK
    assert hasilBadgeHabis.labelHud != "DBL-CLICK"

    # jika geser > 45 px, tidak boleh snap ke titik klik pertama
    mesinJauh = buatMesinSudahMenunjuk()
    mesinJauh.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (400, 400), 80)
    mesinJauh.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 100)
    mesinJauh.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 150)
    mesinJauh.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (400, 400), 200)
    mesinJauh.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (500, 400), 240)
    hasilSiapJauh = mesinJauh.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (500, 400), 280)
    assert PindahKursor(400, 400) not in hasilSiapJauh.daftarPerintah
    hasilCubitJauh = mesinJauh.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (500, 400), 330)
    assert PindahKursor(400, 400) not in hasilCubitJauh.daftarPerintah
    hasilLepasJauh = mesinJauh.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (500, 400), 380)
    assert hasilLepasJauh.daftarPerintah == [KlikKiri()]
    assert hasilLepasJauh.labelHud != "DBL-CLICK"


def test_drag_dan_drop_kebal_telapak_pause_serta_safety_release():
    mesin = buatMesinSudahMenunjuk(KONFIG_DRAG_360)

    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (200, 200), 50)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (200, 200), 100)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (200, 200), 150)
    hasilMulaiDrag = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (205, 205), 510)
    assert hasilMulaiDrag.status == StatusGestur.DRAG
    assert hasilMulaiDrag.daftarPerintah == [MulaiDrag()]

    hasilGeserDrag = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (350, 260), 560)
    assert hasilGeserDrag.status == StatusGestur.DRAG
    assert hasilGeserDrag.daftarPerintah == [PindahKursor(345, 255)]

    # telapak terbuka lama saat DRAG tidak boleh memicu PAUSE
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TELAPAK_TERBUKA), (360, 260), 600)
    hasilTelapakSaatDrag = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TELAPAK_TERBUKA), (380, 270), 2300)
    assert hasilTelapakSaatDrag.status == StatusGestur.DRAG
    assert hasilTelapakSaatDrag.daftarPerintah == [PindahKursor(375, 265)]

    # masih menyubit dengan sedikit kelonggaran (< 0.29) tetap DRAG dan memindahkan kursor
    hasilLonggar = mesin.evaluasi(buatDataTangan(0.27, 0.80, JARI_TUNJUK), (390, 275), 2350)
    assert hasilLonggar.status == StatusGestur.DRAG
    assert hasilLonggar.daftarPerintah == [PindahKursor(385, 270)]

    # jitter tipis 1 frame (0.32 selama 30 ms < 40 ms) lalu kembali menyubit tetap DRAG
    hasilJitter = mesin.evaluasi(buatDataTangan(0.32, 0.80, JARI_TUNJUK), (420, 290), 2400)
    assert hasilJitter.status == StatusGestur.DRAG
    assert hasilJitter.daftarPerintah == []

    hasilJitterMasihTahan = mesin.evaluasi(buatDataTangan(0.32, 0.80, JARI_TUNJUK), (425, 295), 2430)
    assert hasilJitterMasihTahan.status == StatusGestur.DRAG
    assert hasilJitterMasihTahan.daftarPerintah == []

    hasilLanjutDrag = mesin.evaluasi(buatDataTangan(0.22, 0.80, JARI_TUNJUK), (430, 300), 2460)
    assert hasilLanjutDrag.status == StatusGestur.DRAG
    assert hasilLanjutDrag.daftarPerintah == [PindahKursor(425, 295)]

    # buka cubitan sedang (0.32) dan bertahan >= 40 ms -> drop (LepasDrag)
    hasilTungguDrop = mesin.evaluasi(buatDataTangan(0.32, 0.80, JARI_TUNJUK), (440, 310), 2500)
    assert hasilTungguDrop.status == StatusGestur.DRAG
    assert hasilTungguDrop.daftarPerintah == []

    hasilDropSedang = mesin.evaluasi(buatDataTangan(0.32, 0.80, JARI_TUNJUK), (450, 320), 2540)
    assert hasilDropSedang.status == StatusGestur.GERAK
    assert hasilDropSedang.daftarPerintah == [LepasDrag()]

    # buka cubitan jelas (0.42 >= 0.35) -> langsung drop pada frame pertama
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (455, 325), 2600)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (455, 325), 2650)
    assert mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (455, 325), 3010).status == StatusGestur.DRAG

    hasilDropInstan = mesin.evaluasi(buatDataTangan(0.42, 0.80, JARI_TUNJUK), (460, 330), 3050)
    assert hasilDropInstan.status == StatusGestur.GERAK
    assert hasilDropInstan.daftarPerintah == [LepasDrag()]

    # ganti postur bukan cubit lagi (telunjuk terlipat di dalam telapak) -> langsung drop
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (465, 335), 3100)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (465, 335), 3150)
    assert mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (465, 335), 3510).status == StatusGestur.DRAG

    # postur salah baca singkat ditoleransi, baru drop setelah bertahan >= 100 ms
    assert (
        mesin.evaluasi(
            buatDataTangan(0.15, 0.80, JARI_KEPAL, telunjukTerlipatDalamTelapak=True),
            (470, 340),
            3550,
        ).daftarPerintah
        == []
    )
    hasilGantiPostur = mesin.evaluasi(
        buatDataTangan(0.15, 0.80, JARI_KEPAL, telunjukTerlipatDalamTelapak=True),
        (470, 340),
        3650,
    )
    assert hasilGantiPostur.status == StatusGestur.DIAM
    assert hasilGantiPostur.daftarPerintah == [LepasDrag()]

    # tangan keluar dari frame saat DRAG -> drop setelah hilang >= 100 ms
    siapkanTunjuk(mesin, 3720)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 300), 3750)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 300), 3800)
    assert mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 300), 4160).status == StatusGestur.DRAG

    assert mesin.evaluasi(None, None, 4200).daftarPerintah == []
    hasilHilang = mesin.evaluasi(None, None, 4300)
    assert hasilHilang.status == StatusGestur.TIDAK_ADA_TANGAN
    assert hasilHilang.daftarPerintah == [LepasDrag()]


def test_klik_kanan_sekali_per_cubitan_dengan_histeresis():
    mesin = MesinGestur(ConfigAplikasi())
    siapkanDuaJari(mesin, 60)

    hasilTunggu = mesin.evaluasi(
        buatDataTangan(0.80, 0.18, JARI_TUNJUK, tengahTerbukaUntukCubit=True),
        (500, 500),
        100,
    )
    assert hasilTunggu.status == StatusGestur.DIAM
    assert hasilTunggu.daftarPerintah == []

    hasilKlikKanan = mesin.evaluasi(
        buatDataTangan(0.80, 0.18, JARI_TUNJUK, tengahTerbukaUntukCubit=True),
        (500, 500),
        165,
    )
    assert hasilKlikKanan.status == StatusGestur.CUBIT_KANAN
    assert hasilKlikKanan.daftarPerintah == [KlikKanan()]

    hasilHisteresis = mesin.evaluasi(
        buatDataTangan(0.80, 0.28, JARI_TUNJUK, tengahTerbukaUntukCubit=True),
        (500, 500),
        200,
    )
    assert hasilHisteresis.status == StatusGestur.CUBIT_KANAN
    assert hasilHisteresis.daftarPerintah == []

    hasilTahan = mesin.evaluasi(
        buatDataTangan(0.80, 0.18, JARI_TUNJUK, tengahTerbukaUntukCubit=True),
        (500, 500),
        240,
    )
    assert hasilTahan.status == StatusGestur.CUBIT_KANAN
    assert hasilTahan.daftarPerintah == []

    hasilLepas = mesin.evaluasi(buatDataTangan(0.80, 0.33, JARI_TUNJUK), (500, 500), 280)
    assert hasilLepas.status == StatusGestur.GERAK
    assert hasilLepas.daftarPerintah == []


def test_scroll_joystick_kontinu_tahan_di_bawah_dan_kecepatan_progresif():
    mesin = MesinGestur(ConfigAplikasi())

    # jarakTelunjuk=0.24 harus masuk SCROLL (bukan SIAP_CUBIT) saat postur 2 jari lurus
    # postur dua jari dikonfirmasi 60 ms sebelum SCROLL aktif
    mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.500), (600, 400), 40)
    hasilMasuk = mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.500), (600, 400), 100)
    assert hasilMasuk.status == StatusGestur.SCROLL
    assert hasilMasuk.labelHud == "SCROLL"
    assert hasilMasuk.anchorScrollY == pytest.approx(0.500)
    assert hasilMasuk.posisiScrollY == pytest.approx(0.500)
    assert hasilMasuk.daftarPerintah == []

    # gerak sedikit di dalam deadzone (0.03 <= 0.045) harus tetap diam di zona netral
    hasilNetral = mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.530), (600, 400), 140)
    assert hasilNetral.status == StatusGestur.SCROLL
    assert hasilNetral.labelHud == "SCROLL"
    assert hasilNetral.daftarPerintah == []

    # geser ke bawah (0.58) dan tahan diam -> terus scroll ke bawah secara kontinu
    totalTickLambat = 0
    for waktuMs in (180, 220, 260, 300, 340, 380):
        hasilBawah = mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.580), (600, 400), waktuMs)
        assert hasilBawah.status == StatusGestur.SCROLL
        assert hasilBawah.labelHud == "SCROLL DOWN"
        assert hasilBawah.anchorScrollY == pytest.approx(0.500)
        for perintah in hasilBawah.daftarPerintah:
            assert isinstance(perintah, ScrollVertikal)
            assert perintah.deltaTick < 0
            totalTickLambat += abs(perintah.deltaTick)
    assert totalTickLambat > 0

    # geser lebih jauh ke bawah (0.66) pada durasi sama -> kecepatan scroll jauh lebih tinggi
    totalTickCepat = 0
    for waktuMs in (420, 460, 500, 540, 580, 620):
        hasilCepat = mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.660), (600, 400), waktuMs)
        assert hasilCepat.status == StatusGestur.SCROLL
        assert hasilCepat.labelHud == "SCROLL DOWN"
        for perintah in hasilCepat.daftarPerintah:
            assert isinstance(perintah, ScrollVertikal)
            assert perintah.deltaTick < 0
            totalTickCepat += abs(perintah.deltaTick)
    assert totalTickCepat > totalTickLambat * 2

    # geser ke atas melewati titik netral (0.40) -> berbalik arah menjadi SCROLL UP
    totalTickAtas = 0
    for waktuMs in (660, 700, 740, 780):
        hasilAtas = mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.400), (600, 400), waktuMs)
        assert hasilAtas.status == StatusGestur.SCROLL
        assert hasilAtas.labelHud == "SCROLL UP"
        for perintah in hasilAtas.daftarPerintah:
            assert isinstance(perintah, ScrollVertikal)
            assert perintah.deltaTick > 0
            totalTickAtas += perintah.deltaTick
    assert totalTickAtas > 0

    # lonjakan dt besar (5000 ms) ter-clamp (150 ms) agar tidak membanjiri ribuan tick
    hasilLonjak = mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.660), (600, 400), 5780)
    assert len(hasilLonjak.daftarPerintah) == 1
    assert isinstance(hasilLonjak.daftarPerintah[0], ScrollVertikal)
    assert abs(hasilLonjak.daftarPerintah[0].deltaTick) <= 270

    # timestamp duplikat (dt == 0) tidak boleh memicu scroll liar
    hasilDup = mesin.evaluasi(buatDataTangan(0.24, 0.80, JARI_SCROLL, yScroll=0.660), (600, 400), 5780)
    assert hasilDup.daftarPerintah == []

    # keluar dari SCROLL lewat GERAK, cubit, pause, dan tangan hilang wajib mereset anchorScrollY
    hasilKeluar = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK, yScroll=0.660), (600, 400), 5970)
    assert hasilKeluar.status == StatusGestur.GERAK
    assert hasilKeluar.anchorScrollY is None

    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.700), (600, 400), 5980)
    hasilMasukUlang = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.700), (600, 400), 6040)
    assert hasilMasukUlang.status == StatusGestur.SCROLL
    assert hasilMasukUlang.anchorScrollY == pytest.approx(0.700)
    assert hasilMasukUlang.daftarPerintah == []

    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_SCROLL, yScroll=0.550), (600, 400), 6050)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_SCROLL, yScroll=0.550), (600, 400), 6100)
    mesin.evaluasi(buatDataTangan(0.28, 0.80, JARI_TUNJUK, yScroll=0.550), (600, 400), 6140)
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.300), (600, 400), 6150)
    hasilSetelahCubit = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.300), (600, 400), 6210)
    assert hasilSetelahCubit.status == StatusGestur.SCROLL
    assert hasilSetelahCubit.anchorScrollY == pytest.approx(0.300)
    assert hasilSetelahCubit.daftarPerintah == []

    mesin.togglePauseManual(6220)
    mesin.togglePauseManual(6240)
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.800), (600, 400), 6250)
    hasilSetelahPause = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.800), (600, 400), 6310)
    assert hasilSetelahPause.status == StatusGestur.SCROLL
    assert hasilSetelahPause.anchorScrollY == pytest.approx(0.800)
    assert hasilSetelahPause.daftarPerintah == []

    mesin.evaluasi(None, None, 6320)
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.200), (600, 400), 6340)
    hasilSetelahHilang = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.200), (600, 400), 6400)
    assert hasilSetelahHilang.status == StatusGestur.SCROLL
    assert hasilSetelahHilang.anchorScrollY == pytest.approx(0.200)
    assert hasilSetelahHilang.daftarPerintah == []

    # cek invertScroll=True membalik arah tick dan label
    mesinInvert = MesinGestur(ConfigAplikasi(invertScroll=True))
    mesinInvert.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.500), (600, 400), 40)
    mesinInvert.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.500), (600, 400), 100)
    hasilInvert = mesinInvert.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.400), (600, 400), 220)
    assert hasilInvert.labelHud == "SCROLL DOWN"
    assert len(hasilInvert.daftarPerintah) == 1
    assert isinstance(hasilInvert.daftarPerintah[0], ScrollVertikal)
    assert hasilInvert.daftarPerintah[0].deltaTick < 0


def test_telapak_terbuka_pause_resume_1500ms_dan_kepal_tidak_pause():
    mesin = MesinGestur(KONFIG_DRAG_360)

    # menggenggam 2000 ms tidak boleh memicu PAUSE agar tangan rileks tidak pause sendiri
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (300, 300), 0)
    hasilKepal = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_KEPAL), (300, 300), 2000)
    assert hasilKepal.status == StatusGestur.DIAM
    assert hasilKepal.progresPause == 0.0

    # empat jari lurus tanpa jempol terbuka tidak boleh memicu PAUSE
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_EMPAT_TANPA_JEMPOL), (300, 300), 2100)
    hasilTanpaJempol = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_EMPAT_TANPA_JEMPOL), (300, 300), 4100)
    assert hasilTanpaJempol.status == StatusGestur.DIAM
    assert hasilTanpaJempol.progresPause == 0.0

    # lima jari terlihat namun telapak tidak terangkat (tangan lemes) tidak boleh memicu PAUSE
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_LEMES_KEBAWAH), (300, 300), 4200)
    hasilLemes = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_LEMES_KEBAWAH), (300, 300), 6200)
    assert hasilLemes.status == StatusGestur.DIAM
    assert hasilLemes.progresPause == 0.0

    # orientasi telapak menghadap bawah tetap ditolak meski flag telapakTerangkat True
    dataTanganTerbalik = buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA)
    landmarkTerbalik = list(dataTanganTerbalik.titikLandmark)
    landmarkTerbalik[9] = (0.5, 0.95, 0.0)
    dataTerbalik = DataTangan(
        titikLandmark=tuple(landmarkTerbalik),
        skalaTelapak=dataTanganTerbalik.skalaTelapak,
        statusJari=JARI_TELAPAK_TERBUKA,
        waktuMs=0,
    )
    mesin.evaluasi(dataTerbalik, (300, 300), 6300)
    hasilTerbalik = mesin.evaluasi(dataTerbalik, (300, 300), 8300)
    assert hasilTerbalik.status == StatusGestur.DIAM
    assert hasilTerbalik.progresPause == 0.0

    # lima jari terbuka penuh dan terangkat: cek progres 50% dan tepat 1500 ms masuk PAUSE
    hasilAwal = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), (300, 300), 8500)
    assert hasilAwal.status == StatusGestur.DIAM
    assert hasilAwal.progresPause == pytest.approx(0.0)

    hasilSetengah = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), (300, 300), 9250)
    assert hasilSetengah.status == StatusGestur.DIAM
    assert hasilSetengah.progresPause == pytest.approx(0.5)

    hasilHampir = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), (300, 300), 9999)
    assert hasilHampir.status == StatusGestur.DIAM

    hasilPause = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), (300, 300), 10000)
    assert hasilPause.status == StatusGestur.PAUSE
    assert hasilPause.daftarPerintah == []

    # tetap menahan telapak terbuka tanpa menurunkan tangan tidak boleh langsung resume
    for waktuTahan in (10100, 11500, 13000):
        hasilTahanTerus = mesin.evaluasi(
            buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA),
            (300, 300),
            waktuTahan,
        )
        assert hasilTahanTerus.status == StatusGestur.PAUSE
        assert hasilTahanTerus.progresPause == 0.0

    # saat PAUSE, tangan lemes kebawah, terbalik, atau mendekat mencubit tetap tidak boleh auto-resume
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_LEMES_KEBAWAH), (700, 700), 13100)
    hasilPauseLemes = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_LEMES_KEBAWAH), (700, 700), 15100)
    assert hasilPauseLemes.status == StatusGestur.PAUSE
    assert hasilPauseLemes.progresPause == 0.0

    mesin.evaluasi(dataTerbalik, (700, 700), 15200)
    hasilPauseTerbalik = mesin.evaluasi(dataTerbalik, (700, 700), 17200)
    assert hasilPauseTerbalik.status == StatusGestur.PAUSE
    assert hasilPauseTerbalik.progresPause == 0.0

    mesin.evaluasi(buatDataTangan(0.20, 0.80, JARI_TELAPAK_TERBUKA), (700, 700), 17300)
    hasilPauseCubit = mesin.evaluasi(buatDataTangan(0.20, 0.80, JARI_TELAPAK_TERBUKA), (700, 700), 19300)
    assert hasilPauseCubit.status == StatusGestur.PAUSE
    assert hasilPauseCubit.progresPause == 0.0

    # saat PAUSE gerakan telunjuk tetap diabaikan
    hasilAbaikan = mesin.evaluasi(buatDataTangan(0.18, 0.80, JARI_TUNJUK), (700, 700), 19400)
    assert hasilAbaikan.status == StatusGestur.PAUSE
    assert hasilAbaikan.daftarPerintah == []

    # setelah jari diturunkan lalu angkat telapak terbuka penuh selama 1500 ms -> resume ke DIAM
    hasilMulaiBuka = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), (700, 700), 19500)
    assert hasilMulaiBuka.status == StatusGestur.PAUSE
    assert hasilMulaiBuka.progresPause == pytest.approx(0.0)

    hasilProgresResume = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), (700, 700), 20250)
    assert hasilProgresResume.status == StatusGestur.PAUSE
    assert hasilProgresResume.progresPause == pytest.approx(0.5)

    hasilResume = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), (700, 700), 21000)
    assert hasilResume.status == StatusGestur.DIAM
    assert hasilResume.daftarPerintah == []

    # tetap menahan telapak terbuka setelah resume tidak boleh langsung pause lagi
    for waktuSesudahResume in (22100, 23800):
        hasilTetapAktif = mesin.evaluasi(
            buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA),
            (700, 700),
            waktuSesudahResume,
        )
        assert hasilTetapAktif.status == StatusGestur.DIAM
        assert hasilTetapAktif.progresPause == 0.0

    # togglePauseManual saat DRAG harus mengembalikan LepasDrag dan masuk PAUSE
    mesinDrag = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (100, 100), 100)
    mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (100, 100), 150)
    hasilMulai = mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (100, 100), 510)
    assert hasilMulai.status == StatusGestur.DRAG

    perintahPause = mesinDrag.togglePauseManual(550)
    assert perintahPause == [LepasDrag()]
    hasilSetelahPause = mesinDrag.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (200, 200), 580)
    assert hasilSetelahPause.status == StatusGestur.PAUSE
    assert hasilSetelahPause.daftarPerintah == []

    perintahResume = mesinDrag.togglePauseManual(620)
    assert perintahResume == []
    hasilAktifLagi = mesinDrag.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (200, 200), 660)
    assert hasilAktifLagi.status == StatusGestur.GERAK
    assert hasilAktifLagi.daftarPerintah == [PindahKursor(200, 200)]


def test_angkat_telunjuk_genggam_lainnya_murni_gerak_tanpa_klik_kanan_atau_cubit():
    mesin = MesinGestur(ConfigAplikasi())

    # kondisi nyata: telunjuk lurus, jari tengah menggenggam dekat jempol, dan jempol dekat sendi PIP telunjuk
    dataGenggam = buatDataTangan(
        jarakTelunjuk=0.30,
        jarakTengah=0.14,
        statusJari=JARI_TUNJUK,
        jarakPipTelunjuk=0.15,
        tengahTerbukaUntukCubit=False,
    )
    for waktuMs in (100, 180, 260, 340):
        hasil = mesin.evaluasi(dataGenggam, (350 + waktuMs, 420), waktuMs)
        assert hasil.status == StatusGestur.GERAK
        assert hasil.daftarPerintah == [PindahKursor(350 + waktuMs, 420)]


def test_hanya_telunjuk_saja_yang_bisa_gerak_jari_lain_masuk_diam():
    mesin = MesinGestur(ConfigAplikasi())

    posturNonGerak = [
        StatusJari(False, True, False, False),
        StatusJari(False, False, True, False),
        StatusJari(False, False, False, True),
        StatusJari(True, False, True, False),
        StatusJari(True, False, False, True),
        StatusJari(True, True, True, True),
        JARI_KEPAL,
    ]
    waktuMs = 100
    for statusJari in posturNonGerak:
        hasil = mesin.evaluasi(
            buatDataTangan(0.80, 0.80, statusJari),
            (400 + waktuMs, 350),
            waktuMs,
        )
        assert hasil.status == StatusGestur.DIAM
        assert hasil.daftarPerintah == []
        waktuMs += 50

    # kelingking lurus sementara telunjuk terlipat di dalam telapak dekat jempol -> tetap DIAM, tidak cubit
    dataKelingking = buatDataTangan(
        jarakTelunjuk=0.15,
        jarakTengah=0.80,
        statusJari=StatusJari(False, False, False, True),
        telunjukTerlipatDalamTelapak=True,
    )
    for stepMs in (500, 560, 620):
        hasilKelingking = mesin.evaluasi(dataKelingking, (650, 350), stepMs)
        assert hasilKelingking.status == StatusGestur.DIAM
        assert hasilKelingking.daftarPerintah == []

    # saat hanya telunjuk saja yang lurus, barulah status GERAK dan kursor bergerak
    hasilGerak = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (700, 360), 660)
    assert hasilGerak.status == StatusGestur.GERAK
    assert hasilGerak.daftarPerintah == [PindahKursor(700, 360)]


def test_klik_kanan_butuh_jari_tengah_terangkat_dan_konfirmasi():
    mesin = MesinGestur(ConfigAplikasi())
    siapkanDuaJari(mesin, 60)

    # glitch 1 frame < 60 ms tidak boleh langsung klik kanan
    hasilGlitch = mesin.evaluasi(
        buatDataTangan(0.80, 0.16, JARI_TUNJUK, tengahTerbukaUntukCubit=True),
        (500, 500),
        100,
    )
    assert hasilGlitch.daftarPerintah == []

    # kembali normal sebelum 60 ms -> tidak jadi klik kanan
    mesin.evaluasi(buatDataTangan(0.80, 0.60, JARI_TUNJUK), (510, 505), 140)
    # kursor bergerak lagi setelah masa tahan pasca dua jari lewat
    hasilBatal = mesin.evaluasi(buatDataTangan(0.80, 0.60, JARI_TUNJUK), (510, 505), 260)
    assert hasilBatal.status == StatusGestur.GERAK
    assert hasilBatal.daftarPerintah == [PindahKursor(510, 505)]

    # jari tengah terlipat (tidak terangkat keluar telapak) tanpa dua jari lebih dulu tetap tidak klik kanan meski ditahan > 60 ms
    mesinTerlipat = MesinGestur(ConfigAplikasi())
    mesinTerlipat.evaluasi(buatDataTangan(0.80, 0.15, JARI_TUNJUK, tengahTerbukaUntukCubit=False), (520, 510), 200)
    hasilTerlipat = mesinTerlipat.evaluasi(
        buatDataTangan(0.80, 0.15, JARI_TUNJUK, tengahTerbukaUntukCubit=False),
        (525, 515),
        300,
    )
    assert hasilTerlipat.status == StatusGestur.GERAK
    assert hasilTerlipat.daftarPerintah == [PindahKursor(525, 515)]

    # sesudah dua jari terangkat, cubit yang ditahan >= 60 ms memicu klik kanan
    mesin.evaluasi(buatDataTangan(0.80, 0.16, JARI_TUNJUK, tengahTerbukaUntukCubit=True), (525, 515), 350)
    hasilValid = mesin.evaluasi(
        buatDataTangan(0.80, 0.16, JARI_TUNJUK, tengahTerbukaUntukCubit=True),
        (525, 515),
        410,
    )
    assert hasilValid.status == StatusGestur.CUBIT_KANAN
    assert hasilValid.daftarPerintah == [KlikKanan()]


def test_cubit_kiri_butuh_ujung_telunjuk_dan_konfirmasi_20ms():
    mesin = buatMesinSudahMenunjuk()

    # glitch 1 frame cubit kiri lalu langsung lepas (< 20 ms) tidak boleh mengirim KlikKiri
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (250, 250), 50)
    hasilGlitch = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (255, 255), 100)
    assert hasilGlitch.status == StatusGestur.SIAP_CUBIT
    hasilBatal = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (260, 260), 110)
    assert hasilBatal.status == StatusGestur.GERAK
    assert KlikKiri() not in hasilBatal.daftarPerintah

    # cubitan valid ditahan >= 20 ms (frame ke-2 masih < 0.28) lalu lepas -> KlikKiri
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (260, 260), 200)
    hasilTahan = mesin.evaluasi(buatDataTangan(0.25, 0.80, JARI_TUNJUK), (260, 260), 220)
    assert hasilTahan.status == StatusGestur.CUBIT_KIRI_TAHAN
    hasilKlik = mesin.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (260, 260), 260)
    assert hasilKlik.daftarPerintah == [KlikKiri()]


def test_cubit_cepat_dan_tangan_agak_kedepan_langsung_klik_kiri_bukan_drag():
    # 1. Cubitan cepat melewati closing freeze -> 1 frame kontak langsung KlikKiri saat lepas
    mesinCepat = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    assert mesinCepat.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (500, 300), 100).daftarPerintah == [
        PindahKursor(500, 300)
    ]
    assert mesinCepat.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (504, 340), 120).daftarPerintah == []
    hasilKontak = mesinCepat.evaluasi(buatDataTangan(0.21, 0.80, JARI_TUNJUK), (506, 360), 140)
    assert hasilKontak.status == StatusGestur.CUBIT_KIRI_TAHAN
    hasilKlikCepat = mesinCepat.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (505, 320), 165)
    assert hasilKlikCepat.daftarPerintah == [KlikKiri()]

    # 2. Posisi tangan agak ke depan (ujung telunjuk menekuk ke depan kamera) tetap valid untuk klik kiri
    dataMiringDepan = buatDataTangan(0.21, 0.80, JARI_TUNJUK)
    landmarkDepan = list(dataMiringDepan.titikLandmark)
    # dist(5,0)=0.20, dist(6,0)=0.24, buat dist(8,0) sekitar 0.88 * dist(5,0) dan 0.73 * dist(6,0)
    landmarkDepan[5] = (0.50, 0.60, 0.0)
    landmarkDepan[6] = (0.50, 0.56, 0.0)
    landmarkDepan[4] = (0.48, 0.625, 0.0)
    landmarkDepan[8] = (0.522, 0.625, 0.0)
    dataDepan = DataTangan(
        titikLandmark=tuple(landmarkDepan),
        skalaTelapak=0.20,
        statusJari=JARI_TUNJUK,
        waktuMs=200,
    )
    mesinDepan = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesinDepan.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (400, 400), 100)
    hasilSiapDepan = mesinDepan.evaluasi(dataDepan, (405, 420), 130)
    assert hasilSiapDepan.status == StatusGestur.SIAP_CUBIT
    hasilTahanDepan = mesinDepan.evaluasi(dataDepan, (405, 420), 155)
    assert hasilTahanDepan.status == StatusGestur.CUBIT_KIRI_TAHAN
    hasilKlikDepan = mesinDepan.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (405, 410), 185)
    assert hasilKlikDepan.daftarPerintah == [KlikKiri()]

    # 3. Cubit mantap 300 ms (< 360 ms) masih KlikKiri bukan DRAG; >= 360 ms baru masuk DRAG
    mesinBatasDrag = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesinBatasDrag.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (300, 300), 100)
    mesinBatasDrag.evaluasi(buatDataTangan(0.21, 0.80, JARI_TUNJUK), (300, 300), 120)
    assert mesinBatasDrag.evaluasi(buatDataTangan(0.21, 0.80, JARI_TUNJUK), (300, 300), 140).status == (
        StatusGestur.CUBIT_KIRI_TAHAN
    )
    assert mesinBatasDrag.evaluasi(buatDataTangan(0.21, 0.80, JARI_TUNJUK), (300, 300), 440).status == (
        StatusGestur.CUBIT_KIRI_TAHAN
    )
    hasilBukanDrag = mesinBatasDrag.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (300, 300), 460)
    assert hasilBukanDrag.daftarPerintah == [KlikKiri()]

    mesinDrag = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesinDrag.evaluasi(buatDataTangan(0.21, 0.80, JARI_TUNJUK), (300, 300), 500)
    assert mesinDrag.evaluasi(buatDataTangan(0.21, 0.80, JARI_TUNJUK), (300, 300), 520).status == (
        StatusGestur.CUBIT_KIRI_TAHAN
    )
    hasilMasukDrag = mesinDrag.evaluasi(buatDataTangan(0.21, 0.80, JARI_TUNJUK), (300, 300), 880)
    assert hasilMasukDrag.status == StatusGestur.DRAG
    assert hasilMasukDrag.daftarPerintah == [MulaiDrag()]


def test_skala_telapak_nol_tidak_crash():
    mesin = buatMesinSudahMenunjuk(KONFIG_DRAG_360)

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
    siapkanTunjuk(mesin, 120)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (200, 200), 130)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (200, 200), 160)
    hasilDrag = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (200, 200), 520)
    assert hasilDrag.status == StatusGestur.DRAG

    dataNol = buatDataTangan(0.15, 0.80, JARI_TUNJUK, skalaTelapak=0.0)
    assert mesin.evaluasi(dataNol, (200, 200), 550).daftarPerintah == []
    hasilKecil = mesin.evaluasi(
        buatDataTangan(0.15, 0.80, JARI_TUNJUK, skalaTelapak=1e-4),
        (200, 200),
        650,
    )
    assert hasilKecil.status == StatusGestur.TIDAK_ADA_TANGAN
    assert hasilKecil.daftarPerintah == [LepasDrag()]
    assert hasilKecil.rasioCubitKiri is None

    # saat CUBIT_KIRI_TAHAN lalu skalaTelapak nol, kembali ke TIDAK_ADA_TANGAN tanpa LepasDrag
    siapkanTunjuk(mesin, 720)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (200, 200), 750)
    hasilCubit = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (200, 200), 800)
    assert hasilCubit.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert mesin.evaluasi(dataNol, (200, 200), 840).daftarPerintah == []
    hasilTahanKecil = mesin.evaluasi(
        buatDataTangan(0.15, 0.80, JARI_TUNJUK, skalaTelapak=0.0),
        (200, 200),
        940,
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


def test_integrasi_ekstrak_dan_mesin_gestur_tolak_tangan_lemes_kebawah_lalu_terangkat_resume():
    landmarkTegak: list[tuple[float, float, float]] = [(0.5, 0.8, 0.0)] * 21
    landmarkTegak[0] = (0.50, 0.80, 0.0)
    landmarkTegak[1] = (0.42, 0.72, 0.0)
    landmarkTegak[2] = (0.36, 0.65, 0.0)
    landmarkTegak[3] = (0.31, 0.58, 0.0)
    landmarkTegak[4] = (0.26, 0.52, 0.0)
    landmarkTegak[5] = (0.44, 0.58, 0.0)
    landmarkTegak[6] = (0.44, 0.45, 0.0)
    landmarkTegak[7] = (0.44, 0.35, 0.0)
    landmarkTegak[8] = (0.44, 0.25, 0.0)
    landmarkTegak[9] = (0.50, 0.56, 0.0)
    landmarkTegak[10] = (0.50, 0.43, 0.0)
    landmarkTegak[11] = (0.50, 0.33, 0.0)
    landmarkTegak[12] = (0.50, 0.22, 0.0)
    landmarkTegak[13] = (0.56, 0.58, 0.0)
    landmarkTegak[14] = (0.56, 0.46, 0.0)
    landmarkTegak[15] = (0.56, 0.38, 0.0)
    landmarkTegak[16] = (0.56, 0.28, 0.0)
    landmarkTegak[17] = (0.62, 0.61, 0.0)
    landmarkTegak[18] = (0.62, 0.50, 0.0)
    landmarkTegak[19] = (0.62, 0.42, 0.0)
    landmarkTegak[20] = (0.62, 0.33, 0.0)

    landmarkKebawah = [(x, 1.0 - y, z) for x, y, z in landmarkTegak]

    mesin = MesinGestur(ConfigAplikasi())
    mesin.togglePauseManual(100)

    # tahan 5 jari mengarah ke bawah selama 2000 ms saat PAUSE -> wajib tetap PAUSE
    dataAwalBawah = ekstrakDataTangan(landmarkKebawah, waktuMs=1200)
    dataAkhirBawah = ekstrakDataTangan(landmarkKebawah, waktuMs=3200)
    assert dataAwalBawah is not None
    assert dataAkhirBawah is not None
    assert mesin.evaluasi(dataAwalBawah, (400, 400), 1200).status == StatusGestur.PAUSE
    hasilTahanBawah = mesin.evaluasi(dataAkhirBawah, (400, 400), 3200)
    assert hasilTahanBawah.status == StatusGestur.PAUSE
    assert hasilTahanBawah.progresPause == 0.0

    # setelah 5 jari benar-benar diangkat tegak ke atas selama 1500 ms -> berhasil resume
    dataMulaiTegak = ekstrakDataTangan(landmarkTegak, waktuMs=3300)
    dataSetengahTegak = ekstrakDataTangan(landmarkTegak, waktuMs=4050)
    dataPenuhTegak = ekstrakDataTangan(landmarkTegak, waktuMs=4800)
    assert dataMulaiTegak is not None
    assert dataSetengahTegak is not None
    assert dataPenuhTegak is not None
    assert mesin.evaluasi(dataMulaiTegak, (400, 400), 3300).status == StatusGestur.PAUSE
    hasilSetengahTegak = mesin.evaluasi(dataSetengahTegak, (400, 400), 4050)
    assert hasilSetengahTegak.status == StatusGestur.PAUSE
    assert hasilSetengahTegak.progresPause == pytest.approx(0.5)
    hasilResume = mesin.evaluasi(dataPenuhTegak, (400, 400), 4800)
    assert hasilResume.status == StatusGestur.DIAM


def test_closing_freeze_dan_rollback_anchor_saat_cubit_cepat():
    # 1. Closing freeze menahan kursor saat telunjuk mulai menutup cepat
    mesinFreeze = buatMesinSudahMenunjuk()
    hasilBidik = mesinFreeze.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (600, 300), 100)
    assert hasilBidik.daftarPerintah == [PindahKursor(600, 300)]

    hasilMenutup1 = mesinFreeze.evaluasi(buatDataTangan(0.50, 0.80, JARI_TUNJUK), (604, 360), 120)
    assert hasilMenutup1.status == StatusGestur.GERAK
    assert hasilMenutup1.daftarPerintah == []

    hasilMenutup2 = mesinFreeze.evaluasi(buatDataTangan(0.34, 0.80, JARI_TUNJUK), (606, 400), 140)
    assert hasilMenutup2.status == StatusGestur.GERAK
    assert hasilMenutup2.daftarPerintah == []

    hasilSiap = mesinFreeze.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (608, 420), 160)
    assert hasilSiap.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilSiap.daftarPerintah == []

    hasilTahan = mesinFreeze.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (608, 420), 210)
    assert hasilTahan.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilTahan.daftarPerintah == []

    hasilKlik = mesinFreeze.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (608, 420), 250)
    assert hasilKlik.daftarPerintah == [KlikKiri()]

    # 2. Rollback menarik kursor balik ke titik bidik bila sempat bergeser 1 frame sebelum freeze
    mesinRollback = buatMesinSudahMenunjuk()
    assert mesinRollback.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (600, 300), 100).daftarPerintah == [
        PindahKursor(600, 300)
    ]
    assert mesinRollback.evaluasi(buatDataTangan(0.62, 0.80, JARI_TUNJUK), (603, 345), 120).daftarPerintah == [
        PindahKursor(603, 345)
    ]
    hasilSiapRollback = mesinRollback.evaluasi(buatDataTangan(0.18, 0.80, JARI_TUNJUK), (606, 390), 140)
    assert hasilSiapRollback.status == StatusGestur.SIAP_CUBIT
    assert hasilSiapRollback.daftarPerintah == [PindahKursor(600, 300)]
    hasilTahanRollback = mesinRollback.evaluasi(buatDataTangan(0.18, 0.80, JARI_TUNJUK), (606, 390), 190)
    assert hasilTahanRollback.status == StatusGestur.CUBIT_KIRI_TAHAN
    assert hasilTahanRollback.daftarPerintah == []

    # 3. Rollback tetap bekerja melewati 1 frame DIAM sesaat sebelum cubit
    mesinDiam = buatMesinSudahMenunjuk()
    mesinDiam.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (600, 300), 100)
    mesinDiam.evaluasi(buatDataTangan(0.62, 0.80, JARI_TUNJUK), (603, 340), 120)
    hasilFrameDiam = mesinDiam.evaluasi(buatDataTangan(0.35, 0.80, JARI_KEPAL), (604, 360), 140)
    assert hasilFrameDiam.status == StatusGestur.DIAM
    hasilCubitSetelahDiam = mesinDiam.evaluasi(buatDataTangan(0.18, 0.80, JARI_TUNJUK), (605, 380), 160)
    assert hasilCubitSetelahDiam.status == StatusGestur.SIAP_CUBIT
    assert hasilCubitSetelahDiam.daftarPerintah == [PindahKursor(600, 300)]

    # 4a. Menggeser tangan ikut bergerak -> tidak freeze dan tidak rollback ke posisi lama
    mesinGeser = buatMesinSudahMenunjuk()
    mesinGeser.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK, geserX=0.0), (200, 200), 100)
    hasilGeserTangan = mesinGeser.evaluasi(
        buatDataTangan(0.45, 0.80, JARI_TUNJUK, geserX=0.10),
        (500, 220),
        120,
    )
    assert hasilGeserTangan.daftarPerintah == [PindahKursor(500, 220)]
    hasilSiapGeser = mesinGeser.evaluasi(
        buatDataTangan(0.18, 0.80, JARI_TUNJUK, geserX=0.10),
        (505, 225),
        140,
    )
    assert PindahKursor(200, 200) not in hasilSiapGeser.daftarPerintah

    # 4b. Batal cubit saat freeze aktif -> freeze otomatis lepas dan kursor kembali bergerak
    mesinBatal = buatMesinSudahMenunjuk()
    mesinBatal.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (300, 300), 100)
    assert mesinBatal.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (304, 340), 120).daftarPerintah == []
    hasilBatal = mesinBatal.evaluasi(buatDataTangan(0.52, 0.80, JARI_TUNJUK), (320, 320), 140)
    assert hasilBatal.daftarPerintah == [PindahKursor(320, 320)]

    # 5. Double-click tetap mengunci klik pertama meski ujung jari sempat jatuh > 45 px di cubit kedua
    mesinDbl = buatMesinSudahMenunjuk()
    mesinDbl.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (400, 400), 80)
    mesinDbl.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 100)
    mesinDbl.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 150)
    assert mesinDbl.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (400, 400), 200).daftarPerintah == [
        KlikKiri()
    ]

    mesinDbl.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (405, 405), 240)
    hasilSiapDbl = mesinDbl.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (405, 470), 280)
    assert hasilSiapDbl.status == StatusGestur.SIAP_CUBIT
    assert hasilSiapDbl.daftarPerintah == [PindahKursor(400, 400)]
    mesinDbl.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (405, 470), 330)
    hasilKlikDbl = mesinDbl.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (405, 470), 380)
    assert hasilKlikDbl.daftarPerintah == [KlikKiri()]
    assert hasilKlikDbl.labelHud == "DBL-CLICK"


def test_menggenggam_selalu_diam_meski_jempol_dekat_telunjuk_dan_tidak_rusak_cubit_kiri():
    mesin = MesinGestur(KONFIG_DRAG_360)

    # kepalan penuh walau jarak jempol-telunjuk sangat dekat (0.14) wajib tetap DIAM selama digeser
    for indeks, waktuMs in enumerate((100, 150, 250, 450, 650)):
        hasilKepal = mesin.evaluasi(
            buatDataTangan(0.14, 0.80, JARI_MENGGENGGAM),
            (300 + indeks * 50, 300 + indeks * 20),
            waktuMs,
        )
        assert hasilKepal.status == StatusGestur.DIAM
        assert hasilKepal.daftarPerintah == []

    # saat DRAG lalu menggenggam penuh -> langsung melepas drag dan masuk DIAM
    siapkanTunjuk(mesin, 710)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 720)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 750)
    assert mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (400, 400), 1120).status == StatusGestur.DRAG

    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_MENGGENGGAM), (420, 420), 1150)
    hasilKepalLepasDrag = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_MENGGENGGAM), (420, 420), 1250)
    assert hasilKepalLepasDrag.status == StatusGestur.DIAM
    assert hasilKepalLepasDrag.daftarPerintah == [LepasDrag()]

    # integrasi ekstrakDataTangan: tangan menggenggam rapat tidak memicu cubit, cubit miring depan tetap klik kiri
    landmarkKepalRapat: list[tuple[float, float, float]] = [(0.5, 0.8, 0.0)] * 21
    landmarkKepalRapat[0] = (0.50, 0.80, 0.0)
    landmarkKepalRapat[1] = (0.42, 0.72, 0.0)
    landmarkKepalRapat[2] = (0.39, 0.65, 0.0)
    landmarkKepalRapat[3] = (0.42, 0.60, 0.0)
    landmarkKepalRapat[4] = (0.45, 0.58, 0.0)
    landmarkKepalRapat[5] = (0.44, 0.58, 0.0)
    landmarkKepalRapat[6] = (0.44, 0.45, 0.0)
    landmarkKepalRapat[7] = (0.44, 0.53, 0.0)
    landmarkKepalRapat[8] = (0.44, 0.60, 0.0)
    landmarkKepalRapat[9] = (0.50, 0.56, 0.0)
    landmarkKepalRapat[10] = (0.50, 0.43, 0.0)
    landmarkKepalRapat[11] = (0.50, 0.52, 0.0)
    landmarkKepalRapat[12] = (0.50, 0.59, 0.0)
    landmarkKepalRapat[13] = (0.56, 0.58, 0.0)
    landmarkKepalRapat[14] = (0.56, 0.46, 0.0)
    landmarkKepalRapat[15] = (0.56, 0.54, 0.0)
    landmarkKepalRapat[16] = (0.56, 0.61, 0.0)
    landmarkKepalRapat[17] = (0.62, 0.61, 0.0)
    landmarkKepalRapat[18] = (0.62, 0.50, 0.0)
    landmarkKepalRapat[19] = (0.62, 0.57, 0.0)
    landmarkKepalRapat[20] = (0.62, 0.64, 0.0)

    mesinIntegrasi = MesinGestur(KONFIG_DRAG_360)
    for waktuKepal in (100, 140, 220):
        dataKepal = ekstrakDataTangan(landmarkKepalRapat, waktuMs=waktuKepal)
        assert dataKepal is not None
        hasilDiam = mesinIntegrasi.evaluasi(dataKepal, (500, 500), waktuKepal)
        assert hasilDiam.status == StatusGestur.DIAM
        assert hasilDiam.daftarPerintah == []

    # ganti ke postur cubit klik kiri di depan telapak -> tetap sukses KlikKiri saat lepas
    landmarkCubitDepan = list(landmarkKepalRapat)
    landmarkCubitDepan[6] = (0.43, 0.44, 0.0)
    landmarkCubitDepan[7] = (0.40, 0.46, 0.0)
    landmarkCubitDepan[8] = (0.37, 0.49, 0.0)
    landmarkCubitDepan[3] = (0.37, 0.54, 0.0)
    landmarkCubitDepan[4] = (0.35, 0.50, 0.0)

    # setelah mengepal wajib menunjuk sebentar sebelum mencubit lagi
    siapkanTunjuk(mesinIntegrasi, 290)
    dataCubit1 = ekstrakDataTangan(landmarkCubitDepan, waktuMs=300)
    dataCubit2 = ekstrakDataTangan(landmarkCubitDepan, waktuMs=340)
    assert dataCubit1 is not None and dataCubit2 is not None
    assert mesinIntegrasi.evaluasi(dataCubit1, (500, 500), 300).status == StatusGestur.SIAP_CUBIT
    assert mesinIntegrasi.evaluasi(dataCubit2, (500, 500), 340).status == StatusGestur.CUBIT_KIRI_TAHAN

    landmarkBuka = list(landmarkKepalRapat)
    landmarkBuka[3] = (0.31, 0.58, 0.0)
    landmarkBuka[4] = (0.26, 0.52, 0.0)
    landmarkBuka[7] = (0.44, 0.35, 0.0)
    landmarkBuka[8] = (0.44, 0.25, 0.0)
    dataBuka = ekstrakDataTangan(landmarkBuka, waktuMs=380)
    assert dataBuka is not None
    hasilKlik = mesinIntegrasi.evaluasi(dataBuka, (500, 500), 380)
    assert hasilKlik.status == StatusGestur.GERAK
    assert hasilKlik.daftarPerintah == [KlikKiri()]


def test_tahan_pasca_klik_kiri_dan_kompensasi_offset_drag():
    mesin = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (300, 300), 50)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (300, 300), 80)
    mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (300, 315), 110)

    hasilKlik = mesin.evaluasi(buatDataTangan(0.35, 0.80, JARI_TUNJUK), (300, 330), 140)
    assert hasilKlik.daftarPerintah == [KlikKiri()]

    # dalam 110 ms pasca klik dan rasio belum terbuka penuh (< 0.65), kursor tidak boleh meloncat
    hasilTahan = mesin.evaluasi(buatDataTangan(0.45, 0.80, JARI_TUNJUK), (300, 345), 190)
    assert hasilTahan.status == StatusGestur.GERAK
    assert hasilTahan.daftarPerintah == []

    # setelah >= 110 ms atau terbuka lebar, kursor kembali bergerak normal
    hasilBebas = mesin.evaluasi(buatDataTangan(0.75, 0.80, JARI_TUNJUK), (310, 350), 260)
    assert hasilBebas.status == StatusGestur.GERAK
    assert hasilBebas.daftarPerintah == [PindahKursor(310, 350)]

    # masuk DRAG dari posisi tangan yang sudah turun 25 px tidak boleh memicu loncatan awal
    mesinDrag = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesinDrag.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (10, 200), 50)
    mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (10, 200), 80)
    mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (10, 200), 110)
    hasilMulai = mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (20, 225), 480)
    assert hasilMulai.daftarPerintah == [MulaiDrag()]

    hasilGeser = mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (25, 235), 510)
    assert hasilGeser.daftarPerintah == [PindahKursor(15, 210)]

    # clamping >= 0 saat kompensasi offset ke arah negatif
    hasilClamp = mesinDrag.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (5, 240), 540)
    assert hasilClamp.daftarPerintah == [PindahKursor(0, 215)]

    mesinDrag.evaluasi(buatDataTangan(0.60, 0.80, JARI_TUNJUK), (5, 240), 570)
    hasilSetelahDrop = mesinDrag.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (150, 240), 700)
    assert hasilSetelahDrop.daftarPerintah == [PindahKursor(150, 240)]


def test_klik_kanan_leluasa_dan_cooldown_scroll_pasca_klik_kanan():
    mesin = MesinGestur(ConfigAplikasi())
    siapkanDuaJari(mesin, 60)

    # cubit jari tengah meski rasioCubitKiri turun ke 0.34 (> 0.29) tetap masuk klik kanan
    assert (
        mesin.evaluasi(
            buatDataTangan(0.34, 0.18, JARI_SCROLL, tengahTerbukaUntukCubit=True),
            (400, 400),
            100,
        ).status
        == StatusGestur.DIAM
    )
    hasilKlikKanan = mesin.evaluasi(
        buatDataTangan(0.34, 0.18, JARI_SCROLL, tengahTerbukaUntukCubit=True),
        (400, 400),
        170,
    )
    assert hasilKlikKanan.status == StatusGestur.CUBIT_KANAN
    assert hasilKlikKanan.daftarPerintah == [KlikKanan()]

    # saat melepas ke zona transisi (0.28 <= 0.32), tidak boleh langsung tersambar SCROLL
    hasilTransisi = mesin.evaluasi(
        buatDataTangan(0.80, 0.28, JARI_SCROLL, tengahTerbukaUntukCubit=True),
        (400, 400),
        200,
    )
    assert hasilTransisi.status == StatusGestur.CUBIT_KANAN

    # keluar penuh di 230 ms -> cooldown scroll 300 ms aktif sampai 530 ms
    hasilKeluar = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL), (400, 400), 230)
    assert hasilKeluar.status == StatusGestur.DIAM

    hasilDalamCooldown = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL), (400, 400), 400)
    assert hasilDalamCooldown.status == StatusGestur.DIAM

    # scroll aktif setelah cooldown lewat dan postur dua jari terkonfirmasi 60 ms
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL), (400, 400), 535)
    hasilLewatCooldown = mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_SCROLL), (400, 400), 595)
    assert hasilLewatCooldown.status == StatusGestur.SCROLL


def test_toggle_pause_manual_reset_posisi_kursor_terakhir():
    mesin = MesinGestur(ConfigAplikasi())
    mesin.evaluasi(buatDataTangan(0.80, 0.80, JARI_TUNJUK), (100, 100), 50)
    mesin.togglePauseManual(100)
    assert mesin.togglePauseManual(150) == []

    siapkanTunjuk(mesin, 220)
    # setelah resume manual, cubitan baru di (700, 500) tidak boleh menarik balik ke (100, 100)
    hasilSiap = mesin.evaluasi(buatDataTangan(0.15, 0.80, JARI_TUNJUK), (700, 500), 250)
    assert hasilSiap.status == StatusGestur.SIAP_CUBIT
    assert hasilSiap.daftarPerintah == []


def test_postur_menghadap_kamera_pakai_kedalaman_z_tanpa_rusak_samping():
    def _buatDataZ(
        jarakTelunjuk: float,
        jarakTengah: float,
        statusJari: StatusJari,
        waktuMs: int,
        *,
        z4: float = 0.0,
        z5: float = 0.0,
        z6: float = 0.0,
        z8: float = 0.0,
        z10: float = 0.0,
        z12: float = 0.0,
        tengahTerbuka: bool = False,
    ) -> DataTangan:
        dasar = buatDataTangan(
            jarakTelunjuk,
            jarakTengah,
            statusJari,
            waktuMs=waktuMs,
            tengahTerbukaUntukCubit=tengahTerbuka,
        )
        lm = list(dasar.titikLandmark)
        lm[0] = (lm[0][0], lm[0][1], 0.0)
        lm[4] = (lm[4][0], lm[4][1], z4)
        lm[5] = (lm[5][0], lm[5][1], z5)
        lm[6] = (lm[6][0], lm[6][1], z6)
        lm[8] = (lm[8][0], lm[8][1], z8)
        lm[10] = (lm[10][0], lm[10][1], z10)
        lm[12] = (lm[12][0], lm[12][1], z12)
        return DataTangan(
            titikLandmark=tuple(lm),
            skalaTelapak=dasar.skalaTelapak,
            statusJari=statusJari,
            waktuMs=waktuMs,
            rasioAspek=1.0,
        )

    # 1. Telunjuk menunjuk lurus ke depan kamera (z8 jauh di depan z4), 2D tumpang tindih 0.15 -> tetap GERAK
    mesin = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    hasilGerakDepan = mesin.evaluasi(
        _buatDataZ(0.15, 0.80, JARI_TUNJUK, 100, z4=-0.02, z6=-0.06, z8=-0.12),
        (400, 400),
        100,
    )
    assert hasilGerakDepan.status == StatusGestur.GERAK
    assert hasilGerakDepan.daftarPerintah == [PindahKursor(400, 400)]

    # 2. Cubit cepat menghadap kamera (z4 dan z8 rapat di depan z6, proyeksi 2D agak pendek) -> KlikKiri
    dataCubitDepan1 = _buatDataZ(0.18, 0.80, JARI_TUNJUK, 130, z4=-0.08, z6=-0.03, z8=-0.085)
    dataCubitDepan2 = _buatDataZ(0.18, 0.80, JARI_TUNJUK, 155, z4=-0.08, z6=-0.03, z8=-0.085)
    assert mesin.evaluasi(dataCubitDepan1, (405, 420), 130).status == StatusGestur.SIAP_CUBIT
    assert mesin.evaluasi(dataCubitDepan2, (405, 420), 155).status == StatusGestur.CUBIT_KIRI_TAHAN
    hasilKlikDepan = mesin.evaluasi(
        _buatDataZ(0.35, 0.80, JARI_TUNJUK, 180, z4=-0.04, z6=-0.05, z8=-0.09),
        (405, 410),
        180,
    )
    assert hasilKlikDepan.status == StatusGestur.GERAK
    assert hasilKlikDepan.daftarPerintah == [KlikKiri()]

    # 3. DRAG menghadap depan kamera lalu lepas via Z atau 2D langsung LepasDrag
    mesinDrag = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesinDrag.evaluasi(_buatDataZ(0.80, 0.80, JARI_TUNJUK, 50), (300, 300), 50)
    mesinDrag.evaluasi(_buatDataZ(0.18, 0.80, JARI_TUNJUK, 80, z4=-0.08, z6=-0.03, z8=-0.085), (300, 300), 80)
    mesinDrag.evaluasi(_buatDataZ(0.18, 0.80, JARI_TUNJUK, 110, z4=-0.08, z6=-0.03, z8=-0.085), (300, 300), 110)
    hasilMulaiDrag = mesinDrag.evaluasi(
        _buatDataZ(0.18, 0.80, JARI_TUNJUK, 480, z4=-0.08, z6=-0.03, z8=-0.085),
        (300, 300),
        480,
    )
    assert hasilMulaiDrag.status == StatusGestur.DRAG
    assert hasilMulaiDrag.daftarPerintah == [MulaiDrag()]

    # lepas cubitan di sumbu Z (|z4 - z8| / 0.2 = 0.45 > 0.40) meski 2D masih 0.18 -> langsung LepasDrag
    hasilDropZ = mesinDrag.evaluasi(
        _buatDataZ(0.18, 0.80, JARI_TUNJUK, 510, z4=-0.02, z6=-0.05, z8=-0.11),
        (350, 320),
        510,
    )
    assert hasilDropZ.status == StatusGestur.GERAK
    assert hasilDropZ.daftarPerintah == [LepasDrag()]

    # 4. Klik kanan menghadap depan kamera saat telunjuk menunjuk maju jauh di Z -> tetap KlikKanan
    mesinKanan = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    siapkanDuaJari(mesinKanan, 60)
    dataKananDepan1 = _buatDataZ(
        0.15,
        0.24,
        JARI_SCROLL,
        100,
        z4=-0.06,
        z6=-0.08,
        z8=-0.15,
        z10=-0.02,
        z12=-0.065,
        tengahTerbuka=True,
    )
    dataKananDepan2 = _buatDataZ(
        0.15,
        0.24,
        JARI_SCROLL,
        170,
        z4=-0.06,
        z6=-0.08,
        z8=-0.15,
        z10=-0.02,
        z12=-0.065,
        tengahTerbuka=True,
    )
    assert mesinKanan.evaluasi(dataKananDepan1, (500, 500), 100).status == StatusGestur.DIAM
    hasilKanan = mesinKanan.evaluasi(dataKananDepan2, (500, 500), 170)
    assert hasilKanan.status == StatusGestur.CUBIT_KANAN
    assert hasilKanan.daftarPerintah == [KlikKanan()]

    # 5. Cubit menyamping normal dengan noise kedalaman tipis (beda Z 0.02) tetap KlikKiri
    mesinSamping = buatMesinSudahMenunjuk(KONFIG_DRAG_360)
    mesinSamping.evaluasi(_buatDataZ(0.80, 0.80, JARI_TUNJUK, 50), (200, 200), 50)
    assert mesinSamping.evaluasi(_buatDataZ(0.15, 0.80, JARI_TUNJUK, 80, z4=0.0, z8=-0.02), (200, 200), 80).status == StatusGestur.SIAP_CUBIT
    assert mesinSamping.evaluasi(_buatDataZ(0.15, 0.80, JARI_TUNJUK, 110, z4=0.0, z8=-0.02), (200, 200), 110).status == StatusGestur.CUBIT_KIRI_TAHAN
    assert mesinSamping.evaluasi(_buatDataZ(0.35, 0.80, JARI_TUNJUK, 140), (200, 200), 140).daftarPerintah == [KlikKiri()]


def test_mengepal_tidak_pernah_klik_atau_drag_dan_mengepal_saat_drag_langsung_diam():
    def _landmarkKepalDasar() -> list[tuple[float, float, float]]:
        lm = [(0.50, 0.80, 0.0)] * 21
        lm[0] = (0.50, 0.80, 0.0)
        lm[1] = (0.42, 0.72, 0.0)
        lm[2] = (0.39, 0.65, 0.0)
        lm[3] = (0.41, 0.58, 0.0)
        lm[4] = (0.42, 0.52, -0.02)
        lm[5] = (0.44, 0.58, 0.0)
        lm[6] = (0.44, 0.48, -0.005)
        lm[7] = (0.44, 0.55, -0.015)
        lm[8] = (0.44, 0.60, -0.025)
        lm[9] = (0.50, 0.56, 0.0)
        lm[10] = (0.50, 0.43, 0.0)
        lm[11] = (0.50, 0.52, 0.0)
        lm[12] = (0.50, 0.59, -0.004)
        lm[13] = (0.56, 0.58, 0.0)
        lm[14] = (0.56, 0.46, 0.0)
        lm[15] = (0.56, 0.54, 0.0)
        lm[16] = (0.56, 0.61, 0.0)
        lm[17] = (0.62, 0.61, 0.0)
        lm[18] = (0.62, 0.50, 0.0)
        lm[19] = (0.62, 0.57, 0.0)
        lm[20] = (0.62, 0.64, 0.0)
        return lm

    mesin = MesinGestur(KONFIG_DRAG_360)
    lmKepal = _landmarkKepalDasar()
    # tahan posisi mengepal lama (> 500 ms) -> tetap DIAM dan tidak pernah masuk SIAP_CUBIT / KlikKiri / DRAG
    for waktuMs in (100, 140, 220, 500, 700):
        dataKepal = ekstrakDataTangan(lmKepal, waktuMs=waktuMs)
        assert dataKepal is not None
        hasil = mesin.evaluasi(dataKepal, (400, 400), waktuMs)
        assert hasil.status == StatusGestur.DIAM
        assert hasil.daftarPerintah == []

    # masuk DRAG dengan cubit valid, lalu tangan diubah mengepal -> langsung LepasDrag dan menjadi DIAM
    lmCubit = _landmarkKepalDasar()
    lmCubit[3] = (0.37, 0.54, 0.0)
    lmCubit[4] = (0.35, 0.50, 0.0)
    lmCubit[6] = (0.43, 0.44, 0.0)
    lmCubit[7] = (0.40, 0.46, 0.0)
    lmCubit[8] = (0.37, 0.49, 0.0)

    siapkanTunjuk(mesin, 765)
    for waktuMs in (770, 800, 830):
        dataCubit = ekstrakDataTangan(lmCubit, waktuMs=waktuMs)
        assert dataCubit is not None
        mesin.evaluasi(dataCubit, (400, 400), waktuMs)
    hasilDrag = mesin.evaluasi(ekstrakDataTangan(lmCubit, waktuMs=1200), (420, 410), 1200)
    assert hasilDrag.status == StatusGestur.DRAG
    assert hasilDrag.daftarPerintah == [MulaiDrag()]

    assert mesin.evaluasi(ekstrakDataTangan(lmKepal, waktuMs=1220), (430, 420), 1220).daftarPerintah == []
    hasilKepalSaatDrag = mesin.evaluasi(
        ekstrakDataTangan(lmKepal, waktuMs=1320),
        (430, 420),
        1320,
    )
    assert hasilKepalSaatDrag.status == StatusGestur.DIAM
    assert hasilKepalSaatDrag.daftarPerintah == [LepasDrag()]

    # menunjuk lagi lalu cubit cepat setelah mengepal -> KlikKiri tetap akurat
    siapkanTunjuk(mesin, 1400)
    lmBuka = _landmarkKepalDasar()
    lmBuka[3] = (0.31, 0.58, 0.0)
    lmBuka[4] = (0.26, 0.52, 0.0)
    lmBuka[7] = (0.44, 0.35, 0.0)
    lmBuka[8] = (0.44, 0.25, 0.0)
    assert mesin.evaluasi(ekstrakDataTangan(lmCubit, waktuMs=1410), (430, 420), 1410).status == StatusGestur.SIAP_CUBIT
    assert mesin.evaluasi(ekstrakDataTangan(lmCubit, waktuMs=1440), (430, 420), 1440).status == StatusGestur.CUBIT_KIRI_TAHAN
    hasilKlik = mesin.evaluasi(ekstrakDataTangan(lmBuka, waktuMs=1480), (430, 420), 1480)
    assert hasilKlik.status == StatusGestur.GERAK
    assert hasilKlik.daftarPerintah == [KlikKiri()]
