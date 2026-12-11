"""UTCI station layer build (``scripts/heat_utci_board.py``); ``open_field_utci`` is faked."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "worker"))

import heat_utci_board as hub  # noqa: E402
from climaterisk_worker import heat_utci as hu  # noqa: E402

CFG = json.loads((REPO / "assets/libraries/physical_risk_config.json").read_text("utf-8"))[
    "heat_utci"
]
SSPS = list(CFG["future"]["caches"])
STATIONS = pd.DataFrame({"stnId": [108], "name": ["서울"], "lat": [37.57], "lon": [126.97]})


def row(
    stn: int, present: float | None, fut: float | None, years: int = 20, status: str = "HAZARD_ONLY"
) -> dict[str, Any]:
    return {
        "station_id": stn,
        "station_name": "x",
        "utci_days_ge38": present,
        "utci_days_ge38_future": fut,
        "n_valid_years": years,
        "radiation_station_id": stn,
        "status": status,
        "reason": None,
    }


@pytest.fixture
def kma(tmp_path: Path) -> Path:
    (tmp_path / "asos_meta").mkdir()
    (tmp_path / "asos_hourly" / "108").mkdir(parents=True)
    (tmp_path / "asos_hourly" / "999").mkdir(parents=True)
    (tmp_path / CFG["station_table"]).write_text(
        "stnId,start,end,name,lat,lon\n"
        "108,1990-01-01,,서울,37.57,126.97\n"
        "119,1990-01-01,,수원,37.27,126.98\n"
        "999,1990-01-01,2015-01-01,폐지,36.0,128.0\n",
        encoding="utf-8",
    )
    return tmp_path


def test_layer_keys_follow_config() -> None:
    keys = hub.layer_keys(CFG)
    assert [k["key"] for k in keys] == [
        "obs_2000_2019",
        "ssp245_2051_2060",
        "ssp585_2051_2060",
        "ssp245_change",
        "ssp585_change",
    ]
    assert [k["quantity"] for k in keys] == ["utci_days_per_year"] * 3 + ["change_days"] * 2
    assert all(k["units"] == "일/년" for k in keys)
    assert all(k["scale"] == "difference" for k in keys[3:])
    assert keys[0]["label"] == "UTCI ≥38 °C 일수 · 관측 2000–2019 (5–9월)"
    assert keys[4]["label"] == "UTCI ≥38 °C 일수 변화 · SSP5-8.5 2051–2060 − 관측"


def test_station_table_needs_a_folder_and_a_location_in_force(kma: Path) -> None:
    assert hub.station_table(CFG, root=kma)["stnId"].tolist() == [108]


def test_values_and_change() -> None:
    pts = hub.assemble_points(
        STATIONS,
        {"ssp245": [row(108, 12.0, fut=20.5)], "ssp585": [row(108, 12.0, fut=31.0)]},
        CFG,
    )
    assert pts[0]["values"] == {
        "obs_2000_2019": 12.0,
        "ssp245_2051_2060": 20.5,
        "ssp585_2051_2060": 31.0,
        "ssp245_change": 8.5,
        "ssp585_change": 19.0,
    }
    assert pts[0]["id"] == 108 and pts[0]["n_valid_years"] == 20


def test_missing_future_gets_a_key_level_reason() -> None:
    pts = hub.assemble_points(
        STATIONS,
        {"ssp245": [row(108, 12.0, fut=None)], "ssp585": [row(108, 12.0, fut=31.0)]},
        CFG,
    )
    p = pts[0]
    assert p["reason"] is None and p["values"]["obs_2000_2019"] == 12.0
    assert p["values"]["ssp245_2051_2060"] is None and p["values"]["ssp245_change"] is None
    assert p["key_reasons"] == {
        "ssp245_2051_2060": "미래 값 없음: 미래 격자 변화량 없음",
        "ssp245_change": "변화량 없음: 미래 값 없음",
    }
    # every null key of a valid station has a reason; a fully valued station has none
    assert {k for k, v in p["values"].items() if v is None} == set(p["key_reasons"])
    ok = hub.assemble_points(
        STATIONS, {"ssp245": [row(108, 12.0, fut=20.5)], "ssp585": [row(108, 12.0, fut=31.0)]}, CFG
    )[0]
    assert ok["key_reasons"] == {}


def test_station_with_foreign_row_is_null() -> None:
    p = hub.assemble_points(
        STATIONS,
        {"ssp245": [row(119, 12.0, fut=20.0)], "ssp585": [row(119, 12.0, fut=25.0)]},
        CFG,
    )[0]
    assert p["id"] == 108 and set(p["values"].values()) == {None}
    assert "119" in p["reason"]
    assert p["n_valid_years"] is None and p["radiation_station_id"] is None


def test_short_record_and_no_data_are_null_not_zero() -> None:
    p = hub.assemble_points(STATIONS, {s: [row(108, 0.0, fut=0.0, years=14)] for s in SSPS}, CFG)[0]
    assert set(p["values"].values()) == {None}
    q = hub.assemble_points(STATIONS, {s: [row(108, 0.0, fut=0.0)] for s in SSPS}, CFG)[0]
    assert q["values"]["obs_2000_2019"] == 0.0 and q["values"]["ssp245_change"] == 0.0
    n = hub.assemble_points(
        STATIONS,
        {
            s: [{**row(108, None, None, status="NO_HAZARD_DATA"), "reason": "off grid"}]
            for s in SSPS
        },
        CFG,
    )[0]
    assert set(n["values"].values()) == {None} and n["reason"] == "off grid"


def test_present_must_agree_between_runs() -> None:
    with pytest.raises(ValueError, match="present UTCI differs"):
        hub.assemble_points(
            STATIONS,
            {"ssp245": [row(108, 12.0, fut=20.0)], "ssp585": [row(108, 12.5, fut=25.0)]},
            CFG,
        )


def test_run_writes_points_layer(tmp_path: Path, kma: Path, monkeypatch: Any) -> None:
    def fake(
        points: Any, cfg: dict[str, Any], root: Any = None, future: str | None = None
    ) -> dict[str, Any]:
        fut = {"ssp245": 20.0, "ssp585": 25.0}[future or "ssp245"]
        return {
            "per_asset": [row(108, 12.0, fut=fut) for _ in points],
            "sub_check": {"warn": False, "station_c2": [{"station_id": 108}], "agree": "2/2"},
            "record": {"hazard_data_version": "v", "assumptions": ["A1"], "ground_fit": {}},
        }

    monkeypatch.setattr(hu, "open_field_utci", fake)
    meta = hub.run(out_dir=tmp_path / "board", root=kma)
    out = tmp_path / "board/heat_utci_stations_kor.board.json"
    data = json.loads(out.read_text("utf-8"))
    assert data["pieces"] == [] and len(data["points"]) == meta["n_stations"] == 1
    assert meta["layer_kind"] == "points" and meta["method_id"] == "hw.open_field_utci"
    assert meta["risk_caveat"] == CFG["risk_caveat"]
    assert meta["default_key"] == "obs_2000_2019" and meta["peril"] == "heatwave"
    assert meta["n_with_value"]["ssp585_change"] == 1
    assert "station_c2" not in meta["check"]
    assert set(meta["record"]) == {"hazard_data_version", "assumptions"}
    meta_file = tmp_path / "board/heat_utci_stations_kor.meta.json"
    assert json.loads(meta_file.read_text("utf-8")) == meta
    assert "NaN" not in out.read_text("utf-8")
