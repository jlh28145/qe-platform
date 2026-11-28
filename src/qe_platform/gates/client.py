"""Authenticated bounded immutable gate receipt download."""

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from uuid import UUID

from qe_platform.execution.report_client import NoRedirects, validate_api_credentials
from qe_platform.gates.exports import validated_export


def fetch_gate(api_url: str, run_id: UUID, evaluation_id: UUID, token: str) -> dict[str, Any]:
    validate_api_credentials(api_url, token)
    request = Request(
        api_url.rstrip("/")
        + f"/api/v1/runs/{run_id}/gate-evaluations/{evaluation_id}/report?format=json",
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
    )
    try:
        with build_opener(NoRedirects()).open(request, timeout=30) as response:
            content = response.read(20_000_001)
        if len(content) > 20_000_000:
            raise ValueError("Gate receipt exceeds the download limit")
        data = validated_export(json.loads(content))
    except HTTPError as error:
        raise ValueError(f"Gate receipt request failed with HTTP {error.code}") from error
    except (URLError, TimeoutError, OSError, ValueError, RecursionError) as error:
        raise ValueError(
            "Could not fetch a valid gate receipt; check access and content digests"
        ) from error
    receipt = data["evaluation"]
    if UUID(receipt["run_id"]) != run_id or UUID(receipt["evaluation_id"]) != evaluation_id:
        raise ValueError("API returned a different run or evaluation")
    return data
