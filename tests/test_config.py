from pathlib import Path
import json
import pytest
from air_mouse.config import AreaAktif, ConfigAplikasi, muatConfig


def test_default_config_sesuai_spec():
    cfg = muatConfig(None)
    assert cfg.lebarFrame == 640
    assert cfg.tinggiFrame == 480
    assert cfg.areaAktif == AreaAktif(0.18, 0.18, 0.08, 0.32)
    assert cfg.minCutoff == 0.55
    assert cfg.beta == 0.007
    assert cfg.deadzoneKursorPx == 3.5
    assert cfg.ambangPreCubit == 0.29
    assert cfg.ambangCubitMasuk == 0.23
    assert cfg.ambangCubitKeluar == 0.28
    assert cfg.ambangDragKeluar == 0.29
    assert cfg.ambangKlikKananMasuk == 0.25
    assert cfg.ambangKlikKananKeluar == 0.32
    assert cfg.durasiDragMs == 450
    assert cfg.durasiKonfirmasiLepasDragMs == 40
    assert cfg.durasiKonfirmasiCubitMs == 20
    assert cfg.durasiKonfirmasiKlikKananMs == 60
    assert cfg.durasiKonfirmasiTunjukMs == 60
    assert cfg.masaBerlakuTunjukMs == 500
    assert cfg.masaBerlakuDuaJariMs == 2000
    assert cfg.durasiToleransiKedipMs == 100
    assert cfg.durasiKonfirmasiScrollMs == 60
    assert cfg.jedaDoubleClickMs == 500
    assert cfg.radiusDoubleClickPx == 90
    assert cfg.durasiPauseTelapakMs == 1500
    assert cfg.cooldownPauseMs == 1000
    assert cfg.batasFrameLepasKunciTangan == 5
    assert cfg.deadzoneScroll == 0.045
    assert cfg.sensitivitasScroll == 1800.0
    assert cfg.rentangScrollPenuh == 0.16
    assert cfg.invertScroll is False
    assert cfg.tampilMiniStatus is True
    assert cfg.durasiPudarMiniStatusMs == 2500
    assert cfg.maksTangan == 1
    assert cfg.jedaMasukIdleMs == 1500
    assert cfg.intervalInferensiIdleMs == 85


def test_muat_config_override_sebagian_json(tmp_path: Path):
    fileJson = tmp_path / "config.json"
    fileJson.write_text(json.dumps({
        "invertScroll": True,
        "durasiDragMs": 300,
        "areaAktif": {"marginBawah": 0.30},
    }), encoding="utf-8")
    cfg = muatConfig(fileJson)
    assert cfg.invertScroll is True
    assert cfg.durasiDragMs == 300
    assert cfg.areaAktif.marginBawah == 0.30
    assert cfg.areaAktif.marginKiri == 0.18


def test_muat_config_alias_durasi_kepal_pause_lama(tmp_path: Path):
    fileAlias = tmp_path / "alias.json"
    fileAlias.write_text(json.dumps({"durasiKepalPauseMs": 1800}), encoding="utf-8")
    cfgAlias = muatConfig(fileAlias)
    assert cfgAlias.durasiPauseTelapakMs == 1800

    filePrioritas = tmp_path / "prioritas.json"
    filePrioritas.write_text(
        json.dumps({"durasiKepalPauseMs": 900, "durasiPauseTelapakMs": 1600}),
        encoding="utf-8",
    )
    cfgPrioritas = muatConfig(filePrioritas)
    assert cfgPrioritas.durasiPauseTelapakMs == 1600


def test_muat_config_file_tidak_ada_pakai_default(tmp_path: Path):
    cfg = muatConfig(tmp_path / "tidak_ada.json")
    assert cfg == ConfigAplikasi()


def test_validasi_config_rusak_dan_margin_tidak_valid(tmp_path: Path):
    fileRusak = tmp_path / "rusak.json"
    fileRusak.write_text("{bukan json", encoding="utf-8")
    with pytest.raises(ValueError):
        muatConfig(fileRusak)

    fileMargin = tmp_path / "margin.json"
    fileMargin.write_text(json.dumps({"areaAktif": {"marginKiri": 0.6, "marginKanan": 0.5}}), encoding="utf-8")
    with pytest.raises(ValueError):
        muatConfig(fileMargin)

    fileHisteresis = tmp_path / "histeresis.json"
    fileHisteresis.write_text(json.dumps({"ambangCubitMasuk": 0.5, "ambangCubitKeluar": 0.4}), encoding="utf-8")
    with pytest.raises(ValueError):
        muatConfig(fileHisteresis)


def test_validasi_batas_tambahan_dan_key_tak_dikenal(tmp_path: Path):
    fileKeyAsing = tmp_path / "asing.json"
    fileKeyAsing.write_text(json.dumps({
        "keyTidakDikenal": 123,
        "areaAktif": {"keyAsingArea": True, "marginKiri": 0.20},
    }), encoding="utf-8")
    cfg = muatConfig(fileKeyAsing)
    assert cfg.areaAktif.marginKiri == 0.20

    kasusError = [
        {"areaAktif": {"marginAtas": 0.5, "marginBawah": 0.5}},
        {"areaAktif": {"marginKiri": -0.1}},
        {"ambangCubitKeluar": 0.27, "ambangPreCubit": 0.26},
        {"ambangDragKeluar": 0.20},
        {"ambangKlikKananMasuk": 0.35, "ambangKlikKananKeluar": 0.32},
        {"durasiKonfirmasiLepasDragMs": -1},
        {"deadzoneKursorPx": -0.5},
        {"durasiKonfirmasiCubitMs": -1},
        {"durasiKonfirmasiKlikKananMs": -5},
        {"durasiPauseTelapakMs": -1},
        {"batasFrameLepasKunciTangan": 0},
        {"rentangScrollPenuh": 0},
        {"rentangScrollPenuh": -0.1},
        {"lebarFrame": 0},
        {"tinggiFrame": -10},
        {"lebarHud": 0},
        {"tinggiHud": -1},
        {"targetFps": 0},
        {"areaAktif": "bukan_dict"},
        {"lebarFrame": "640"},
        {"lebarFrame": True},
        {"invertScroll": "ya"},
        {"pakaiSemuaMonitor": "ya"},
        {"tampilMiniStatus": "ya"},
        {"durasiPudarMiniStatusMs": -1},
        {"maksTangan": 0},
        {"maksTangan": 3},
        {"maksTangan": True},
        {"maksTangan": "1"},
        {"jedaMasukIdleMs": -1},
        {"jedaMasukIdleMs": True},
        {"intervalInferensiIdleMs": -1},
        {"intervalInferensiIdleMs": True},
        [1, 2, 3],
    ]
    for indeks, isiJson in enumerate(kasusError):
        fileKasus = tmp_path / f"kasus_{indeks}.json"
        fileKasus.write_text(json.dumps(isiJson), encoding="utf-8")
        with pytest.raises(ValueError):
            muatConfig(fileKasus)

    fileSemuaMonitor = tmp_path / "semua_monitor.json"
    fileSemuaMonitor.write_text(json.dumps({"pakaiSemuaMonitor": True}), encoding="utf-8")
    assert ConfigAplikasi().pakaiSemuaMonitor is False
    assert muatConfig(fileSemuaMonitor).pakaiSemuaMonitor is True

    fileOpt = tmp_path / "opt.json"
    fileOpt.write_text(
        json.dumps({"maksTangan": 2, "jedaMasukIdleMs": 2000, "intervalInferensiIdleMs": 0}),
        encoding="utf-8",
    )
    cfgOpt = muatConfig(fileOpt)
    assert cfgOpt.maksTangan == 2
    assert cfgOpt.jedaMasukIdleMs == 2000
    assert cfgOpt.intervalInferensiIdleMs == 0


def test_config_example_dan_lisensi_mit():
    akarProyek = Path(__file__).resolve().parents[1]
    assert muatConfig(akarProyek / "config.example.json") == ConfigAplikasi()

    isiLisensi = (akarProyek / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in isiLisensi
    assert "M. Rafly Saputra" in isiLisensi


@pytest.mark.parametrize(
    "namaField",
    [
        "durasiKonfirmasiTunjukMs",
        "masaBerlakuTunjukMs",
        "masaBerlakuDuaJariMs",
        "durasiToleransiKedipMs",
        "durasiKonfirmasiScrollMs",
    ],
)
def test_durasi_ketahanan_gestur_tidak_boleh_negatif(namaField: str):
    with pytest.raises(ValueError):
        ConfigAplikasi(**{namaField: -1})
