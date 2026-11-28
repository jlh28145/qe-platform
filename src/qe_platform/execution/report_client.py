"""Authenticated read-only report client. Tokens never become CLI arguments."""

import ipaddress
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import UUID

from qe_platform.execution.reports import RunReport, validated_report


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: object, code: int, msg: str, headers: object, newurl: str
    ) -> None:
        return None


def validate_api_credentials(api_url: str, token: str) -> None:
    url = urlsplit(api_url)
    local = url.hostname == "localhost"
    try:
        local = local or ipaddress.ip_address(url.hostname or "").is_loopback
    except ValueError:
        pass
    if (
        not url.hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.path not in {"", "/"}
        or url.scheme not in {"http", "https"}
        or (url.scheme == "http" and not local)
    ):
        raise ValueError(
            "Use an HTTPS API origin or loopback HTTP origin without credentials or paths"
        )
    _ = url.port
    if not token.strip() or "\n" in token or "\r" in token:
        raise ValueError("Set QE_ACCESS_TOKEN to a valid access token")


def fetch_report(api_url: str, run_id: UUID, token: str, revision: int | None) -> dict[str, object]:
    validate_api_credentials(api_url, token)
    if revision is not None and not 0 <= revision <= 2147483647:
        raise ValueError("Revision is outside the supported range")
    endpoint = api_url.rstrip("/") + f"/api/v1/runs/{run_id}/summary"
    if revision is not None:
        endpoint += "?" + urlencode({"revision": revision})
    request = Request(
        endpoint, headers={"Authorization": "Bearer " + token, "Accept": "application/json"}
    )
    try:
        with build_opener(NoRedirects()).open(request, timeout=15) as response:
            body = response.read(10_000_001)
        if len(body) > 10_000_000:
            raise ValueError("Report exceeds the CLI download limit")
        report = RunReport.model_validate(json.loads(body))
    except HTTPError as exc:
        raise ValueError(
            f"Report request failed with HTTP {exc.code}; check access and revision"
        ) from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise ValueError(
            "Could not fetch a valid report; check the API and authentication"
        ) from exc
    if report.run.run_id != run_id or (revision is not None and report.run.revision != revision):
        raise ValueError("API returned a different run or revision")
    return validated_report(report.model_dump(mode="json"))
