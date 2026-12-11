"""Method role of a board layer: 1순위 (registry main) / 검증 (registry check) / 참고.

The method registry (``assets/libraries/method_registry.json``) names, per peril tag, one
rank-1 main method and its sub-checks. A layer is labelled by the method that produced it:
``meta.method_id`` when the builder wrote one, else the ``rank1.layer_methods`` entry of
``visual_board.json`` (change layers follow their base layer). A layer whose method is neither
the rank-1 main method nor a check of the peril, or whose peril has no registry tag, is
``reference``: another method, never a representative value, never used to fill a gap.
"""

from __future__ import annotations

from typing import Any

from climaterisk.physical_risk import method_registry as mr

PERIL_TAG: dict[str, str] = {
    "river_flood": "RF",
    "pluvial_flood": "PF",
    "coastal_flood": "CF",
    "tropical_cyclone": "TC",
    "heatwave": "HW",
    "heat_mortality": "HM",
}
ROLE_LABELS: dict[str, str] = {"main": "1순위", "check": "검증", "reference": "참고"}


def _method_id(meta: dict[str, Any], layer_methods: dict[str, str]) -> str | None:
    own = meta.get("method_id")
    if own:
        return str(own)
    for key in ("layer", "base_layer"):
        name = meta.get(key)
        if name and name in layer_methods:
            return layer_methods[name]
    return None


def layer_role(meta: dict[str, Any], layer_methods: dict[str, str]) -> dict[str, Any]:
    """Role fields of one layer.

    Args:
        meta: Layer meta (``layer``, ``peril``, optional ``method_id`` / ``base_layer``).
        layer_methods: ``rank1.layer_methods`` of ``visual_board.json`` (layer name -> method id).

    Returns:
        ``{"method_id", "method_role" ("main" | "check" | "reference"), "method_rank"
        (1 for main, else None), "role_label"}``.
    """
    method_id = _method_id(meta, layer_methods)
    role = "reference"
    tag = PERIL_TAG.get(str(meta.get("peril")))
    if method_id is not None and tag is not None:
        main = mr.main_method(tag, 1)
        if main is not None and main["method_id"] == method_id:
            role = "main"
        elif any(c["check_id"] == method_id for c in mr.checks(tag)):
            role = "check"
    return {
        "method_id": method_id,
        "method_role": role,
        "method_rank": 1 if role == "main" else None,
        "role_label": ROLE_LABELS[role],
    }
