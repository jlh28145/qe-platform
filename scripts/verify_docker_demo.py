"""Exercise only the separately generated Docker demo; append original synthetic history."""

import argparse
import base64
import hashlib
import json
import os
import secrets
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx

from qe_platform.execution.report_client import fetch_report
from qe_platform.gates.client import fetch_gate
from qe_platform.plans.client import publish_plan
from qe_platform.plans.contracts import PublishRequest


class LoginForm(HTMLParser):
    action = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "form":
            self.action = dict(attrs).get("action") or ""


def sign_in(issuer: str, origin: str, username: str, password: str) -> str:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    state = secrets.token_urlsafe(24)
    redirect = origin + "/docs/oauth2-redirect"
    with httpx.Client(timeout=20, trust_env=False) as client:
        response = client.get(
            issuer + "/protocol/openid-connect/auth",
            params={
                "client_id": "qe-browser",
                "response_type": "code",
                "scope": "openid",
                "redirect_uri": redirect,
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        assert response.status_code == 200
        # http.cookiejar lacks browsers' trusted-loopback Secure-cookie exception.
        assert urlsplit(issuer).hostname == "127.0.0.1"
        for cookie in client.cookies.jar:
            cookie.secure = False
        form = LoginForm()
        form.feed(response.text)
        assert form.action.startswith(issuer + "/")
        response = client.post(form.action, data={"username": username, "password": password})
        assert response.status_code == 302
        location = response.headers["location"]
        assert location.startswith(redirect + "?")
        query = parse_qs(urlsplit(location).query)
        assert query["state"] == [state]
        response = client.post(
            issuer + "/protocol/openid-connect/token",
            data={
                "grant_type": "authorization_code",
                "client_id": "qe-browser",
                "redirect_uri": redirect,
                "code": query["code"][0],
                "code_verifier": verifier,
            },
        )
        assert response.status_code == 200
        token: str = response.json()["access_token"]
        return token


def verify(directory: Path) -> None:
    config = dict(
        line.split("=", 1) for line in (directory / "compose.env").read_text().splitlines()
    )
    origin = "http://127.0.0.1:" + str(int(json.loads(config["QE_DEMO_API_PORT"])))
    issuer = (
        "http://127.0.0.1:" + str(int(json.loads(config["QE_DEMO_IDP_PORT"]))) + "/realms/qe-local"
    )
    credentials = json.loads((directory / "identity/credentials.json").read_text())
    tokens = {
        role: sign_in(issuer, origin, "demo-" + role, credentials["users"]["demo-" + role])
        for role in ["author", "executor", "admin"]
    }
    request = PublishRequest.model_validate_json(
        (directory / "definitions/publish.json").read_text()
    )
    published = publish_plan(origin, request, tokens["author"])
    replay = publish_plan(origin, request, tokens["author"])
    assert replay["created"] is False and replay["plan"] == published["plan"]
    with httpx.Client(base_url=origin, timeout=30, trust_env=False) as client:
        assert client.get("/ready").status_code == 200
        assert (
            client.post("/api/v1/plans/publish", json=request.model_dump(mode="json")).status_code
            == 401
        )

        def call(method: str, path: str, role: str = "author", **kwargs: Any) -> dict[str, Any]:
            headers = {"Authorization": "Bearer " + tokens[role], **kwargs.pop("headers", {})}
            response = client.request(method, path, headers=headers, **kwargs)
            assert response.status_code in {200, 201}, (
                f"{method} {path}: HTTP {response.status_code}"
            )
            result: dict[str, Any] = response.json()
            return result

        target = call(
            "POST",
            "/api/v1/projects/lumen-demo/targets",
            json={
                "asset_id": "LUMEN-DEMO-" + uuid4().hex[:12],
                "label": "Original fictional portfolio beacon",
                "target_type": "simulated_device",
            },
        )
        runs = []
        for suffix in ["A", "B", "OPERATOR"]:
            runs.append(
                call(
                    "POST",
                    "/api/v1/runs",
                    json={
                        "project_id": "lumen-demo",
                        "plan_version_id": published["plan"]["plan_version_id"],
                        "submission_id": str(uuid4()),
                        "environment": {
                            "profile_id": "lumen-lab",
                            "values": {
                                "build_id": "portfolio-build-" + suffix,
                                "platform": "simulated-device",
                            },
                        },
                        "targets": [
                            {
                                "target_id": target["target_id"],
                                "profile_id": "lumen-beacon",
                                "configuration": {
                                    "firmware": "fictional-fw-" + suffix,
                                    "board_revision": "A",
                                    "operating_mode": "simulation",
                                },
                            }
                        ],
                    },
                )
            )
        a, b, operator = runs
        path = "/api/v1/runs/" + a["run_id"]
        attempt = {
            "run_case_id": next(
                c["run_case_id"] for c in a["cases"] if c["case_id"] == "TC-DEVICE-01"
            ),
            "run_target_id": a["targets"][0]["run_target_id"],
            "expected_revision": 0,
            "outcome": "failed",
            "observation": "Original synthetic portfolio failure",
        }
        key = {"Idempotency-Key": str(uuid4())}
        first = call("POST", path + "/attempts", "executor", json=attempt, headers=key)
        assert call("POST", path + "/attempts", "executor", json=attempt, headers=key) == first
        clean_xml = (
            b'<testsuite><testcase name="synthetic"><properties>'
            b'<property name="qe.test_id" value="lumen-save-draft"/>'
            b"</properties></testcase></testsuite>"
        )
        imported = call(
            "POST",
            path + "/imports/junit",
            json=None,
            content=clean_xml,
            headers={"Content-Type": "application/xml", "Idempotency-Key": str(uuid4())},
            params={
                "expected_revision": 1,
                "framework": "pytest",
                "artifact_id": "PORTFOLIO-CLEAN",
                "run_target_id": a["targets"][0]["run_target_id"],
            },
        )
        assert imported["matched_count"] == 1 and imported["unresolved_count"] == 0
        failed = call(
            "POST",
            path + "/gate-evaluations",
            "admin",
            json={"expected_revision": 3},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert failed["outcome"] == "fail"
        attempt.update(
            expected_revision=3, outcome="passed", observation="Original synthetic passing retest"
        )
        call(
            "POST",
            path + "/attempts",
            "executor",
            json=attempt,
            headers={"Idempotency-Key": str(uuid4())},
        )
        passed = call(
            "POST",
            path + "/gate-evaluations",
            "admin",
            json={"expected_revision": 4},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert passed["outcome"] == "pass"
        coverage_gate = call(
            "POST",
            path + "/gate-evaluations",
            "admin",
            json={"expected_revision": 4, "policy_version": 2},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert coverage_gate["outcome"] == "pass"
        assert coverage_gate["coverage"]["totals"]["passed"] == 2
        assert coverage_gate["algorithm"] == "qe-gate-evaluation-v2"
        exported_legacy = fetch_gate(
            origin, UUID(a["run_id"]), UUID(failed["evaluation_id"]), tokens["author"]
        )
        assert exported_legacy["evaluation"] == failed
        exported_coverage = fetch_gate(
            origin, UUID(a["run_id"]), UUID(coverage_gate["evaluation_id"]), tokens["author"]
        )
        assert exported_coverage["evaluation"] == coverage_gate

        assert (
            call("GET", path + "/gate-evaluations/" + failed["evaluation_id"], "executor") == failed
        )
        report = cast(
            dict[str, Any], fetch_report(origin, UUID(a["run_id"]), tokens["executor"], 4)
        )
        assert report["totals"]["passed"] == 2
        old = cast(dict[str, Any], fetch_report(origin, UUID(a["run_id"]), tokens["executor"], 3))
        assert old["totals"]["failed"] == 1
        markdown = client.get(
            path + "/report?revision=4&format=markdown",
            headers={"Authorization": "Bearer " + tokens["executor"]},
        )
        assert markdown.status_code == 200 and report["input_digest"] in markdown.text
        unchanged = call("GET", "/api/v1/runs/" + b["run_id"])
        assert unchanged["revision"] == 0 and unchanged["environment"] != a["environment"]
        assert unchanged["plan_digest"] == a["plan_digest"]
        compared = call(
            "GET",
            "/api/v1/run-comparison",
            params={
                "left_run_id": a["run_id"],
                "right_run_id": b["run_id"],
                "left_revision": 4,
                "right_revision": 0,
            },
        )
        filtered = call(
            "GET",
            "/api/v1/projects/lumen-demo/runs",
            params={
                "build_id": "portfolio-build-B",
                "firmware": "fictional-fw-B",
                "target_asset_id": target["asset_id"],
                "status": "created",
            },
        )
        assert [item["run_id"] for item in filtered["items"]] == [b["run_id"]]
        assert compared["same_plan_version"]
        coverage = call("GET", path + "/coverage", params={"revision": 4})
        assert coverage["target_count"] == 1
        assert coverage["totals"]["passed"] == 2
        assert coverage["totals"]["not_run"] == 0

        comparison_export = client.get(
            "/api/v1/run-comparison/report",
            params={
                "left_run_id": a["run_id"],
                "right_run_id": b["run_id"],
                "left_revision": 4,
                "right_revision": 0,
                "format": "markdown",
            },
            headers={"Authorization": "Bearer " + tokens["author"]},
        )
        assert comparison_export.status_code == 200
        assert compared["input_digest"] in comparison_export.text

        assert compared["left"]["totals"]["passed"] == 2
        assert compared["right"]["totals"]["not_run"] == 2
        assert any(item["path"].endswith("/build_id") for item in compared["context_differences"])

    manifest = {
        "origin": origin,
        "run_a": a["run_id"],
        "run_b": b["run_id"],
        "operator_run": operator["run_id"],
        "failed_evaluation": failed["evaluation_id"],
        "passed_evaluation": passed["evaluation_id"],
        "report_digest": report["input_digest"],
    }
    with (directory / "verified-runs.json").open("w") as output:
        os.chmod(output.name, 0o600)
        output.write(json.dumps(manifest, indent=2) + "\n")
    print(
        "Verified publication/retry, two frozen contexts, manual retry/retest, JUnit, "
        "historical fail/pass gates and report exports."
    )
    print(f"Demo run links saved privately in {directory / 'verified-runs.json'}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".local/docker-demo"))
    args = parser.parse_args()
    try:
        verify(args.directory)
    except Exception as error:
        # OAuth errors/URLs may contain one-time codes. Do not print exception bodies.
        parser.exit(
            1,
            f"Demo verification failed ({type(error).__name__}); inspect service health. "
            "Synthetic partial history is retained.\n",
        )
