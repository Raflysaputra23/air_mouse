import pytest
from air_mouse.config import AreaAktif
from air_mouse.filter_halus import FilterSatuEuro2D, petakanKeLayar, petakanKeLayarHalus


def test_petakan_ke_layar_pojok_tengah_dan_clamping():
    area = AreaAktif(marginKiri=0.2, marginKanan=0.2, marginAtas=0.1, marginBawah=0.3)
    assert petakanKeLayar(0.2, 0.1, area, 1920, 1080) == (0, 0)
    assert petakanKeLayar(0.8, 0.7, area, 1920, 1080) == (1919, 1079)
    assert petakanKeLayar(0.5, 0.4, area, 1920, 1080) == (960, 540)
    assert petakanKeLayar(-0.5, 1.5, area, 1920, 1080) == (0, 1079)

    # pemetaan sub-piksel mempertahankan nilai float presisi sebelum filter
    xFloat, yFloat = petakanKeLayarHalus(0.35, 0.25, area, 1920, 1080)
    assert isinstance(xFloat, float) and isinstance(yFloat, float)
    assert xFloat == pytest.approx(0.25 * 1919)
    assert yFloat == pytest.approx(0.25 * 1079)
    assert petakanKeLayarHalus(-0.2, 1.4, area, 1920, 1080) == (0.0, 1079.0)


def test_one_euro_redam_getaran_kecil_tapi_responsif_gerak_cepat():
    filterKursor = FilterSatuEuro2D(minCutoff=1.2, beta=0.04, dCutoff=1.0, deadzonePx=0.0)
    x0, y0 = filterKursor.saring(500.0, 500.0, 1.0)
    assert (x0, y0) == (500.0, 500.0)
    # getaran kecil +/- 6px harus teredam signifikan
    x1, _ = filterKursor.saring(506.0, 500.0, 1.033)
    assert 500.0 < x1 < 503.0
    # lompatan cepat 400px harus mengejar jauh lebih agresif
    x2, _ = filterKursor.saring(900.0, 500.0, 1.066)
    assert (x2 - x1) > 150.0


def test_filter_deadzone_lunak_redam_getaran_diam_tapi_gerak_pelan_tetap_mulus():
    filterKursor = FilterSatuEuro2D()
    assert filterKursor.saring(500.0, 500.0, 1.0) == (500.0, 500.0)

    # getaran tangan +/- 6 px di tempat tetap diam total (0 px geser)
    waktu = 1.0
    for indeks in range(10):
        waktu += 0.033
        simpangan = 6.0 if (indeks % 2 == 0) else -6.0
        assert filterKursor.saring(500.0 + simpangan, 500.0 - simpangan, waktu) == (500.0, 500.0)

    # gerakan perlahan yang konsisten (+3 px/frame) tetap diikuti mulus tanpa loncatan
    riwayatX = [500.0]
    for langkah in range(1, 16):
        waktu += 0.033
        xBaru, _ = filterKursor.saring(500.0 + (langkah * 3.0), 500.0, waktu)
        assert xBaru >= riwayatX[-1]
        assert (xBaru - riwayatX[-1]) <= 5.0
        riwayatX.append(xBaru)
    assert riwayatX[-1] > 525.0

    # lonjakan gerak cepat (+400 px) tetap mengejar agresif tanpa terasa lambat
    xLompat, _ = filterKursor.saring(945.0, 500.0, waktu + 0.033)
    assert (xLompat - riwayatX[-1]) > 180.0


def test_one_euro_reset_dan_guard_timestamp_duplikat():
    filterKursor = FilterSatuEuro2D(minCutoff=1.2, beta=0.04, dCutoff=1.0, deadzonePx=0.0)
    filterKursor.saring(100.0, 100.0, 10.0)
    # timestamp sama atau mundur tidak boleh error atau NaN
    xDup, yDup = filterKursor.saring(120.0, 130.0, 10.0)
    assert xDup == 100.0 and yDup == 100.0
    xMundur, yMundur = filterKursor.saring(120.0, 130.0, 9.5)
    assert xMundur == 100.0 and yMundur == 100.0
    # pastikan state waktu tidak berubah akibat timestamp duplikat/mundur
    xLanjut, yLanjut = filterKursor.saring(110.0, 100.0, 10.033)
    assert 100.0 < xLanjut < 110.0 and yLanjut == 100.0
    # setelah reset, titik baru langsung dipakai tanpa tarikan posisi lama
    filterKursor.reset()
    assert filterKursor.saring(800.0, 600.0, 11.0) == (800.0, 600.0)


def test_validasi_parameter_filter_dan_dimensi_layar():
    with pytest.raises(ValueError):
        FilterSatuEuro2D(minCutoff=0.0)
    with pytest.raises(ValueError):
        FilterSatuEuro2D(dCutoff=-1.0)
    with pytest.raises(ValueError):
        FilterSatuEuro2D(beta=-0.1)
    with pytest.raises(ValueError):
        FilterSatuEuro2D(deadzonePx=-1.0)

    area = AreaAktif()
    with pytest.raises(ValueError):
        petakanKeLayar(0.5, 0.5, area, 0, 1080)
    with pytest.raises(ValueError):
        petakanKeLayar(0.5, 0.5, area, 1920, -10)
