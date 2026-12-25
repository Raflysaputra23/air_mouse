from pathlib import Path
from types import SimpleNamespace

import pytest

from air_mouse.config import ConfigAplikasi
from air_mouse.evaluasi_rekaman import evaluasiRekaman, formatLaporan
from air_mouse.perekam_gestur import (
    DAFTAR_SESI,
    PAKET_SESI,
    FaseRekam,
    PerekamSesi,
    SesiRekam,
    muatRekaman,
    simpanRekaman,
)
from test_kamera_dan_pelacak import _buatLandmarkTangan


def _tangan(cubit: bool = False) -> list[tuple[float, float, float]]:
    titik = list(_buatLandmarkTangan(telunjukLurus=True))
    if cubit:
        # ujung jempol dan telunjuk bertemu di depan telapak
        titik[3] = (0.37, 0.54, 0.0)
        titik[4] = (0.35, 0.50, 0.0)
        titik[6] = (0.43, 0.44, 0.0)
        titik[7] = (0.40, 0.46, 0.0)
        titik[8] = (0.37, 0.49, 0.0)
    return titik


def _frame(label: str, waktuMs: int, titik: list | None) -> dict:
    return {
        "label": label,
        "waktuMs": waktuMs,
        "rasioAspek": 1.0,
        "tangan": [] if titik is None else [{"titik": titik, "sisi": "Right"}],
    }


def _hasilMentah(titik: list | None):
    if titik is None:
        return SimpleNamespace(hand_landmarks=[], handedness=[])
    return SimpleNamespace(
        hand_landmarks=[[SimpleNamespace(x=x, y=y, z=z) for x, y, z in titik]],
        handedness=[[SimpleNamespace(category_name="Right")]],
    )


def _rekamanKlik(label: str, jumlah: int) -> list[dict]:
    daftar = []
    waktuMs = 0
    for _ in range(jumlah):
        for cubit, frame in ((False, 25), (True, 5)):
            for _ in range(frame):
                daftar.append(_frame(label, waktuMs, _tangan(cubit)))
                waktuMs += 33
    daftar.extend(_frame(label, waktuMs + i * 33, _tangan()) for i in range(5))
    return daftar


def test_perekam_hanya_menyimpan_frame_pada_fase_rekam():
    sesi = SesiRekam("tunjuk_diam", "Menunjuk", "Tahan", durasiMs=100)
    perekam = PerekamSesi((sesi,), durasiHitungMundurMs=100)

    perekam.majukan(0, None, _hasilMentah(_tangan()), 4 / 3)
    assert perekam.fase == FaseRekam.TUNGGU
    perekam.majukan(10, "mulai", _hasilMentah(_tangan()), 4 / 3)
    assert perekam.fase == FaseRekam.HITUNG_MUNDUR
    perekam.majukan(110, None, _hasilMentah(_tangan()), 4 / 3)
    assert perekam.fase == FaseRekam.REKAM
    perekam.majukan(150, None, _hasilMentah(None), 4 / 3)
    perekam.majukan(211, None, _hasilMentah(_tangan()), 4 / 3)
    assert perekam.fase == FaseRekam.SELESAI

    frame = perekam.semuaFrame()
    assert [item["waktuMs"] for item in frame] == [110, 150]
    assert frame[0]["label"] == "tunjuk_diam"
    assert frame[0]["tangan"][0]["sisi"] == "Right"
    assert len(frame[0]["tangan"][0]["titik"]) == 21
    assert frame[1]["tangan"] == []


def test_perekam_ulangi_sesi_mengganti_hasil_sebelumnya():
    daftar = (
        SesiRekam("a", "A", "A", durasiMs=50),
        SesiRekam("b", "B", "B", durasiMs=50),
    )
    perekam = PerekamSesi(daftar, durasiHitungMundurMs=0)
    kosong = _hasilMentah(None)
    perekam.majukan(0, "mulai", kosong, 1.0)
    perekam.majukan(10, None, kosong, 1.0)
    perekam.majukan(70, None, kosong, 1.0)
    assert perekam.sesiAktif is daftar[1]

    perekam.majukan(80, "ulangi", kosong, 1.0)
    assert perekam.sesiAktif is daftar[0]
    assert perekam.semuaFrame() == []


def test_perekam_menyimpan_koordinat_dunia_bila_tersedia():
    perekam = PerekamSesi((SesiRekam("a", "A", "A", durasiMs=100),), durasiHitungMundurMs=0)
    mentah = _hasilMentah(_tangan())
    mentah.hand_world_landmarks = [[SimpleNamespace(x=0.01, y=0.02, z=0.03)] * 21]
    perekam.majukan(0, "mulai", mentah, 1.0)
    perekam.majukan(10, None, mentah, 1.0)
    assert perekam.semuaFrame()[0]["tangan"][0]["dunia"][20] == [0.01, 0.02, 0.03]


@pytest.mark.parametrize("namaPaket", ["kamera", "taskbar"])
def test_paket_khusus_punya_label_unik_dan_harapan_sesuai_aba(namaPaket):
    semua = [sesi for paket in PAKET_SESI.values() for sesi in paket]
    assert len({sesi.label for sesi in semua}) == len(semua)
    for sesi in PAKET_SESI[namaPaket]:
        hasil = evaluasiRekaman([_frame(sesi.label, 0, None), _frame(sesi.label, 33, None)], ConfigAplikasi())
        # sesi berulang tanpa tangan wajib dihitung terlewat, sesi tanpa aba tidak
        assert (hasil[sesi.label].terlewat > 0) is (sesi.jumlahAba > 0 or sesi.label.startswith("scroll"))


def test_simpan_dan_muat_rekaman_utuh(tmp_path: Path):
    daftar = [_frame("a", 0, _tangan()), _frame("a", 33, None)]
    berkas = tmp_path / "rekaman" / "uji.jsonl"
    simpanRekaman(berkas, daftar)
    hasil = muatRekaman(berkas)
    assert [item["waktuMs"] for item in hasil] == [0, 33]
    assert hasil[0]["tangan"][0]["titik"][8] == pytest.approx([0.44, 0.25, 0.0])


def test_muat_rekaman_rusak_memberi_pesan_jelas(tmp_path: Path):
    berkas = tmp_path / "rusak.jsonl"
    berkas.write_text("bukan json\n", encoding="utf-8")
    with pytest.raises(ValueError, match="baris 1"):
        muatRekaman(berkas)


def test_evaluasi_menghitung_klik_benar_salah_dan_terlewat():
    benar = evaluasiRekaman(_rekamanKlik("klik_kiri", 10), ConfigAplikasi())["klik_kiri"]
    assert benar.aksi["klik"] == 10
    assert benar.salah == 0
    assert benar.terlewat == 0

    kurang = evaluasiRekaman(_rekamanKlik("klik_kiri", 7), ConfigAplikasi())["klik_kiri"]
    assert kurang.terlewat == 3

    palsu = evaluasiRekaman(_rekamanKlik("santai", 2), ConfigAplikasi())["santai"]
    assert palsu.salah == 2


def test_evaluasi_mengukur_tangan_hilang_dan_fps():
    rekaman = [_frame("tunjuk_diam", i * 40, _tangan() if i % 4 else None) for i in range(100)]
    hasil = evaluasiRekaman(rekaman, ConfigAplikasi())["tunjuk_diam"]
    assert hasil.persenTanpaTangan == pytest.approx(25.0)
    assert hasil.fps == pytest.approx(25.0)
    assert "tunjuk_diam" in formatLaporan({"tunjuk_diam": hasil})


def test_getaran_tidak_menghitung_geseran_pelan_tangan():
    rekaman = []
    for i in range(120):
        titik = [(x + i * 0.0003, y, z) for x, y, z in _tangan()]
        rekaman.append(_frame("tunjuk_diam", i * 33, titik))
    hasil = evaluasiRekaman(rekaman, ConfigAplikasi())["tunjuk_diam"]
    assert hasil.getaranPx < 10.0


def test_semua_sesi_punya_label_unik():
    label = [sesi.label for sesi in DAFTAR_SESI]
    assert len(label) == len(set(label)) == 11
