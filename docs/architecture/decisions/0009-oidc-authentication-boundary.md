# ADR-0009: Keycloak access tokens and project-scoped authorization

Status: Accepted for the first M1 increment, 2026-11-14.
Supersedes the health-only spike in ADR-0008 for identity endpoints; confirms the provider
direction of ADR-0007. Other M0 decisions remain in force.

## Decision

Use an optional local Keycloak 26.8.2 instance with generated synthetic credentials and an
isolated H2 development volume. Deployment uses a separately configured HTTPS provider;
start-dev is never a production topology. No local password database or API demo bypass.

Public browser client qe-browser uses authorization-code + S256 PKCE, exact redirect URI and
exact web origin. Direct grants, implicit flow and browser service accounts are disabled.
Confidential qe-ci uses client credentials only. qe-api is the access-token audience. The realm
explicitly maps subject, audience and client roles instead of depending on built-in scope defaults.
Provider admins assign `PROJECT:ROLE` client roles; clients cannot submit their own membership.

The API verifies RS256 signatures through PyJWT/cryptography, exact issuer/audience, required
subject/expiry/issued-at, token type Bearer and allowlisted authorized client. It fetches keys
only from the operator-configured Keycloak certificate endpoint. Key IDs select keys, not URLs.
Five-minute JWKS caching and refresh on unknown keys support rotation. Invalid tokens produce
401, insufficient membership/capability 403 and unavailable verification 503. Errors do not
return tokens, credentials or transport diagnostics. M0 health/readiness semantics stay intact.

Principals carry subject + issuer for future durable attribution. Project roles are scoped by
resource_access.qe-api.roles. CI must have a ci_ingest project grant and attempts:ingest scope;
human roles never escalate a service account. No claimed actor in a payload is authoritative.
Read-only identity and capability endpoints make this verifiable without inventing publication
or execution mutations. Tests install a protected write route only in their own app instance.
Upcoming application services must call the same policy at their write boundary.

## Browser and deployment consequences

Swagger is the development sign-in client. Bearer tokens stay in page memory; the API does not
issue session cookies. Before the manual UI, select a maintained browser OIDC/session library,
validate state/nonce/logout and XSS defenses, and add CSRF protection if cookies authenticate
writes. No production-ready browser login is claimed.

Local fixtures require explicit generation plus the Compose identity profile. File permissions
and ignore rules exclude credentials from Git and container contexts. Development auth checks
client and host loopback; production rejects HTTP and loopback issuers. Provider secrets and
role changes are managed at the provider. Revocation is bounded by access-token expiry, not
instantaneous. The API does not yet implement credential administration or refresh-token storage.

## Alternatives and limits

A bespoke password store adds risk and operations. A header-based demo bypass would not prove
the deployment boundary. A mandatory cloud provider adds evaluator accounts; a local provider
avoids that dependency while exercising real protocol flows. The chosen provider-specific
role schema and certificate path are explicit adapter decisions; a different OIDC provider
needs a reviewed mapping adapter, not merely an issuer change.

The optional provider adds one service only when requested. Existing DB data and M0 schema
are unchanged. Plan publication, run creation, attempts, execution UI and evidence are not part
of this increment.

## Sources

- [Keycloak container configuration/import](https://www.keycloak.org/server/containers)
- [Keycloak OIDC endpoints](https://www.keycloak.org/securing-apps/oidc-layers)
- [Keycloak role and client scope management](https://www.keycloak.org/docs/latest/server_admin/index.html)
- [Subject mapper behavior](https://www.keycloak.org/admin-api/protocol-mappers)
- [PyJWT verification and JWKS API](https://pyjwt.readthedocs.io/en/stable/api.html)
