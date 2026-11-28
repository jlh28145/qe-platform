import json
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from qe_platform.contexts.canonical import context_bytes, digest
from qe_platform.contexts.service import require
from qe_platform.errors import DomainError
from qe_platform.execution.attempt_service import execution_run
from qe_platform.execution.coverage import CoverageService
from qe_platform.execution.projection import event_state
from qe_platform.execution.reports import ReportService
from qe_platform.gates.contracts import CoverageGateView, EvaluateGate, LegacyGateView
from qe_platform.gates.models import GateEvaluation, GatePolicy
from qe_platform.gates.policy import coverage_policy, default_policy, evaluate, evaluate_coverage
from qe_platform.identity.tokens import VerifiedIdentity


def gate_view(row: GateEvaluation) -> dict[str, Any]:
    return cast(dict[str, Any], json.loads(row.canonical_content))


class GateService:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def evaluate(
        self, run_id: UUID, key: UUID, request: EvaluateGate, identity: VerifiedIdentity
    ) -> tuple[bool, dict[str, Any]]:
        with Session(self.engine) as session, session.begin():
            session.execute(text("SET LOCAL lock_timeout = '10s'"))
            session.execute(text("SET LOCAL statement_timeout = '15s'"))
            run, project = execution_run(session, run_id, identity, True, read=False)
            principal = identity.for_project(project)
            assert principal is not None
            require(principal, "evaluate_gate", project)
            old = session.scalar(
                select(GateEvaluation).where(
                    GateEvaluation.run_id == run_id, GateEvaluation.submission_id == key
                )
            )
            # Omitted policy on a retry of a historical v1 request retains the
            # original resolved default. Explicitly changing policy still conflicts.
            if old is not None and "policy_version" not in request.model_fields_set:
                request = request.model_copy(update={"policy_version": old.policy_version})
            fingerprint = digest(
                context_bytes(
                    {
                        "algorithm": "qe-gate-request-v1",
                        "run_id": str(run_id),
                        "request": request.model_dump(mode="json"),
                        "actor": {
                            "subject": identity.subject,
                            "issuer": identity.issuer,
                            "client_id": identity.client_id,
                        },
                    }
                )
            )
            if old is not None:
                if old.request_digest != fingerprint:
                    raise DomainError(
                        409, "IDEMPOTENCY_CONFLICT", "Evaluation key has different input or actor"
                    )
                return False, gate_view(old)
            if request.policy_version == 1 and run.target_count > 1:
                raise DomainError(
                    422,
                    "LEGACY_POLICY_MULTI_TARGET",
                    "Legacy policy cannot evaluate a multi-target run; select policy 2",
                )
            revision, _, _ = event_state(session, run_id)
            if revision != request.expected_revision:
                raise DomainError(
                    409, "STALE_RUN", "Refresh before evaluating", {"current_revision": revision}
                )
            policy = coverage_policy() if request.policy_version == 2 else default_policy()
            if (request.policy_id, request.policy_version) != (
                policy["policy_id"],
                policy["version"],
            ):
                raise DomainError(
                    404, "GATE_POLICY_NOT_FOUND", "Requested policy version is not supported"
                )
            policy_bytes = context_bytes(policy)
            policy_digest = digest(policy_bytes)
            session.execute(
                insert(GatePolicy)
                .values(
                    policy_id=policy["policy_id"],
                    version=policy["version"],
                    policy_digest=policy_digest,
                    canonical_content=policy_bytes,
                    policy_payload=json.loads(policy_bytes),
                )
                .on_conflict_do_nothing(index_elements=[GatePolicy.policy_id, GatePolicy.version])
            )
            stored = session.get(GatePolicy, (policy["policy_id"], policy["version"]))
            assert stored is not None
            if stored.policy_digest != policy_digest:
                raise DomainError(
                    409,
                    "GATE_POLICY_VERSION_CONFLICT",
                    "Policy content changed without a version bump",
                )
            report = ReportService(self.engine).summary(run_id, identity, revision)
            coverage = (
                CoverageService(self.engine).read(run_id, identity, revision)
                if request.policy_version == 2
                else None
            )
            result = (
                evaluate_coverage(report, coverage) if coverage is not None else evaluate(report)
            )
            extra = (
                {
                    "coverage": coverage,
                    "report_digest": report["input_digest"],
                    "coverage_digest": coverage["input_digest"],
                }
                if coverage is not None
                else {}
            )
            input_payload = (
                {"report": report, "coverage": coverage}
                if coverage is not None
                else {key: value for key, value in report.items() if key != "input_digest"}
            )
            input_digest = digest(context_bytes(input_payload))
            sequence = (
                session.scalar(
                    select(func.max(GateEvaluation.sequence)).where(GateEvaluation.run_id == run_id)
                )
                or 0
            ) + 1
            evaluated_at = session.scalar(select(func.clock_timestamp()))
            assert evaluated_at is not None
            evaluation_id = uuid4()
            view_model = CoverageGateView if coverage is not None else LegacyGateView
            payload: dict[str, Any] = view_model.model_validate(
                {
                    "algorithm": "qe-gate-evaluation-v2"
                    if coverage is not None
                    else "qe-gate-evaluation-v1",
                    "evaluation_id": str(evaluation_id),
                    "run_id": str(run_id),
                    "sequence": sequence,
                    "run_revision": revision,
                    "submission_id": str(key),
                    "evaluated_at": evaluated_at.isoformat(),
                    "actor": {"subject": identity.subject, "issuer": identity.issuer},
                    "client_id": identity.client_id,
                    "policy": policy,
                    "policy_digest": policy_digest,
                    "input_digest": input_digest,
                    "report": report,
                    **extra,
                    **result,
                }
            ).model_dump(mode="json")
            content = context_bytes(payload)
            session.add(
                GateEvaluation(
                    id=evaluation_id,
                    run_id=run_id,
                    sequence=sequence,
                    run_revision=revision,
                    submission_id=key,
                    request_digest=fingerprint,
                    policy_id=policy["policy_id"],
                    policy_version=policy["version"],
                    policy_digest=policy_digest,
                    input_digest=input_digest,
                    input_content=context_bytes(input_payload),
                    outcome=result["outcome"],
                    evaluated_at=evaluated_at,
                    evaluation_payload=json.loads(content),
                    canonical_content=content,
                    receipt_digest=digest(content),
                )
            )
        return True, payload

    def read(self, run_id: UUID, evaluation_id: UUID, identity: VerifiedIdentity) -> dict[str, Any]:
        with Session(self.engine) as session:
            execution_run(session, run_id, identity, False)
            row = session.get(GateEvaluation, evaluation_id)
            if row is None or row.run_id != run_id:
                raise DomainError(404, "GATE_EVALUATION_NOT_FOUND", "Evaluation not found in run")
            return gate_view(row)

    def history(
        self, run_id: UUID, identity: VerifiedIdentity, after: int, limit: int
    ) -> dict[str, Any]:
        if after < 0 or not 1 <= limit <= 100:
            raise DomainError(422, "INVALID_PAGE", "Invalid gate pagination")
        with Session(self.engine) as session:
            execution_run(session, run_id, identity, False)
            rows = (
                session.execute(
                    select(
                        GateEvaluation.id,
                        GateEvaluation.sequence,
                        GateEvaluation.run_revision,
                        GateEvaluation.outcome,
                        GateEvaluation.policy_id,
                        GateEvaluation.policy_version,
                        GateEvaluation.evaluated_at,
                    )
                    .where(GateEvaluation.run_id == run_id, GateEvaluation.sequence > after)
                    .order_by(GateEvaluation.sequence)
                    .limit(limit + 1)
                )
                .mappings()
                .all()
            )
            return {
                "items": [{**dict(row), "evaluation_id": row["id"]} for row in rows[:limit]],
                "next_after_sequence": rows[limit - 1]["sequence"] if len(rows) > limit else None,
            }
