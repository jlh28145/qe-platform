"""Explicit authenticated publication; never opens Git or a database on the client."""

import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from qe_platform.catalog.models import Case, Plan
from qe_platform.execution.report_client import NoRedirects, validate_api_credentials
from qe_platform.plans.contracts import PublishedPlan, PublishRequest
from qe_platform.plans.snapshot import canonical_bytes, digest, snapshot


def publish_plan(api_url: str, request: PublishRequest, token: str) -> dict[str, Any]:
    validate_api_credentials(api_url, token)
    call = Request(
        api_url.rstrip("/") + "/api/v1/plans/publish",
        data=request.model_dump_json().encode("utf-8"),
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with build_opener(NoRedirects()).open(call, timeout=30) as response:
            status = response.status
            content = response.read(10_000_001)
        if status not in {200, 201} or len(content) > 10_000_000:
            raise ValueError("Invalid publication response")
        plan = PublishedPlan.model_validate(json.loads(content))
    except HTTPError as exc:
        raise ValueError(
            f"Publication returned HTTP {exc.code}; retain the submission UUID and request. "
            "Check authentication, authorization, source configuration or conflict."
        ) from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise ValueError(
            "Publication receipt unavailable or invalid; publication may have succeeded. "
            "Retry the identical request and submission UUID."
        ) from exc
    try:
        if (plan.project_id, plan.plan_id, plan.source_git_commit) != (
            request.project_id,
            request.plan_id,
            request.git_commit,
        ):
            raise ValueError("Publication receipt identity mismatch")
        payload = plan.snapshot
        rebuilt = snapshot(
            Plan.model_validate(payload["plan"]),
            [Case.model_validate(item["case"]) for item in payload["items"]],
        )
        expected_input = digest(
            canonical_bytes(
                {
                    "algorithm": "qe-snapshot-v1",
                    "project_id": request.project_id,
                    "plan_id": request.plan_id,
                    "source_id": plan.source_id,
                    "definitions_path_utf8_hex": plan.definitions_path.encode("utf-8").hex(),
                    "source_commit": request.git_commit,
                }
            )
        )
        if (
            rebuilt.digest != plan.canonical_digest
            or canonical_bytes(payload) != rebuilt.content
            or payload["plan"]["id"] != request.plan_id
            or len(payload["items"]) != plan.selected_case_count
            or plan.input_digest != expected_input
        ):
            raise ValueError("Publication receipt digest mismatch")
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(
            "Publication receipt verification failed; retain the request and submission UUID."
        ) from exc
    return {
        "created": status == 201,
        "submission_id": str(request.submission_id),
        "plan": plan.model_dump(mode="json"),
    }
