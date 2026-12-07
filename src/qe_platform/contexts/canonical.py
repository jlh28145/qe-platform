"""qe-context-v1: sorted UTF-8 JSON preserving exact captured text and array order."""

import json
import re
from typing import Any

from qe_platform.plans.snapshot import digest


def context_bytes(value: Any) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise ValueError("context must be finite UTF-8 JSON") from exc


def validate_values(value: Any, depth: int = 0) -> None:
    if depth > 20:
        raise ValueError("context nesting exceeds 20 levels")
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", str(key).casefold())
            if any(
                word in normalized
                for word in {
                    "password",
                    "passwd",
                    "secret",
                    "clientsecret",
                    "token",
                    "accesstoken",
                    "refreshtoken",
                    "authorization",
                    "apikey",
                    "privatekey",
                    "credential",
                    "pwd",
                    "passphrase",
                    "accesskey",
                    "githubpat",
                    "personalaccesstoken",
                }
            ):
                raise ValueError(
                    "credential-like fields are forbidden in captured context; "
                    "best-effort key heuristic"
                )
            validate_values(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            validate_values(child, depth + 1)
    if depth == 0 and len(context_bytes(value)) > 65536:
        raise ValueError("context values exceed 64 KiB")


__all__ = ["context_bytes", "digest", "validate_values"]
