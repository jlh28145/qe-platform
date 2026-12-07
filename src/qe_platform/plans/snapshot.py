"""Pure qe-snapshot-v1 canonicalization; no Git access or publication."""

import hashlib
import json
import unicodedata
from dataclasses import dataclass
from typing import Any

from qe_platform.catalog.models import Case, Plan


def normalize(value: Any) -> Any:
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            normalized_key = normalize(key)
            if normalized_key in result:
                raise ValueError("Unicode-normalized key collision")
            result[normalized_key] = normalize(item)
        return result
    if isinstance(value, list):
        return [normalize(item) for item in value]
    return value


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        normalize(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def digest(content: bytes) -> str:
    return "sha256:" + hashlib.sha256(content).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    content: bytes
    digest: str


def snapshot(plan: Plan, cases: list[Case]) -> Snapshot:
    by_id = {case.id: case for case in cases}
    if len(by_id) != len(cases) or len(set(plan.case_ids)) != len(plan.case_ids):
        raise ValueError("duplicate case ID")
    if set(by_id) != set(plan.case_ids):
        raise ValueError("selected cases must exactly match plan case_ids")
    items = []
    for case_id in sorted(by_id):
        case = by_id[case_id].model_dump(mode="json")
        case["labels"] = sorted(set(case["labels"]))
        items.append({"case": case, "revision_digest": digest(canonical_bytes(case))})
    metadata = plan.model_dump(mode="json")
    metadata["case_ids"] = sorted(metadata["case_ids"])
    if plan.include_labels:
        metadata["include_labels"] = sorted(set(plan.include_labels))
    else:
        # Preserve original qe-snapshot-v1 bytes for every existing explicit-ID plan.
        metadata.pop("include_labels")
    content = canonical_bytes({"algorithm": "qe-snapshot-v1", "plan": metadata, "items": items})
    return Snapshot(content, digest(content))
