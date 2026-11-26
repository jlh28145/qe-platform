from pathlib import Path

import pytest
from conftest import git
from pydantic import ValidationError

from qe_platform.plans.contracts import GitSource, PublicationError
from qe_platform.plans.git_source import GitDefinitions


def reader(repository: Path) -> GitDefinitions:
    return GitDefinitions(GitSource(source_id="synthetic", repository=repository))


def test_pinned_tree_ignores_worktree_and_replacements(definition_repo: tuple[Path, str]) -> None:
    repository, first = definition_repo
    original = reader(repository).read(first).cases["TC-SOFT-01"].title
    path = repository / "examples/TC-SOFT-01.yaml"
    path.write_text(path.read_text().replace(original, "Changed fictional scenario"))
    assert reader(repository).read(first).cases["TC-SOFT-01"].title == original
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Revise fictional case")
    second = git(repository, "rev-parse", "HEAD")
    git(repository, "replace", first, second)
    assert reader(repository).read(first).cases["TC-SOFT-01"].title == original
    assert reader(repository).read(second).cases["TC-SOFT-01"].title != original


@pytest.mark.parametrize("commit", ["HEAD", "--help", "a" * 12, "0" * 40])
def test_exact_commit_required(definition_repo: tuple[Path, str], commit: str) -> None:
    repository, _ = definition_repo
    with pytest.raises(PublicationError) as error:
        reader(repository).read(commit)
    assert error.value.code == "SOURCE_COMMIT_UNAVAILABLE"


def test_blob_is_not_commit(definition_repo: tuple[Path, str]) -> None:
    repository, commit = definition_repo
    blob = git(repository, "rev-parse", commit + ":examples/smoke.yaml")
    with pytest.raises(PublicationError, match="commit"):
        reader(repository).read(blob)


@pytest.mark.parametrize("kind", ["symlink", "submodule", "duplicate", "oversize", "unsafe_yaml"])
def test_unsafe_or_invalid_git_tree(definition_repo: tuple[Path, str], kind: str) -> None:
    repository, first = definition_repo
    if kind == "symlink":
        (repository / "examples/linked.yaml").symlink_to("/etc/passwd")
    elif kind == "submodule":
        git(repository, "update-index", "--add", "--cacheinfo", "160000", first, "examples/nested")
    elif kind == "duplicate":
        (repository / "examples/duplicate.yaml").write_bytes(
            (repository / "examples/TC-SOFT-01.yaml").read_bytes()
        )
    elif kind == "oversize":
        (repository / "examples/large.yaml").write_bytes(b"x" * 1_000_001)
    else:
        (repository / "examples/unsafe.yaml").write_text("!!python/object/apply:os.system [false]")
    if kind != "submodule":
        git(repository, "add", ".")
    git(repository, "commit", "-m", "Invalid synthetic definitions for negative test")
    with pytest.raises(PublicationError):
        reader(repository).read(git(repository, "rev-parse", "HEAD"))


@pytest.mark.parametrize("prefix", ["../outside", "/absolute", ".", "examples/../other", "a//b"])
def test_definition_prefix_is_restricted(prefix: str) -> None:
    with pytest.raises(ValidationError):
        GitSource(source_id="synthetic", repository=Path("."), definitions_path=prefix)


def test_sha256_repository(tmp_path: Path) -> None:
    import shutil

    repository = tmp_path / "sha256-definitions"
    repository.mkdir()
    git(repository, "init", "--object-format=sha256", "--initial-branch=main", "--template=")
    shutil.copytree(Path(__file__).resolve().parents[1] / "examples", repository / "examples")
    git(repository, "add", ".")
    git(repository, "commit", "-m", "Original synthetic SHA-256 definitions")
    commit = git(repository, "rev-parse", "HEAD")
    assert len(commit) == 64
    assert len(reader(repository).read(commit).cases) == 2


def test_yaml_aliases_rejected_before_expansion() -> None:
    from qe_platform.catalog.service import validate_documents

    with pytest.raises(ValueError, match="aliases"):
        validate_documents([("synthetic.yaml", b"kind: &kind case\nrepeated: *kind")])
