"""Prepare private, isolated Docker demo inputs; never overwrite an existing demo."""

import argparse
import json
import os
import secrets
from pathlib import Path

from prepare_identity import prepare as prepare_identity
from prepare_run_demo import prepare as prepare_source

PROXY_CONFIG = """events {}
http {
  access_log off;
  error_log /dev/null crit;
  client_max_body_size 2m;
  server {
    listen 8001;
    location / {
      proxy_pass http://127.0.0.1:8000;
      proxy_set_header Host $http_host;
      proxy_set_header X-Forwarded-For "";
      proxy_set_header X-Forwarded-Proto "";
      proxy_read_timeout 60s;
    }
  }
}
"""


def prepare(directory: Path, api_port: int, idp_port: int) -> None:
    if api_port == idp_port or not all(1024 <= port <= 65535 for port in (api_port, idp_port)):
        raise ValueError("choose two distinct unprivileged ports")
    directory = directory.resolve()
    if any(char in str(directory) for char in '$\n\r"\\'):
        raise ValueError("demo directory contains unsupported Compose environment characters")
    directory.mkdir(parents=True, mode=0o700, exist_ok=False)
    prepare_identity(directory / "identity", idp_port, api_port)
    prepare_source(directory / "definitions")
    password = secrets.token_hex(24)
    sources = {
        "lumen-demo": {
            "source_id": "lumen-run-demo",
            "repository": "/demo/source",
            "definitions_path": "examples",
        }
    }
    settings = {
        "QE_DEMO_DIRECTORY": str(directory),
        "QE_DEMO_API_PORT": str(api_port),
        "QE_DEMO_IDP_PORT": str(idp_port),
        "QE_DEMO_UID": str(os.getuid()),
        "QE_DEMO_GID": str(os.getgid()),
        "QE_DEMO_DB_PASSWORD": password,
    }
    with (directory / "compose.env").open("x") as output:
        os.chmod(output.name, 0o600)
        for key, value in settings.items():
            output.write(f'{key}="{value}"\n')
    with (directory / "api.env").open("x") as output:
        os.chmod(output.name, 0o600)
        output.write(
            f"QE_DATABASE_URL=postgresql+psycopg://qe_demo:{password}@postgres:5432/qe_demo\n"
        )
        output.write("QE_AUTH_ENABLED=true\nQE_AUTH_ENVIRONMENT=development\n")
        output.write(f"QE_AUTH_ISSUER=http://127.0.0.1:{idp_port}/realms/qe-local\n")
        output.write("QE_AUTH_AUDIENCE=qe-api\n")
        output.write("QE_PUBLICATION_SOURCES='" + json.dumps(sources) + "'\n")
    with (directory / "nginx.conf").open("x") as output:
        os.chmod(output.name, 0o600)
        output.write(PROXY_CONFIG)
    print(f"Prepared isolated demo in {directory}; credentials were not printed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".local/docker-demo"))
    parser.add_argument("--api-port", type=int, default=58101)
    parser.add_argument("--idp-port", type=int, default=58180)
    args = parser.parse_args()
    try:
        prepare(args.directory, args.api_port, args.idp_port)
    except (ValueError, FileExistsError) as error:
        parser.exit(1, f"{error}; existing demo inputs are retained.\n")
