"""Add an exact UI callback to existing local Keycloak without resetting the realm."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx


def configure(directory: Path, issuer: str, origin: str) -> None:
    for value in (issuer, origin):
        url = urlsplit(value)
        if url.scheme != "http" or url.hostname != "127.0.0.1" or url.username or url.password:
            raise ValueError("this helper supports only loopback HTTP development services")
        if url.query or url.fragment:
            raise ValueError("query/fragment are unsupported")
    if urlsplit(origin).path or urlsplit(issuer).path != "/realms/qe-local":
        raise ValueError("use a plain API origin and the qe-local issuer")
    config = dict(
        line.split("=", 1)
        for line in (directory / "keycloak.env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    base = issuer.removesuffix("/realms/qe-local")
    callback = origin + "/ui/callback"
    with httpx.Client(timeout=15, trust_env=False) as client:
        response = client.post(
            base + "/realms/master/protocol/openid-connect/token",
            data={
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": config["KC_BOOTSTRAP_ADMIN_USERNAME"],
                "password": config["KC_BOOTSTRAP_ADMIN_PASSWORD"],
            },
        )
        if response.status_code != 200:
            raise RuntimeError("local provider admin authentication failed; no settings changed")
        headers = {"Authorization": "Bearer " + response.json()["access_token"]}
        clients = client.get(
            base + "/admin/realms/qe-local/clients",
            params={"clientId": "qe-browser"},
            headers=headers,
        )
        clients.raise_for_status()
        matches = clients.json()
        if len(matches) != 1:
            raise RuntimeError("expected exactly one qe-browser client")
        entry = matches[0]
        redirects = entry.get("redirectUris", [])
        origins = entry.get("webOrigins", [])
        attributes = entry.get("attributes", {})
        logout = origin + "/ui/signed-out"
        logout_uris = attributes.get("post.logout.redirect.uris", "").split("##")
        needs_logout = logout not in logout_uris
        if needs_logout:
            attributes["post.logout.redirect.uris"] = "##".join(
                [uri for uri in logout_uris if uri] + [logout]
            )
        if callback not in redirects or origin not in origins or needs_logout:
            if callback not in redirects:
                redirects.append(callback)
            if origin not in origins:
                origins.append(origin)
            response = client.put(
                base + "/admin/realms/qe-local/clients/" + entry["id"],
                headers=headers,
                json={"redirectUris": redirects, "webOrigins": origins, "attributes": attributes},
            )
            response.raise_for_status()
    # Keep the private import aligned for future local provider recreation.
    path = directory / "qe-local-realm.json"
    realm = json.loads(path.read_text())
    for entry in realm["clients"]:
        if entry["clientId"] == "qe-browser":
            if callback not in entry["redirectUris"]:
                entry["redirectUris"].append(callback)
            if origin not in entry["webOrigins"]:
                entry["webOrigins"].append(origin)
            attributes = entry.setdefault("attributes", {})
            logout_uris = attributes.get("post.logout.redirect.uris", "").split("##")
            if logout not in logout_uris:
                attributes["post.logout.redirect.uris"] = "##".join(
                    [uri for uri in logout_uris if uri] + [logout]
                )
    path.write_text(json.dumps(realm, indent=2) + "\n")
    print("Local qe-browser callback configured; existing users and realm data retained.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".local/identity"))
    parser.add_argument("--issuer", default="http://127.0.0.1:58080/realms/qe-local")
    parser.add_argument("--origin", default="http://127.0.0.1:8001")
    args = parser.parse_args()
    configure(args.directory, args.issuer, args.origin)
