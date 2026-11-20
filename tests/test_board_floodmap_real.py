"""Opt-in test against the real 홍수위험지도 (``CLIMATERISK_REAL_MAPS=1``); read-only."""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("CLIMATERISK_REAL_MAPS") != "1",
    reason="real 홍수위험지도 opt-in (CLIMATERISK_REAL_MAPS=1)",
)


def test_real_seoul_view(real_floodmaps, monkeypatch: pytest.MonkeyPatch) -> None:
    """A Seoul view returns official class polygons and writes nothing under the data root."""
    from climaterisk import paths
    from climaterisk.board import floodmap_view as fv

    def snapshot() -> dict[str, tuple[int, int]]:
        return {
            str(p): (p.stat().st_size, p.stat().st_mtime_ns)
            for root in (paths.cache_dir(), paths.floodmap_dir())
            for p in root.rglob("*")
            if p.is_file()
        }

    before = snapshot()
    out = fv.view_polygons("floodmap_river_kor", 100, (126.90, 37.50, 127.05, 37.58))
    assert out["features"] and out["files_read"]
    assert snapshot() == before
