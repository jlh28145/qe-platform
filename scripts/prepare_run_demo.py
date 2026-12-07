"""Prepare an isolated, committed synthetic definition source for the two-run walkthrough."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path
from uuid import uuid4


def prepare(directory: Path) -> None:
    directory = directory.resolve()
    directory.mkdir(parents=True, mode=0o700, exist_ok=False)
    repository = directory / "source"
    repository.mkdir()
    root = Path(__file__).resolve().parents[1]
    shutil.copytree(root / "examples", repository / "examples")
    shutil.copyfile(root / "LICENSE", repository / "LICENSE")
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def git(*arguments: str) -> str:
        return subprocess.check_output(
            [
                "git",
                "-c",
                "core.hooksPath=" + os.devnull,
                "-c",
                "commit.gpgsign=false",
                "-c",
                "user.name=Synthetic QE Demo",
                "-c",
                "user.email=synthetic@example.invalid",
                "-C",
                str(repository),
                *arguments,
            ],
            env=environment,
            text=True,
            stderr=subprocess.PIPE,
        ).strip()

    git("init", "--template=", "--initial-branch=main")
    git("add", ".")
    git("commit", "-m", "Original fictional two-run context definitions")
    request = {
        "project_id": "lumen-demo",
        "plan_id": "smoke",
        "git_commit": git("rev-parse", "HEAD"),
        "submission_id": str(uuid4()),
    }
    config = {
        "lumen-demo": {
            "source_id": "lumen-run-demo",
            "repository": str(repository),
            "definitions_path": "examples",
        }
    }
    (directory / "publish.json").write_text(json.dumps(request, indent=2) + "\n")
    (directory / "env.sh").write_text(
        "export QE_PUBLICATION_SOURCES=" + shlex.quote(json.dumps(config)) + "\n"
    )
    print(
        f"Prepared committed fictional definitions. Source {directory / 'env.sh'}; "
        f"publish {directory / 'publish.json'}."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".local/run-demo"))
    args = parser.parse_args()
    try:
        prepare(args.directory)
    except FileExistsError:
        parser.exit(1, "Existing demo directory retained; reuse its env.sh and publish.json.\n")
