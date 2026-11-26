"""Read a pinned, allowlisted Git tree without checkout, hooks, filters or network."""

import os
import re
import subprocess

from qe_platform.catalog.service import Catalog, validate_documents
from qe_platform.plans.contracts import GitSource, PublicationError


class GitDefinitions:
    def __init__(self, source: GitSource) -> None:
        self.source = source
        self.repository = source.repository.resolve()

    def _git(self, *arguments: str) -> bytes:
        environment = {
            key: value for key, value in os.environ.items() if not key.startswith("GIT_")
        }
        environment.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_TERMINAL_PROMPT="0",
            GIT_NO_REPLACE_OBJECTS="1",
            GIT_NO_LAZY_FETCH="1",
            GIT_LITERAL_PATHSPECS="1",
        )
        try:
            result = subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=" + os.devnull,
                    "-c",
                    "core.fsmonitor=false",
                    "-c",
                    "protocol.allow=never",
                    "-C",
                    str(self.repository),
                    *arguments,
                ],
                env=environment,
                capture_output=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PublicationError(
                503, "SOURCE_UNAVAILABLE", "Configured Git source unavailable"
            ) from exc
        if result.returncode:
            raise PublicationError(
                422, "SOURCE_COMMIT_UNAVAILABLE", "Pinned Git tree is unavailable"
            )
        return result.stdout

    def read(self, commit: str) -> Catalog:
        if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit):
            raise PublicationError(
                422, "SOURCE_COMMIT_UNAVAILABLE", "A full commit OID is required"
            )
        root = self._git("rev-parse", "--show-toplevel").decode().strip()
        if os.path.realpath(root) != str(self.repository):
            raise PublicationError(503, "SOURCE_UNAVAILABLE", "Configure the Git repository root")
        if self._git("cat-file", "-t", commit).strip() != b"commit":
            raise PublicationError(422, "SOURCE_COMMIT_UNAVAILABLE", "OID must identify a commit")
        entries = self._git(
            "ls-tree",
            "-r",
            "-l",
            "-z",
            "--full-tree",
            commit,
            "--",
            self.source.definitions_path + "/",
        ).split(b"\0")
        if len(entries) > 5001:
            raise PublicationError(422, "DEFINITION_LIMIT", "Definition tree exceeds 5000 entries")
        documents = []
        total_size = 0
        for entry in entries:
            if not entry:
                continue
            metadata, raw_path = entry.split(b"\t", 1)
            mode, kind, oid, size = metadata.split()
            if mode not in {b"100644", b"100755"} or kind != b"blob":
                raise PublicationError(
                    422, "UNSAFE_DEFINITION", "Symlinks and submodules are forbidden"
                )
            try:
                path = raw_path.decode("utf-8")
            except UnicodeError as exc:
                raise PublicationError(
                    422, "DEFINITION_INVALID", "Definition paths must be UTF-8"
                ) from exc
            if not path.endswith((".yaml", ".yml")):
                continue
            total_size += int(size)
            if int(size) > 1_000_000 or total_size > 10_000_000:
                raise PublicationError(422, "DEFINITION_LIMIT", "Definitions exceed size limits")
            documents.append((path, self._git("cat-file", "blob", oid.decode("ascii"))))
        try:
            return validate_documents(documents)
        except ValueError as exc:
            raise PublicationError(
                422, "DEFINITION_INVALID", "Invalid pinned definitions", str(exc)
            ) from exc
