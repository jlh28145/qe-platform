"""Bounded authenticated comparison client with identity and content verification."""

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from uuid import UUID

from qe_platform.execution.comparison_exports import validated_comparison
from qe_platform.execution.report_client import NoRedirects, validate_api_credentials


def fetch_comparison(
    api_url: str,
    left: UUID,
    right: UUID,
    token: str,
    left_revision: int | None = None,
    right_revision: int | None = None,
) -> dict[str, Any]:
    validate_api_credentials(api_url, token)
    params = {"left_run_id": str(left), "right_run_id": str(right)}
    for side, revision in [("left", left_revision), ("right", right_revision)]:
        if revision is not None:
            if not 0 <= revision <= 2147483647:
                raise ValueError("Revision is outside the supported range")
            params[side + "_revision"] = str(revision)
    request = Request(
        api_url.rstrip("/") + "/api/v1/run-comparison?" + urlencode(params),
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
    )
    try:
        with build_opener(NoRedirects()).open(request, timeout=30) as response:
            body = response.read(20_000_001)
        if len(body) > 20_000_000:
            raise ValueError("Comparison exceeds download limit")
        result = validated_comparison(json.loads(body))
    except HTTPError as error:
        raise ValueError(f"Comparison request failed with HTTP {error.code}") from error
    except (URLError, TimeoutError, OSError, ValueError, RecursionError) as error:
        raise ValueError(
            "Could not fetch a valid comparison; check access, revisions and content digests"
        ) from error
    for side, run_id, revision in [("left", left, left_revision), ("right", right, right_revision)]:
        run = result[side]["run"]
        if UUID(run["run_id"]) != run_id or (revision is not None and run["revision"] != revision):
            raise ValueError("API returned a different run or revision")
    return result
