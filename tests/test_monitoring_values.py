"""The monitoring chart values must keep ``volumeClaimTemplate`` entries valid.

Helm 4 applies objects server-side and rejects fields that are not in the
schema, so one misplaced key (for example ``selector`` beside ``spec``) makes
the whole install in ``MonitoringSystem/monitoring.sh`` fail. ``helm template``
does not catch this.
"""

from __future__ import annotations

from typing import Any, Iterator

import pytest
from conftest import REPO

yaml = pytest.importorskip("yaml", reason="PyYAML is required: pip install pyyaml")

VALUES = REPO / "MonitoringSystem" / "kube-prometheus-stack-values.yaml"
ALLOWED_KEYS = {"apiVersion", "kind", "metadata", "spec", "status"}


def claim_templates(node: Any, path: str = "") -> Iterator[tuple[str, dict]]:
    if isinstance(node, dict):
        for key, value in node.items():
            here = f"{path}.{key}".lstrip(".")
            if key == "volumeClaimTemplate" and isinstance(value, dict):
                yield here, value
            yield from claim_templates(value, here)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from claim_templates(value, f"{path}[{index}]")


def test_volume_claim_templates_have_no_misplaced_keys() -> None:
    values = yaml.safe_load(VALUES.read_text(encoding="utf-8"))
    templates = list(claim_templates(values))
    assert templates, "no volumeClaimTemplate found; update this test"
    wrong = [
        f"{where}: {sorted(set(template) - ALLOWED_KEYS)}"
        for where, template in templates
        if set(template) - ALLOWED_KEYS
    ]
    assert not wrong, "keys that belong under spec or nowhere: " + "; ".join(wrong)
