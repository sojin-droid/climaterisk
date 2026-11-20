"""Points layers (UTCI stations): GeoJSON of Point features, no lookup, no regions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

store = pytest.importorskip("climaterisk.board.store")

POINTS = {
    "meta": {
        "layer": "utci_test",
        "label": "UTCI test",
        "layer_kind": "points",
        "key_kind": "metric",
        "units": "일/년",
        "default_key": "obs_2000_2019",
        "keys": [
            {"key": "obs_2000_2019", "label": "관측", "quantity": "utci_days_per_year"},
            {"key": "ssp245_change", "label": "SSP2-4.5 변화", "quantity": "change_days"},
        ],
        "resolution_arcsec": None,
        "cell_km_ns": None,
        "cell_km_ew": None,
    },
    "pieces": [],
    "points": [
        {
            "id": 108,
            "name": "서울",
            "lon": 126.97,
            "lat": 37.57,
            "values": {"obs_2000_2019": 12.0, "ssp245_change": 8.5},
            "n_valid_years": 20,
            "radiation_station_id": 108,
            "reason": None,
        },
        {
            "id": 119,
            "name": "수원",
            "lon": 126.98,
            "lat": 37.27,
            "values": {"obs_2000_2019": None, "ssp245_change": None},
            "n_valid_years": None,
            "radiation_station_id": None,
            "reason": "x",
        },
    ],
}


@pytest.fixture
def board_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "utci_test.board.json").write_text(json.dumps(POINTS), encoding="utf-8")
    monkeypatch.setattr(store, "board_dir", lambda: tmp_path)
    return tmp_path


def test_points_geojson(board_dir: Path) -> None:
    layer = store.load_layer("utci_test")
    assert store.layer_kind(layer) == "points"
    fc = store.geojson(layer, "obs_2000_2019")
    assert [f["geometry"]["type"] for f in fc["features"]] == ["Point", "Point"]
    assert fc["features"][0]["geometry"]["coordinates"] == [126.97, 37.57]
    p0 = fc["features"][0]["properties"]
    assert p0["value"] == 12.0 and p0["n_valid_years"] == 20 and p0["name"] == "서울"
    assert p0["values"]["ssp245_change"] == 8.5
    assert fc["features"][1]["properties"]["value"] is None
    assert fc["features"][1]["properties"]["reason"] == "x"
    assert store.geojson(layer, "ssp245_change")["features"][0]["properties"]["value"] == 8.5


def test_points_have_no_lookup_and_no_regions(board_dir: Path, client: TestClient) -> None:
    assert store.lookup(store.load_layer("utci_test"), 126.97, 37.57) is None
    resp = client.get("/api/board/layers/utci_test/lookup?lon=126.97&lat=37.57")
    assert resp.status_code == 404 and "no value away from stations" in resp.json()["detail"]
    assert client.get("/api/board/layers/utci_test/regions").json() == []
    assert client.get("/api/board/layers/utci_test/geojson?key=ssp245_change").status_code == 200
    assert client.get("/api/board/layers/utci_test/geojson?key=nope").status_code == 400


def test_pieces_layer_kind_defaults(board_dir: Path) -> None:
    assert store.layer_kind({"meta": {}}) == "pieces"


def test_points_layer_does_not_break_region_endpoints(board_dir: Path, client: TestClient) -> None:
    assert client.get("/api/board/layers/utci_test/regions/11110").status_code == 404
    assert client.get("/api/board/regions").json() == []
    assert client.get("/api/board/regions/11110").status_code == 404
