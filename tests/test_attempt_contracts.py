from uuid import uuid4

import pytest
from pydantic import ValidationError

from qe_platform.execution.attempt_contracts import CloseRun, SubmitAttempt


@pytest.mark.parametrize("outcome", ["failed", "blocked"])
@pytest.mark.parametrize("note", ["", "   ", "\t\n"])
def test_failure_reason_required(outcome: str, note: str) -> None:
    with pytest.raises(ValidationError, match="require an observation"):
        SubmitAttempt.model_validate(
            {
                "run_case_id": str(uuid4()),
                "outcome": outcome,
                "observation": note,
                "expected_revision": 0,
            }
        )


@pytest.mark.parametrize("value", [-1, True, "0", 2147483647])
def test_revision_is_a_bounded_integer(value: object) -> None:
    with pytest.raises(ValidationError):
        CloseRun.model_validate({"expected_revision": value})


@pytest.mark.parametrize(
    "updates",
    [
        {"outcome": "not_run"},
        {"actor": "admin"},
        {"source_id": "ci"},
        {"observation": "x" * 8001},
        {"client_recorded_at": "2026-11-26T12:00:00"},
    ],
)
def test_invalid_or_spoofed_attempt_fields(updates: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SubmitAttempt.model_validate(
            {"run_case_id": str(uuid4()), "outcome": "passed", "expected_revision": 0, **updates}
        )
