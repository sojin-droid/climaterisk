"""Layer roles (1순위 / 검증 / 참고) from the method registry (Task 8)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from climaterisk.board import roles, store
from climaterisk.physical_risk import method_registry as mr

LIB = Path(__file__).resolve().parents[1] / "assets" / "libraries"


def test_roles_from_registry() -> None:
    lm = {
        "tropical_cyclone_hist_kor": "tc.dataapi_country",
        "heat_days_kor": "hw.utci_vs_heat_days",
    }
    r = roles.layer_role
    utci = {
        "layer": "heat_utci_stations_kor",
        "peril": "heatwave",
        "method_id": "hw.open_field_utci",
    }
    assert r(utci, lm)["role_label"] == "1순위"
    assert r({"layer": "heat_days_kor", "peril": "heatwave"}, lm)["method_role"] == "check"
    assert (
        r({"layer": "river_flood_hist_kor", "peril": "river_flood"}, lm)["method_role"]
        == "reference"
    )
    change = {
        "layer": "tropical_cyclone_change_rcp45_kor",
        "peril": "tropical_cyclone",
        "base_layer": "tropical_cyclone_hist_kor",
    }
    assert r(change, lm)["method_rank"] == 1
    assert r({"layer": "wildfire_hist_kor", "peril": "wildfire"}, lm)["role_label"] == "참고"


def test_reference_has_no_rank_and_no_method() -> None:
    out = roles.layer_role({"layer": "x", "peril": "river_flood"}, {})
    assert out == {
        "method_id": None,
        "method_role": "reference",
        "method_rank": None,
        "role_label": "참고",
    }


def test_untagged_peril_is_reference_even_with_a_method_id() -> None:
    meta = {"layer": "w", "peril": "wildfire", "method_id": "hw.open_field_utci"}
    assert roles.layer_role(meta, {})["method_role"] == "reference"


def test_every_configured_method_is_in_the_registry() -> None:
    cfg = json.loads((LIB / "visual_board.json").read_text("utf-8"))["rank1"]
    ids = set(cfg["layer_methods"].values()) | {
        m["method_id"] for m in cfg["floodmap_view"]["layers"].values()
    }
    tags = mr.load_registry()["tags"].values()
    known = {m["method_id"] for t in tags for m in t["main"]} | {
        c["check_id"] for t in tags for c in t["checks"]
    }
    assert ids <= known


def test_real_config_ranks_typhoon_and_heat_days() -> None:
    cfg = json.loads((LIB / "visual_board.json").read_text("utf-8"))["rank1"]["layer_methods"]
    tc = [n for n in cfg if n.startswith("tropical_cyclone_")]
    assert len(tc) == 4
    for n in tc:
        assert (
            roles.layer_role({"layer": n, "peril": "tropical_cyclone"}, cfg)["method_role"]
            == "main"
        )
    assert (
        roles.layer_role({"layer": "heat_days_kor", "peril": "heatwave"}, cfg)["role_label"]
        == "검증"
    )


LAYER = {
    "meta": {
        "layer": "rf_test",
        "peril": "river_flood",
        "units": "m",
        "periods_kept": [100],
        "max_supported": 460,
        "record_years": 920,
        "resolution_arcsec": 150,
        "cell_km_ns": 4.6,
        "cell_km_ew": 3.7,
        "hazard_source": "t",
        "boundary_source": "t",
        "use_tier": "I",
        "use_tier_reason": "t",
    },
    "pieces": [],
}


@pytest.fixture
def board_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "rf_test.board.json").write_text(json.dumps(LAYER), encoding="utf-8")
    monkeypatch.setattr(store, "board_dir", lambda: tmp_path)
    return tmp_path


def test_list_layers_carries_roles_and_cache_is_not_mutated(
    board_dir: Path, client: TestClient
) -> None:
    metas = {m["layer"]: m for m in client.get("/api/board/layers").json()}
    assert metas["rf_test"]["role_label"] == "참고"
    assert "role_label" not in store.load_layer("rf_test")["meta"]  # served copy only
    assert "role_label" not in store.list_layers()[0]
    assert client.get("/api/board/layers/rf_test").json()["method_role"] == "reference"
    assert client.get("/api/board/layers/rf_test").json()["method_rank"] is None
