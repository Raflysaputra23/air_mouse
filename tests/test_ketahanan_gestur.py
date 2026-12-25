from dataclasses import replace
import math
import random

import pytest

from air_mouse.config import ConfigAplikasi
from air_mouse.mesin_gestur import (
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
from test_kamera_dan_pelacak import _buatLandmarkTangan
from test_mesin_gestur import (
    JARI_MENGGENGGAM,
    JARI_SCROLL,
    JARI_TELAPAK_TERBUKA,
    JARI_TUNJUK,
    buatDataTangan,
)

JARI_SANTAI = StatusJari(
    telunjukLurus=False,
    tengahLurus=False,
    manisLurus=False,
    kelingkingLurus=False,
)
FRAME_MS = 33


class _Pemutar:
    # putar urutan frame 30 FPS ke mesin gestur asli
    def __init__(self) -> None:
        self.mesin = MesinGestur(ConfigAplikasi())
        self.waktuMs = 1000
        self.perintah: list[object] = []
        self.status: list[StatusGestur] = []

    def putar(self, data, jumlah: int = 1, posisi: tuple[int, int] = (400, 400)) -> None:
        for _ in range(jumlah):
            hasil = self.mesin.evaluasi(data, None if data is None else posisi, self.waktuMs)
            self.perintah.extend(hasil.daftarPerintah)
            self.status.append(hasil.status)
            self.waktuMs += FRAME_MS

    def jumlahAksi(self, jenis: type) -> int:
        return sum(isinstance(perintah, jenis) for perintah in self.perintah)


def _tunjuk():
    return buatDataTangan(0.80, 0.80, JARI_TUNJUK)


def _cubit(rasio: float = 0.15, statusJari: StatusJari = JARI_TUNJUK):
    return buatDataTangan(rasio, 0.80, statusJari)


def _pemutarSudahMenunjuk() -> _Pemutar:
    pemutar = _Pemutar()
    pemutar.putar(_tunjuk(), 4)
    return pemutar


# --- temuan 1: cubit wajib diawali posisi menunjuk ---


@pytest.mark.parametrize("statusJari", [JARI_SANTAI, JARI_TUNJUK])
def test_tangan_masuk_frame_dalam_keadaan_mencubit_tidak_klik_atau_drag(statusJari):
    pemutar = _Pemutar()
    pemutar.putar(None, 2)
    pemutar.putar(_cubit(statusJari=statusJari), 20)
    pemutar.putar(buatDataTangan(0.60, 0.80, JARI_SANTAI), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 0
    assert pemutar.jumlahAksi(MulaiDrag) == 0


def test_syarat_menunjuk_kedaluwarsa_saat_tangan_lama_santai():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.60, 0.80, JARI_SANTAI), 20)
    pemutar.putar(_cubit(statusJari=JARI_SANTAI), 4)
    pemutar.putar(buatDataTangan(0.60, 0.80, JARI_SANTAI), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 0


def test_cubit_setelah_menunjuk_tetap_klik_walau_telunjuk_menekuk():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(statusJari=JARI_SANTAI), 4)
    pemutar.putar(_tunjuk(), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 1


def test_double_click_tidak_perlu_menunjuk_ulang():
    pemutar = _pemutarSudahMenunjuk()
    for _ in range(2):
        pemutar.putar(_cubit(statusJari=JARI_SANTAI), 3)
        pemutar.putar(buatDataTangan(0.60, 0.80, JARI_SANTAI), 3)
    assert pemutar.jumlahAksi(KlikKiri) == 2


# --- temuan 2: satu frame noise bukan klik ---


def test_noise_satu_frame_di_zona_siap_cubit_tidak_klik():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(0.285), 3)
    pemutar.putar(_cubit(0.22), 1)
    pemutar.putar(_cubit(0.29), 1)
    pemutar.putar(_tunjuk(), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 0


def test_cubit_goyang_tipis_di_ambang_lepas_hanya_satu_klik():
    pemutar = _pemutarSudahMenunjuk()
    for rasio in (0.15, 0.15, 0.15, 0.29, 0.15, 0.15, 0.29, 0.15):
        pemutar.putar(_cubit(rasio), 1)
    pemutar.putar(_tunjuk(), 3)
    assert pemutar.jumlahAksi(KlikKiri) == 1


def test_cubit_terbuka_tipis_tapi_bertahan_tetap_klik():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(0.15), 3)
    pemutar.putar(_cubit(0.30), 3)
    assert pemutar.jumlahAksi(KlikKiri) == 1


# --- temuan 3: kedipan deteksi tidak memutus klik atau drag ---


@pytest.mark.parametrize("gangguan", [None, buatDataTangan(0.15, 0.80, JARI_MENGGENGGAM)])
@pytest.mark.parametrize("jumlahFrame", [1, 2])
def test_kedipan_deteksi_tidak_memutus_drag(gangguan, jumlahFrame):
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 18)
    assert pemutar.jumlahAksi(MulaiDrag) == 1
    pemutar.perintah.clear()
    pemutar.putar(gangguan, jumlahFrame)
    # kursor wajib diam selama deteksi belum pasti
    assert pemutar.perintah == []
    pemutar.putar(_cubit(), 3)
    assert pemutar.jumlahAksi(LepasDrag) == 0
    assert pemutar.status[-1] == StatusGestur.DRAG


def test_postur_cubit_salah_baca_satu_frame_tidak_memutus_drag():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 18)
    pemutar.putar(buatDataTangan(0.15, 0.80, JARI_SANTAI, telunjukTerlipatDalamTelapak=True), 1)
    pemutar.putar(_cubit(), 2)
    assert pemutar.jumlahAksi(LepasDrag) == 0


@pytest.mark.parametrize("gangguan", [None, buatDataTangan(0.15, 0.80, JARI_MENGGENGGAM)])
def test_kedipan_deteksi_tidak_menghilangkan_klik(gangguan):
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 3)
    pemutar.putar(gangguan, 1)
    pemutar.putar(_tunjuk(), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 1


@pytest.mark.parametrize("gangguan", [None, buatDataTangan(0.15, 0.80, JARI_MENGGENGGAM)])
def test_tangan_hilang_atau_mengepal_lama_wajib_melepas_drag(gangguan):
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 18)
    pemutar.putar(gangguan, 5)
    assert pemutar.jumlahAksi(LepasDrag) == 1
    assert pemutar.status[-1] in (StatusGestur.DIAM, StatusGestur.TIDAK_ADA_TANGAN)


def test_drag_baru_tidak_dimulai_saat_deteksi_terganggu():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 12)
    assert pemutar.jumlahAksi(MulaiDrag) == 0
    pemutar.putar(None, 5)
    assert pemutar.jumlahAksi(MulaiDrag) == 0
    assert pemutar.jumlahAksi(KlikKiri) == 0


def test_f8_saat_kedipan_drag_tetap_melepas_seketika():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 18)
    pemutar.putar(None, 1)
    assert pemutar.mesin.togglePauseManual(pemutar.waktuMs) == [LepasDrag()]


# --- temuan 4: scroll perlu postur yang bertahan ---


def test_satu_frame_salah_baca_dua_jari_tidak_masuk_scroll():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.perintah.clear()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 1)
    assert pemutar.status[-1] == StatusGestur.GERAK
    assert pemutar.perintah == []
    pemutar.putar(_tunjuk(), 1)
    assert StatusGestur.SCROLL not in pemutar.status


def test_dua_jari_bertahan_masuk_scroll():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 3)
    assert pemutar.status[-1] == StatusGestur.SCROLL


# --- temuan 5: histeresis status jari ---


def test_status_jari_di_ambang_tidak_bolak_balik():
    acak = random.Random(1)
    sudut = math.radians(40)
    sebelumnya = None
    jumlahPindah = 0
    for _ in range(500):
        landmark = list(_buatLandmarkTangan(telunjukLurus=True))
        landmark[10] = (0.5, 0.43, 0.0)
        landmark[11] = (0.5 + 0.09 * math.sin(sudut), 0.43 - 0.09 * math.cos(sudut), 0.0)
        landmark[12] = (0.5 + 0.17 * math.sin(sudut), 0.43 - 0.17 * math.cos(sudut), 0.0)
        noisy = [(x + acak.gauss(0, 0.006), y + acak.gauss(0, 0.006), z) for x, y, z in landmark]
        data = ekstrakDataTangan(noisy, 0, 4 / 3, statusSebelumnya=sebelumnya)
        assert data is not None
        if sebelumnya is not None and sebelumnya.tengahLurus != data.statusJari.tengahLurus:
            jumlahPindah += 1
        sebelumnya = data.statusJari
    # tanpa histeresis urutan yang sama berpindah lebih dari 200 kali
    assert jumlahPindah <= 20


# --- temuan 6: kursor ditahan setelah scroll ---


def test_kursor_ditahan_sesaat_setelah_keluar_scroll_lalu_bergerak_lagi():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 5)
    pemutar.perintah.clear()
    pemutar.putar(_tunjuk(), 3, posisi=(700, 700))
    assert pemutar.jumlahAksi(PindahKursor) == 0
    pemutar.putar(_tunjuk(), 4, posisi=(700, 700))
    assert PindahKursor(700, 700) in pemutar.perintah


# --- temuan dari rekaman tangan asli ---


def _cubitKanan(tengahTerbuka: bool = True):
    return buatDataTangan(0.80, 0.08, JARI_TUNJUK, tengahTerbukaUntukCubit=tengahTerbuka)


def test_jempol_menempel_jari_tengah_terlipat_saat_menunjuk_bukan_klik_kanan():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubitKanan(), 10)
    assert pemutar.jumlahAksi(KlikKanan) == 0
    assert pemutar.status[-1] == StatusGestur.GERAK


def test_klik_kanan_setelah_dua_jari_tahan_kedipan_lipatan_jari_tengah():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 5)
    for terbuka in (False, True, False, False, True):
        pemutar.putar(_cubitKanan(terbuka), 1)
    assert pemutar.jumlahAksi(KlikKanan) == 1


def test_jari_tengah_terbaca_lurus_sambil_jempol_menempel_bukan_syarat_klik_kanan():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.12, JARI_SCROLL), 3)
    pemutar.putar(_cubitKanan(), 10)
    assert pemutar.jumlahAksi(KlikKanan) == 0


def test_syarat_dua_jari_klik_kanan_kedaluwarsa():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 5)
    pemutar.putar(_tunjuk(), 100)
    pemutar.putar(_cubitKanan(), 10)
    assert pemutar.jumlahAksi(KlikKanan) == 0


def test_cubit_dengan_semua_jari_terbuka_bukan_klik_kiri():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(statusJari=JARI_TELAPAK_TERBUKA), 4)
    pemutar.putar(buatDataTangan(0.60, 0.80, JARI_TELAPAK_TERBUKA), 3)
    assert pemutar.jumlahAksi(KlikKiri) == 0


@pytest.mark.parametrize("rasioJempolTengah, adaScroll", [(0.42, False), (0.80, True)])
def test_scroll_ditahan_saat_jempol_bersiap_klik_kanan(rasioJempolTengah, adaScroll):
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, rasioJempolTengah, JARI_SCROLL, yScroll=0.50), 4)
    pemutar.putar(buatDataTangan(0.80, rasioJempolTengah, JARI_SCROLL, yScroll=0.62), 10)
    assert pemutar.status[-1] == StatusGestur.SCROLL
    assert (pemutar.jumlahAksi(ScrollVertikal) > 0) is adaScroll


# --- temuan dari rekaman tangan condong ke kamera ---


def test_kedipan_kepal_saat_telunjuk_menekuk_tidak_membatalkan_cubit():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.40, 0.80, JARI_MENGGENGGAM), 1)
    pemutar.putar(_cubit(statusJari=JARI_SANTAI), 4)
    pemutar.putar(buatDataTangan(0.60, 0.80, JARI_SANTAI), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 1


def test_kepalan_yang_bertahan_tetap_menghapus_izin_klik():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.15, 0.80, JARI_MENGGENGGAM), 6)
    pemutar.putar(_cubit(statusJari=JARI_SANTAI), 4)
    pemutar.putar(buatDataTangan(0.60, 0.80, JARI_SANTAI), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 0


def test_telapak_terbuka_yang_bertahan_menghapus_izin_klik():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_TELAPAK_TERBUKA), 5)
    pemutar.putar(_cubit(statusJari=JARI_SANTAI), 4)
    pemutar.putar(buatDataTangan(0.60, 0.80, JARI_SANTAI), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 0


def test_double_click_tetap_terbaca_saat_tangan_bergeser_wajar():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 3)
    pemutar.putar(_tunjuk(), 5)
    pemutar.perintah.clear()
    pemutar.putar(_tunjuk(), 2, posisi=(460, 440))
    pemutar.putar(_cubit(), 3, posisi=(460, 440))
    assert PindahKursor(400, 400) in pemutar.perintah


def _landmarkCubitMenekuk(ujungTelunjuk: tuple[float, float]) -> list[tuple[float, float, float]]:
    # jari tengah sampai kelingking terlipat rapat, telunjuk menekuk menuju jempol
    titik = list(_buatLandmarkTangan())
    titik[6] = (0.40, 0.47, 0.0)
    titik[7] = (0.38, 0.52, 0.0)
    titik[8] = (*ujungTelunjuk, 0.0)
    titik[3] = (0.38, 0.60, 0.0)
    titik[4] = (ujungTelunjuk[0] - 0.01, ujungTelunjuk[1] + 0.015, 0.0)
    return titik


# satu frame asli double click condong ke kamera yang dulu terbaca kepal
_CUBIT_ASLI_MIRIP_KEPAL = [
    (0.767, 0.807, 0.0), (0.716, 0.786, -0.029), (0.666, 0.726, -0.047), (0.647, 0.659, -0.065),
    (0.651, 0.602, -0.077), (0.673, 0.597, -0.008), (0.651, 0.565, -0.046), (0.641, 0.57, -0.06),
    (0.644, 0.589, -0.062), (0.715, 0.574, -0.01), (0.693, 0.591, -0.045), (0.697, 0.669, -0.04),
    (0.707, 0.665, -0.026), (0.76, 0.576, -0.02), (0.74, 0.618, -0.056), (0.738, 0.686, -0.039),
    (0.746, 0.678, -0.017), (0.803, 0.593, -0.034), (0.781, 0.631, -0.056), (0.774, 0.683, -0.045),
    (0.781, 0.68, -0.031),
]


def test_cubit_dengan_telunjuk_menekuk_tidak_terbaca_kepal():
    data = ekstrakDataTangan(_CUBIT_ASLI_MIRIP_KEPAL, 0, 4 / 3)
    assert data is not None
    assert data.statusJari.menggenggam is False


def test_kepalan_dengan_jempol_menempel_telunjuk_tetap_terbaca_kepal():
    data = ekstrakDataTangan(_landmarkCubitMenekuk((0.45, 0.60)), 0, 4 / 3)
    assert data is not None
    assert data.statusJari.menggenggam is True


def test_dua_cubitan_cepat_yang_tidak_terbuka_penuh_menjadi_dua_klik():
    pemutar = _pemutarSudahMenunjuk()
    for rasio in (0.10, 0.04, 0.05, 0.05, 0.16, 0.24, 0.29, 0.29, 0.20, 0.02, 0.02, 0.03, 0.05, 0.05):
        pemutar.putar(_cubit(rasio), 1)
    pemutar.putar(_tunjuk(), 3)
    assert pemutar.jumlahAksi(KlikKiri) == 2
    assert pemutar.jumlahAksi(MulaiDrag) == 0


def test_cubitan_kendur_sebentar_tetap_satu_drag():
    pemutar = _pemutarSudahMenunjuk()
    for rasio in (0.10, 0.02, 0.02, 0.10, 0.22, 0.10):
        pemutar.putar(_cubit(rasio), 1)
    pemutar.putar(_cubit(0.05), 15)
    assert pemutar.jumlahAksi(KlikKiri) == 0
    assert pemutar.jumlahAksi(MulaiDrag) == 1


def test_jempol_ke_jari_tengah_yang_sempat_melewati_telunjuk_tidak_klik_kiri():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 4)
    pemutar.putar(buatDataTangan(0.14, 0.35, JARI_TUNJUK), 2)
    pemutar.putar(buatDataTangan(0.12, 0.07, JARI_TUNJUK), 1)
    pemutar.putar(buatDataTangan(0.54, 0.07, JARI_TUNJUK), 4)
    assert pemutar.jumlahAksi(KlikKiri) == 0
    assert pemutar.jumlahAksi(KlikKanan) == 1


@pytest.mark.parametrize("jumlahFrame, klikKanan", [(3, 0), (9, 1)])
def test_jari_tengah_setengah_terangkat_perlu_bertahan_untuk_klik_kanan(jumlahFrame, klikKanan):
    pemutar = _pemutarSudahMenunjuk()
    data = buatDataTangan(0.80, 0.80, JARI_TUNJUK)
    titik = list(data.titikLandmark)
    # ujung jari tengah setinggi ruas tengahnya: tidak lurus, tetapi juga tidak terlipat
    jarakPip = math.dist(titik[10][:2], titik[0][:2])
    arah = [(titik[10][i] - titik[0][i]) / jarakPip for i in (0, 1)]
    titik[12] = (titik[0][0] + arah[0] * jarakPip * 1.05, titik[0][1] + arah[1] * jarakPip * 1.05, 0.0)
    setengah = replace(data, titikLandmark=tuple(titik))
    pemutar.putar(setengah, jumlahFrame)
    pemutar.putar(buatDataTangan(0.80, 0.10, JARI_TUNJUK), 5)
    assert pemutar.jumlahAksi(KlikKanan) == klikKanan


# frame asli: ujung dan ruas tengah telunjuk berimpit karena jari condong ke kamera
_CUBIT_ASLI_CONDONG = [
    (0.878, 0.677, 0.0), (0.822, 0.651, -0.026), (0.775, 0.583, -0.04), (0.762, 0.512, -0.054),
    (0.761, 0.453, -0.063), (0.785, 0.465, -0.004), (0.764, 0.432, -0.039), (0.755, 0.416, -0.053),
    (0.759, 0.421, -0.057), (0.829, 0.447, -0.007), (0.807, 0.442, -0.043), (0.811, 0.522, -0.04),
    (0.821, 0.53, -0.026), (0.876, 0.45, -0.018), (0.856, 0.473, -0.057), (0.854, 0.547, -0.041),
    (0.86, 0.547, -0.019), (0.92, 0.468, -0.032), (0.899, 0.489, -0.057), (0.891, 0.544, -0.047),
    (0.895, 0.547, -0.032),
]
_TUNJUK_ASLI_CONDONG = [
    (0.837, 0.798, 0.0), (0.797, 0.794, -0.032), (0.75, 0.776, -0.057), (0.719, 0.752, -0.079),
    (0.73, 0.734, -0.096), (0.746, 0.636, -0.029), (0.727, 0.63, -0.06), (0.722, 0.65, -0.073),
    (0.725, 0.674, -0.077), (0.785, 0.61, -0.027), (0.775, 0.678, -0.058), (0.779, 0.739, -0.057),
    (0.784, 0.743, -0.049), (0.827, 0.616, -0.032), (0.821, 0.706, -0.059), (0.818, 0.751, -0.049),
    (0.82, 0.743, -0.036), (0.866, 0.638, -0.04), (0.858, 0.716, -0.057), (0.855, 0.752, -0.054),
    (0.856, 0.746, -0.046),
]


def test_cubit_condong_ke_kamera_tetap_klik():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(ekstrakDataTangan(_CUBIT_ASLI_CONDONG, 0, 4 / 3), 4)
    pemutar.putar(_tunjuk(), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 1


def test_menunjuk_condong_ke_kamera_tidak_terbaca_kepal():
    data = ekstrakDataTangan(_TUNJUK_ASLI_CONDONG, 0, 4 / 3)
    assert data is not None
    assert data.statusJari.menggenggam is False


def test_cubitan_yang_sedang_membuka_pelan_tidak_menjadi_drag():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(0.05), 9)
    for rasio in (0.14, 0.18, 0.20, 0.22, 0.24, 0.25, 0.25, 0.29, 0.30, 0.32):
        pemutar.putar(_cubit(rasio), 1)
    pemutar.putar(_tunjuk(), 2)
    assert pemutar.jumlahAksi(MulaiDrag) == 0
    assert pemutar.jumlahAksi(KlikKiri) == 1


def test_cubitan_longgar_yang_terus_ditahan_tetap_bisa_drag():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(0.05), 3)
    pemutar.putar(_cubit(0.24), 24)
    assert pemutar.jumlahAksi(MulaiDrag) == 1


def test_menunjuk_condong_lama_tidak_menghapus_izin_klik():
    pemutar = _pemutarSudahMenunjuk()
    condong = ekstrakDataTangan(_TUNJUK_ASLI_CONDONG, 0, 4 / 3)
    assert condong.statusJari.telunjukLurus is False
    pemutar.putar(condong, 25)
    pemutar.putar(_cubit(statusJari=JARI_SANTAI), 4)
    pemutar.putar(_tunjuk(), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 1


# --- temuan dari rekaman menunjuk ke taskbar dan scroll condong ---

_TUNJUK_ASLI_KE_TASKBAR = [
    (0.863, 0.727, -0.0), (0.789, 0.741, -0.013), (0.729, 0.781, -0.038), (0.691, 0.83, -0.063),
    (0.67, 0.864, -0.088), (0.701, 0.68, -0.059), (0.674, 0.758, -0.088), (0.668, 0.812, -0.099),
    (0.673, 0.857, -0.106), (0.75, 0.682, -0.073), (0.727, 0.841, -0.102), (0.759, 0.851, -0.098),
    (0.775, 0.827, -0.097), (0.805, 0.704, -0.087), (0.787, 0.863, -0.11), (0.809, 0.845, -0.093),
    (0.817, 0.805, -0.083), (0.857, 0.733, -0.103), (0.836, 0.86, -0.125), (0.848, 0.844, -0.116),
    (0.852, 0.801, -0.109),
]
_SCROLL_ASLI_MENUNDUK = [
    (0.818, 0.768, -0.0), (0.775, 0.768, -0.039), (0.736, 0.758, -0.067), (0.729, 0.744, -0.091),
    (0.746, 0.721, -0.11), (0.712, 0.603, -0.055), (0.707, 0.678, -0.1), (0.728, 0.729, -0.13),
    (0.75, 0.744, -0.148), (0.763, 0.591, -0.057), (0.757, 0.676, -0.098), (0.759, 0.717, -0.115),
    (0.762, 0.716, -0.122), (0.813, 0.606, -0.062), (0.818, 0.7, -0.097), (0.815, 0.758, -0.089),
    (0.813, 0.77, -0.078), (0.86, 0.637, -0.073), (0.861, 0.718, -0.098), (0.854, 0.761, -0.091),
    (0.85, 0.767, -0.081),
]


def test_menunjuk_menunduk_tajam_tidak_klik_atau_drag_dan_kursor_tetap_jalan():
    pemutar = _pemutarSudahMenunjuk()
    menunduk = ekstrakDataTangan(_TUNJUK_ASLI_KE_TASKBAR, 0, 4 / 3)
    for x in range(20):
        pemutar.putar(menunduk, 1, posisi=(400 + 20 * x, 1079))
    assert PindahKursor(780, 1079) in pemutar.perintah
    pemutar.putar(_tunjuk(), 3)
    assert pemutar.jumlahAksi(KlikKiri) == 0
    assert pemutar.jumlahAksi(MulaiDrag) == 0


def test_cubitan_yang_berubah_menunduk_tajam_dibatalkan():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 3)
    pemutar.putar(ekstrakDataTangan(_TUNJUK_ASLI_KE_TASKBAR, 0, 4 / 3), 20)
    pemutar.putar(_tunjuk(), 2)
    assert pemutar.jumlahAksi(KlikKiri) == 0
    assert pemutar.jumlahAksi(MulaiDrag) == 0


def test_drag_yang_sudah_berjalan_boleh_menunduk():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(_cubit(), 18)
    pemutar.putar(ekstrakDataTangan(_TUNJUK_ASLI_KE_TASKBAR, 0, 4 / 3), 6)
    assert pemutar.jumlahAksi(LepasDrag) == 0
    assert pemutar.status[-1] == StatusGestur.DRAG


def test_scroll_dua_jari_menunduk_tetap_scroll():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL, yScroll=0.50), 4)
    pemutar.perintah.clear()
    pemutar.status.clear()
    pemutar.putar(ekstrakDataTangan(_SCROLL_ASLI_MENUNDUK, 0, 4 / 3), 15)
    assert set(pemutar.status) == {StatusGestur.SCROLL}
    assert pemutar.jumlahAksi(ScrollVertikal) > 0
    assert pemutar.jumlahAksi(KlikKanan) == 0


def test_salah_baca_singkat_tidak_memutus_scroll():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 4)
    pemutar.perintah.clear()
    pemutar.status.clear()
    for gangguan in (_tunjuk(), buatDataTangan(0.80, 0.80, JARI_MENGGENGGAM), buatDataTangan(0.80, 0.80, JARI_SANTAI)):
        pemutar.putar(gangguan, 2)
        pemutar.putar(buatDataTangan(0.80, 0.80, JARI_SCROLL), 2)
    assert set(pemutar.status) == {StatusGestur.SCROLL}
    pemutar.putar(_tunjuk(), 5)
    assert pemutar.status[-1] == StatusGestur.GERAK


def test_jari_menunduk_tanpa_dua_jari_terangkat_dulu_bukan_scroll():
    pemutar = _pemutarSudahMenunjuk()
    pemutar.putar(ekstrakDataTangan(_SCROLL_ASLI_MENUNDUK, 0, 4 / 3), 15)
    assert StatusGestur.SCROLL not in pemutar.status
