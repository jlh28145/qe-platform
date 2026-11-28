import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from qe_platform.catalog.models import Case
from qe_platform.catalog.service import validate_tree
from qe_platform.cli import app
from qe_platform.ingestion.junit import JUnitError, inspect_junit

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def cases() -> list[Case]:
    catalog = validate_tree(EXAMPLES)
    return [catalog.cases[key] for key in catalog.plans["smoke"].case_ids]


def xml_entry(identity: str = "lumen-save-draft", result: str = "", name: str = "renamed") -> str:
    return (
        f'<testcase name="{name}" classname="fictional.module"><properties>'
        f'<property name="qe.test_id" value="{identity}"/></properties>{result}</testcase>'
    )


def report(*entries: str) -> bytes:
    return (
        '<testsuites><testsuite name="synthetic">' + "".join(entries) + "</testsuite></testsuites>"
    ).encode()


def test_original_report_preview_retains_all_unresolved_entries() -> None:
    result = inspect_junit((EXAMPLES / "junit-preview/lumen.xml").read_bytes(), cases(), "pytest")
    assert result.preview_only and result.entry_count == 3
    assert result.matched_count == 1 and result.unresolved_count == 2
    assert [entry.issue for entry in result.entries] == [None, "unmapped", "missing_stable_id"]
    assert result.entries[0].case_id == "TC-SOFT-01"
    assert result.entries[0].duration_seconds == "0.004200"
    assert [entry.outcome for entry in result.entries] == ["passed", "failed", "skipped"]
    assert [entry.source_index for entry in result.entries] == [1, 2, 3]


def test_names_and_paths_never_infer_or_change_mapping() -> None:
    a = inspect_junit(report(xml_entry(name="old_path")), cases(), "pytest")
    b = inspect_junit(
        report(xml_entry(name="new_path")).replace(b"fictional.module", b"changed.path"),
        cases(),
        "pytest",
    )
    assert a.entries[0].case_id == b.entries[0].case_id == "TC-SOFT-01"
    assert a.report_digest != b.report_digest and a.mapping_digest == b.mapping_digest
    no_id = inspect_junit(report('<testcase name="lumen-save-draft"/>'), cases(), "pytest")
    assert no_id.entries[0].issue == "missing_stable_id"
    assert (
        inspect_junit(report(xml_entry()), cases(), "other-framework").entries[0].issue
        == "unmapped"
    )
    assert (
        inspect_junit(
            report(xml_entry()), [case for case in cases() if case.test_type == "manual"], "pytest"
        )
        .entries[0]
        .issue
        == "unmapped"
    )


def test_duplicate_report_ids_and_ambiguous_selected_mappings_are_unresolved() -> None:
    duplicate = inspect_junit(report(xml_entry(), xml_entry()), cases(), "pytest")
    assert duplicate.matched_count == 0
    assert all(entry.issue == "duplicate_test_id" for entry in duplicate.entries)
    selected = cases()
    selected.append(
        next(case for case in selected if case.automation).model_copy(
            update={"id": "TC-OTHER-SYNTHETIC"}
        )
    )
    ambiguous = inspect_junit(report(xml_entry()), selected, "pytest")
    assert ambiguous.entries[0].issue == "ambiguous_mapping"
    assert (
        ambiguous.mapping_digest
        != inspect_junit(report(xml_entry()), cases(), "pytest").mapping_digest
    )


@pytest.mark.parametrize("identity", ["", "a/b", " spaced ", "x" * 81])
def test_invalid_stable_ids_are_retained_without_mapping(identity: str) -> None:
    result = inspect_junit(report(xml_entry(identity)), cases(), "pytest")
    assert result.entries[0].issue == "invalid_stable_id"
    assert result.matched_count == 0


def test_duplicate_properties_do_not_silently_choose_an_identity() -> None:
    entry = xml_entry().replace(
        "</properties>", '<property name="qe.test_id" value="other"/></properties>'
    )
    assert inspect_junit(report(entry), cases(), "pytest").entries[0].issue == "invalid_stable_id"


@pytest.mark.parametrize(
    "data",
    [
        b'<!DOCTYPE testsuite [<!ENTITY x "expansion">]><testsuite>&x;</testsuite>',
        b'<!DOCTYPE testsuite SYSTEM "file:///etc/passwd"><testsuite/>',
        b'<!DOCTYPE testsuite SYSTEM "https://example.invalid/secret"><testsuite/>',
        '<!DOCTYPE testsuite [<!ENTITY x "boom">]><testsuite>&x;</testsuite>'.encode("utf-16"),
        b"<testsuite><testcase>",
    ],
)
def test_forbidden_or_malformed_xml_has_safe_errors(data: bytes) -> None:
    with pytest.raises(JUnitError) as error:
        inspect_junit(data, cases(), "pytest")
    assert error.value.code == "JUNIT_INVALID_XML"
    assert "passwd" not in str(error.value) and "secret" not in str(error.value)


@pytest.mark.parametrize(
    "data,code",
    [
        (b"<html/>", "JUNIT_INVALID_STRUCTURE"),
        (b"<testsuites><testcase/></testsuites>", "JUNIT_INVALID_STRUCTURE"),
        (b"<testsuite><unknown><testcase/></unknown></testsuite>", "JUNIT_INVALID_STRUCTURE"),
        (
            b'<testsuite xmlns:xi="http://www.w3.org/2001/XInclude"><xi:include href="file:///etc/passwd"/></testsuite>',
            "JUNIT_UNSUPPORTED_XML",
        ),
        (b"", "JUNIT_SIZE_LIMIT"),
        (b"X" * 1_000_001, "JUNIT_SIZE_LIMIT"),
        (
            b"<testsuite>" + b"<nested>" * 33 + b"</nested>" * 33 + b"</testsuite>",
            "JUNIT_COMPLEXITY_LIMIT",
        ),
    ],
)
def test_report_structure_and_resource_limits(data: bytes, code: str) -> None:
    with pytest.raises(JUnitError) as error:
        inspect_junit(data, cases(), "pytest")
    assert error.value.code == code


@pytest.mark.parametrize("duration", ["NaN", "Infinity", "-1", "not-a-number", "1" * 101])
def test_invalid_durations_are_not_coerced(duration: str) -> None:
    data = report(xml_entry().replace("<testcase ", f'<testcase time="{duration}" '))
    with pytest.raises(JUnitError) as error:
        inspect_junit(data, cases(), "pytest")
    assert error.value.code == "JUNIT_INVALID_DURATION"


def test_outcomes_do_not_trust_report_totals_and_diagnostics_are_bounded() -> None:
    result = inspect_junit(
        report(xml_entry(result='<error message="synthetic error"/>')), cases(), "pytest"
    )
    assert result.entries[0].failure_kind == "error" and result.entries[0].outcome == "failed"
    data = report(
        xml_entry(
            result='<failure message="'
            + "x" * 3000
            + '"/><system-out>DO NOT ECHO THIS LOG</system-out>'
        )
    )
    result = inspect_junit(data, cases(), "pytest")
    assert result.entries[0].metadata_truncated
    assert len(result.entries[0].message) == 2000
    assert "DO NOT ECHO" not in result.model_dump_json()
    with pytest.raises(JUnitError, match="both skipped and failed"):
        inspect_junit(report(xml_entry(result="<skipped/><failure/>")), cases(), "pytest")
    empty = inspect_junit(b'<testsuite tests="999" failures="0"/>', cases(), "pytest")
    assert empty.entry_count == empty.matched_count == 0


def test_namespace_and_nested_suites_preserve_order() -> None:
    data = (
        '<testsuites xmlns="urn:synthetic-junit"><testsuite>'
        + xml_entry("first")
        + "<testsuite>"
        + xml_entry("second")
        + "</testsuite></testsuite></testsuites>"
    ).encode()
    result = inspect_junit(data, cases(), "pytest")
    assert [entry.stable_test_id for entry in result.entries] == ["first", "second"]


def test_entry_limit_and_node_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("qe_platform.ingestion.junit.MAX_ENTRIES", 1)
    with pytest.raises(JUnitError) as error:
        inspect_junit(report(xml_entry(), xml_entry()), cases(), "pytest")
    assert error.value.code == "JUNIT_ENTRY_LIMIT"
    monkeypatch.setattr("qe_platform.ingestion.junit.MAX_NODES", 1)
    with pytest.raises(JUnitError) as error:
        inspect_junit(report(xml_entry()), cases(), "pytest")
    assert error.value.code == "JUNIT_COMPLEXITY_LIMIT"


def test_cli_preview_has_no_database_dependency(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("QE_DATABASE_URL", "invalid://never-connect")
    command = [
        "inspect-junit",
        str(EXAMPLES / "junit-preview/lumen.xml"),
        str(EXAMPLES),
        "smoke",
        "--framework",
        "pytest",
    ]
    result = CliRunner().invoke(app, command)
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["preview_only"] and payload["matched_count"] == 1
    bad = tmp_path / "bad.xml"
    bad.write_text('<!DOCTYPE testsuite SYSTEM "file:///PRIVATE-SYNTHETIC"><testsuite/>')
    command[1] = str(bad)
    result = CliRunner().invoke(app, command)
    assert result.exit_code == 1 and "JUNIT_INVALID_XML" in result.output
    assert "PRIVATE-SYNTHETIC" not in result.output
