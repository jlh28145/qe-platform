"""Bounded JUnit parsing and explicit selected-case mapping, with no database effects."""

import hashlib
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import BaseModel, Field

from qe_platform.catalog.models import Case
from qe_platform.contexts.canonical import context_bytes, digest

MAX_BYTES = 1_000_000
MAX_ENTRIES = 5_000
MAX_NODES = 50_000
MAX_DEPTH = 32
STABLE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")


class JUnitError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


class InspectedEntry(BaseModel):
    source_index: int
    name: str
    classname: str
    stable_test_id: str | None
    outcome: Literal["passed", "failed", "skipped"]
    failure_kind: Literal["failure", "error"] | None
    message: str
    duration_seconds: str | None
    case_id: str | None = None
    issue: (
        Literal[
            "missing_stable_id",
            "invalid_stable_id",
            "duplicate_test_id",
            "unmapped",
            "ambiguous_mapping",
        ]
        | None
    ) = None
    metadata_truncated: bool = False


class JUnitInspection(BaseModel):
    preview_only: Literal[True] = True
    algorithm: Literal["qe-junit-preview-v1"] = "qe-junit-preview-v1"
    report_digest: str
    framework: str
    mapping_digest: str
    entry_count: int
    matched_count: int
    unresolved_count: int
    entries: list[InspectedEntry] = Field(default_factory=list)


def tag(element: Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def bounded_tree(root: Element) -> list[Element]:
    stack = [(root, 1)]
    count = 0
    all_cases = []
    while stack:
        element, depth = stack.pop()
        count += 1
        if count > MAX_NODES or depth > MAX_DEPTH:
            raise JUnitError("JUNIT_COMPLEXITY_LIMIT", "Report structure exceeds parser limits")
        if element.tag.startswith("{http://www.w3.org/2001/XInclude}"):
            raise JUnitError("JUNIT_UNSUPPORTED_XML", "XML inclusion is unsupported")
        if tag(element) == "testcase":
            all_cases.append(element)
            if len(all_cases) > MAX_ENTRIES:
                raise JUnitError("JUNIT_ENTRY_LIMIT", "Report contains too many test entries")
        stack.extend((child, depth + 1) for child in element)
    return all_cases


def report_cases(data: bytes) -> list[Element]:
    if not data or len(data) > MAX_BYTES:
        raise JUnitError("JUNIT_SIZE_LIMIT", "Report must contain 1 to 1000000 bytes")
    try:
        root = fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (DefusedXmlException, ParseError, ValueError) as exc:
        raise JUnitError(
            "JUNIT_INVALID_XML", "Report XML is invalid or contains forbidden declarations"
        ) from exc
    if tag(root) not in {"testsuite", "testsuites"}:
        raise JUnitError("JUNIT_INVALID_STRUCTURE", "Expected a testsuite or testsuites root")
    all_cases = bounded_tree(root)
    selected: list[Element] = []

    def visit(suite: Element) -> None:
        for child in suite:
            if tag(child) == "testcase" and tag(suite) == "testsuite":
                selected.append(child)
            elif tag(child) == "testsuite":
                visit(child)

    visit(root)
    if len(selected) != len(all_cases):
        raise JUnitError(
            "JUNIT_INVALID_STRUCTURE", "Test entries must be direct children of suites"
        )
    return selected


@dataclass(frozen=True)
class StableIdentity:
    value: str | None
    invalid: bool = False


def stable_identity(element: Element) -> StableIdentity:
    values = [
        prop.get("value", prop.text or "")
        for properties in element
        if tag(properties) == "properties"
        for prop in properties
        if tag(prop) == "property" and prop.get("name") == "qe.test_id"
    ]
    if not values:
        return StableIdentity(None)
    if len(values) != 1 or not STABLE_ID.fullmatch(values[0]):
        return StableIdentity(None, True)
    return StableIdentity(values[0])


def parse_entry(element: Element, index: int, identity: StableIdentity) -> InspectedEntry:
    results = [child for child in element if tag(child) in {"failure", "error", "skipped"}]
    skipped = any(tag(child) == "skipped" for child in results)
    failures = [child for child in results if tag(child) in {"failure", "error"}]
    if skipped and failures:
        raise JUnitError("JUNIT_INVALID_OUTCOME", "An entry cannot be both skipped and failed")
    duration = element.get("time")
    if duration is not None:
        try:
            number = Decimal(duration)
            if not number.is_finite() or number < 0 or len(duration) > 100:
                raise ValueError
        except (InvalidOperation, ValueError) as exc:
            raise JUnitError(
                "JUNIT_INVALID_DURATION", "Duration must be a finite nonnegative decimal"
            ) from exc
    failure = next(
        (item for item in failures if tag(item) == "error"), failures[0] if failures else None
    )
    kind: Literal["failure", "error"] | None = None
    if failure is not None:
        kind = "error" if any(tag(item) == "error" for item in failures) else "failure"
    message = (failure.get("message") or ("JUnit " + str(kind))) if failure is not None else ""
    name, classname = element.get("name", ""), element.get("classname", "")
    return InspectedEntry(
        source_index=index,
        name=name[:500],
        classname=classname[:500],
        stable_test_id=identity.value,
        outcome="failed" if failures else "skipped" if skipped else "passed",
        failure_kind=kind,
        message=message[:2000],
        duration_seconds=duration,
        metadata_truncated=len(name) > 500 or len(classname) > 500 or len(message) > 2000,
    )


def inspect_junit(data: bytes, cases: list[Case], framework: str) -> JUnitInspection:
    if not STABLE_ID.fullmatch(framework):
        raise JUnitError("JUNIT_INVALID_FRAMEWORK", "Provide an explicit safe framework identifier")
    elements = report_cases(data)
    identities = [stable_identity(element) for element in elements]
    repeated = Counter(item.value for item in identities if item.value is not None)
    mappings: dict[str, list[str]] = defaultdict(list)
    for case in cases:
        if (
            case.test_type == "automated"
            and case.automation
            and case.automation.framework == framework
        ):
            mappings[case.automation.test_id].append(case.id)
    entries = []
    for index, (element, identity) in enumerate(zip(elements, identities, strict=True), start=1):
        entry = parse_entry(element, index, identity)
        if identity.invalid:
            entry.issue = "invalid_stable_id"
        elif identity.value is None:
            entry.issue = "missing_stable_id"
        elif repeated[identity.value] > 1:
            entry.issue = "duplicate_test_id"
        elif not mappings[identity.value]:
            entry.issue = "unmapped"
        elif len(mappings[identity.value]) != 1:
            entry.issue = "ambiguous_mapping"
        else:
            entry.case_id = mappings[identity.value][0]
        entries.append(entry)
    matched = sum(entry.case_id is not None for entry in entries)
    return JUnitInspection(
        report_digest="sha256:" + hashlib.sha256(data).hexdigest(),
        framework=framework,
        mapping_digest=digest(
            context_bytes(
                {
                    "algorithm": "qe-automation-map-v1",
                    "framework": framework,
                    "cases": [
                        case.model_dump(mode="json", include={"id", "test_type", "automation"})
                        for case in sorted(cases, key=lambda case: case.id)
                    ],
                }
            )
        ),
        entry_count=len(entries),
        matched_count=matched,
        unresolved_count=len(entries) - matched,
        entries=entries,
    )
