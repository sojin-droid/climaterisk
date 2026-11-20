#!/usr/bin/env python
"""Open-field UTCI station layer ``heat_utci_stations_kor`` (board rank-1 heat layer).

One point per KMA ASOS station: days per year with daily maximum UTCI >= 38 degC (May-Sep),
observed 2000-2019 and for SSP2-4.5 / SSP5-8.5 2051-2060 (observed + monthly change), plus the
change in days. Method and caveats: ``worker/climaterisk_worker/heat_utci.py``; parameters:
the ``heat_utci`` section of ``assets/libraries/physical_risk_config.json``. UTCI is drawn only
at stations: no interpolation, no 시군구 fill, and a station whose own record fails the rules is
null (never the nearest usable neighbour's value). Run with the CLIMADA env::

    export CLIMATERISK_DATA_ROOT=~/Data/climaterisk
    ./.climada-env/bin/python scripts/heat_utci_board.py

Output: ``<DATA_ROOT>/derived/board/heat_utci_stations_kor`` ``.board.json`` / ``.meta.json``.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import _console  # noqa: F401  (UTF-8 console; see scripts/_console.py)
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
for extra in (REPO / "worker", REPO / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from climaterisk_worker import heat_utci as hu  # noqa: E402

log = logging.getLogger("heat_utci_board")

_UNITS = "일/년"
_HAZARD_SOURCE = (
    "개활지 UTCI: 기상청 ASOS 시간자료(기온·습도·풍속·일사) + 기상청 남한상세 "
    "MK-PRISM v3.1 일 최고기온(0.05° 블록 평균). 출처: 기상청"
)
_USE_TIER_REASON = (
    "취약성 없음(hazard-only). 한국 로컬 하자드는 개활지 UTCI(일 최고 ≥38 °C 일수; 사용자 결정, "
    "기온·습도·바람·복사를 함께 반영한 체감 지표). 같은 UTCI 증가라도 지역 리스크 증가는 "
    "노출·적응 수준에 따라 다르다(risk_caveat). docs/SCOPE.md §3 heatwave 행."
)


def _ssp_label(ssp: str) -> str:
    """``ssp245`` -> ``SSP2-4.5``."""
    return f"SSP{ssp[3]}-{ssp[4]}.{ssp[5]}"


def _ssps(cfg: dict[str, Any]) -> list[str]:
    return [str(s) for s in cfg["future"]["caches"]]


def layer_keys(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The five layer keys (observed, two futures, two changes), from config values.

    Args:
        cfg: The ``heat_utci`` config section.

    Returns:
        Key dicts ``{key, label, quantity, units[, scale]}`` in display order.
    """
    thr = int(cfg["headline_threshold_c"])
    o0, o1 = (int(y) for y in cfg["obs_years"])
    f0, f1 = (int(y) for y in cfg["future"]["future_years"])
    head = f"UTCI ≥{thr} °C 일수"
    keys: list[dict[str, Any]] = [
        {
            "key": f"obs_{o0}_{o1}",
            "label": f"{head} · 관측 {o0}–{o1} (5–9월)",
            "quantity": "utci_days_per_year",
            "units": _UNITS,
        }
    ]
    for ssp in _ssps(cfg):
        keys.append(
            {
                "key": f"{ssp}_{f0}_{f1}",
                "label": f"{head} · {_ssp_label(ssp)} {f0}–{f1} (관측 + 월 변화량)",
                "quantity": "utci_days_per_year",
                "units": _UNITS,
            }
        )
    for ssp in _ssps(cfg):
        keys.append(
            {
                "key": f"{ssp}_change",
                "label": f"{head} 변화 · {_ssp_label(ssp)} {f0}–{f1} − 관측",
                "quantity": "change_days",
                "units": _UNITS,
                "scale": "difference",
            }
        )
    return keys


def station_table(cfg: dict[str, Any], root: Path | None = None) -> pd.DataFrame:
    """Stations in force on the last observed September 30th that have an hourly folder.

    Same rule as ``heat_utci._Run``.

    Args:
        cfg: The ``heat_utci`` config section.
        root: KMA folder (default ``paths.kma_dir()``).

    Returns:
        Columns ``stnId, name, lat, lon`` sorted by ``stnId``.
    """
    if root is None:
        from climaterisk import paths

        root = paths.kma_dir()
    root = Path(root)
    table = hu.read_station_table(root / str(cfg["station_table"]))
    active = hu.station_locations(table, f"{int(cfg['obs_years'][1])}-09-30")
    have = {int(p.name) for p in (root / "asos_hourly").iterdir() if p.name.isdigit()}
    active = active[active["stnId"].isin(have)]
    return (
        active[["stnId", "name", "lat", "lon"]].sort_values("stnId").reset_index(drop=True).copy()
    )


def _num(x: Any) -> float | None:
    """Float, or None for None / NaN."""
    if x is None:
        return None
    v = float(x)
    return None if math.isnan(v) else v


def _key_reasons(
    values: dict[str, float | None],
    obs_key: str,
    fut_keys: dict[str, str],
    rows: dict[str, dict[str, Any]],
) -> dict[str, str]:
    """Why a key of an otherwise valid station is null, so the panel never shows a bare 값 없음.

    Args:
        values: Station values by key (observed, one future and one change key per SSP).
        obs_key: Key of the observed value.
        fut_keys: ``{ssp: future key}``; the change key of an SSP is ``<ssp>_change``.
        rows: ``open_field_utci`` row per SSP (``future_reason`` is used when it carries one).

    Returns:
        ``{key: reason text}`` for every null key; empty when all keys have a value.
    """
    out: dict[str, str] = {}
    if values[obs_key] is None:
        out[obs_key] = "현재 값 없음"
    for ssp, fkey in fut_keys.items():
        if values[fkey] is None:
            why = rows[ssp].get("future_reason") or "미래 격자 변화량 없음"
            out[fkey] = f"미래 값 없음: {why}"
        if values[f"{ssp}_change"] is None:
            out[f"{ssp}_change"] = (
                "변화량 없음: 현재 값 없음"
                if values[obs_key] is None
                else "변화량 없음: 미래 값 없음"
            )
    return out


def assemble_points(
    stations: pd.DataFrame,
    rows_by_ssp: dict[str, list[dict[str, Any]]],
    cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    """One point per station with the five values; null (with reason) where data fail the rules.

    Algorithm:
        $$\\Delta_s = D^{fut}_s - D^{obs},\\qquad s\\in\\{\\mathrm{ssp245},\\mathrm{ssp585}\\}$$
        ASCII: change_s = future_s - present (days/yr), None when either side is None

        $D$ days per year with daily maximum UTCI >= 38 degC (days/yr).

    Args:
        stations: Output of :func:`station_table`.
        rows_by_ssp: ``open_field_utci(points, cfg, future=ssp)["per_asset"]`` per SSP, in the
            station order.
        cfg: The ``heat_utci`` config section.

    Returns:
        Point dicts ``{id, name, lon, lat, values, n_valid_years, radiation_station_id,
        reason}``.

    Raises:
        ValueError: If the present value differs between the SSP runs.
    """
    keys = layer_keys(cfg)
    ssps = _ssps(cfg)
    obs_key, fut_keys = keys[0]["key"], {s: keys[1 + i]["key"] for i, s in enumerate(ssps)}
    min_years = int(cfg["min_valid_years"])
    points: list[dict[str, Any]] = []
    for i, st in enumerate(stations.itertuples()):
        stn = int(st.stnId)
        rows = {s: rows_by_ssp[s][i] for s in ssps}
        first = rows[ssps[0]]
        present = _num(first.get("utci_days_ge38"))
        for s in ssps[1:]:
            other = _num(rows[s].get("utci_days_ge38"))
            if (present is None) != (other is None) or (
                present is not None and other is not None and abs(present - other) > 1e-9
            ):
                raise ValueError("present UTCI differs between future runs")
        reason: str | None = None
        n_years = first.get("n_valid_years")
        if first.get("status") == "NO_HAZARD_DATA":
            reason = first.get("reason") or "no hazard data"
        elif first.get("station_id") != stn:
            reason = (
                f"own station fails the data rules; nearest usable is {first.get('station_id')}"
            )
        elif n_years is None or int(n_years) < min_years:
            reason = f"fewer than {min_years} valid years ({n_years})"
        values: dict[str, float | None] = dict.fromkeys(k["key"] for k in keys)
        key_reasons: dict[str, str] = {}
        if reason is None:
            values[obs_key] = present
            for s in ssps:
                fut = _num(rows[s].get("utci_days_ge38_future"))
                values[fut_keys[s]] = fut
                values[f"{s}_change"] = None if fut is None or present is None else fut - present
            key_reasons = _key_reasons(values, obs_key, fut_keys, rows)
        foreign = first.get("station_id") != stn
        if foreign:  # neighbour's row: carry nothing from it
            n_years = None
        rad = None if foreign else first.get("radiation_station_id")
        points.append(
            {
                "id": stn,
                "name": str(st.name),
                "lon": float(st.lon),
                "lat": float(st.lat),
                "values": values,
                "n_valid_years": None if n_years is None else int(n_years),
                "radiation_station_id": None if rad is None else int(rad),
                "reason": reason,
                "key_reasons": key_reasons,
            }
        )
    return points


def _board_cfg() -> dict[str, Any]:
    from climaterisk_worker import board

    cfg = json.loads(board.board_config_path().read_text(encoding="utf-8"))
    return dict(cfg["rank1"]["heat_utci"])


def _slim_check(check: dict[str, Any]) -> dict[str, Any]:
    """The sub check without per-asset / per-station lists (diagnostic only)."""
    return {k: v for k, v in check.items() if not isinstance(v, list)}


def run(out_dir: Path | None = None, root: Path | None = None) -> dict[str, Any]:
    """Build the layer and its metadata; return the metadata.

    Args:
        out_dir: Output folder (default ``paths.derived_board_dir()``).
        root: KMA folder (default ``paths.kma_dir()``).

    Returns:
        The meta dict (also written as ``.meta.json``).
    """
    from climaterisk.physical_risk import metrics

    t0 = time.time()
    cfg = metrics.load_config()["heat_utci"]
    layer = str(_board_cfg()["layer"])
    if out_dir is None:
        from climaterisk import paths

        out_dir = paths.derived_board_dir()
    out_dir = Path(out_dir)
    stations = station_table(cfg, root)
    locs = [(float(r.lat), float(r.lon)) for r in stations.itertuples()]
    outs = {s: hu.open_field_utci(locs, cfg, root=root, future=s) for s in _ssps(cfg)}
    rows = {s: o["per_asset"] for s, o in outs.items()}
    points = assemble_points(stations, rows, cfg)
    keys = layer_keys(cfg)
    first = outs[_ssps(cfg)[0]]
    o0, o1 = cfg["obs_years"]
    months = cfg["months"]
    meta: dict[str, Any] = {
        "layer": layer,
        "label": f"폭염 UTCI ≥{int(cfg['headline_threshold_c'])} °C 일수 (관측소)",
        "layer_kind": "points",
        "peril": "heatwave",
        "method_id": "hw.open_field_utci",
        "key_kind": "metric",
        "keys": keys,
        "default_key": keys[0]["key"],
        "units": _UNITS,
        "periods_kept": [],
        "max_supported": None,
        "record_years": None,
        "resolution_arcsec": None,
        "cell_km_ns": None,
        "cell_km_ew": None,
        "hazard_source": _HAZARD_SOURCE,
        "boundary_source": "관측소 지점 (경계 없음)",
        "use_tier": "S",
        "use_tier_reason": _USE_TIER_REASON,
        "risk_caveat": cfg["risk_caveat"],
        "notes": [
            f"일 최고 UTCI ≥{int(cfg['headline_threshold_c'])} °C 일수, "
            f"{months[0]}–{months[-1]}월, 관측 {o0}–{o1}년 평균.",
            str(cfg["future"]["note"]),
            "관측소가 없는 곳에는 값을 그리지 않습니다 (보간·시군구 채움 없음)",
        ],
        "min_valid_years": int(cfg["min_valid_years"]),
        "n_stations": len(points),
        "n_with_value": {
            k["key"]: sum(1 for p in points if p["values"][k["key"]] is not None) for k in keys
        },
        "check": _slim_check(first["sub_check"]),
        "record": {
            "hazard_data_version": first["record"]["hazard_data_version"],
            "assumptions": first["record"]["assumptions"],
        },
        "built_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "runtime_seconds": round(time.time() - t0, 1),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {"meta": meta, "pieces": [], "points": points}
    (out_dir / f"{layer}.board.json").write_text(
        json.dumps(payload, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    (out_dir / f"{layer}.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    log.info("%s: %d stations, n_with_value %s", layer, len(points), meta["n_with_value"])
    return meta


def main() -> None:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=None, help="output folder")
    ap.add_argument("--root", type=Path, default=None, help="KMA folder")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    meta = run(args.out, args.root)
    print(f"{meta['layer']}: {meta['n_stations']} stations, {meta['n_with_value']}")


if __name__ == "__main__":
    main()
