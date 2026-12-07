# ADR-0013: Same-origin manual execution web app

Status: accepted for the next M1 increment, 2026-11-26.

## UI and delivery

Serve a small TypeScript DOM app from FastAPI at /ui/ and /runs/{run_id}/execute. React was
provisional in the review; this bounded screen uses native controls and no component framework.
The existing services remain authoritative for permissions, revisions, statuses and closure.
No plan authoring, run creation UI, evidence workflow or release-gate logic is added.

Use esbuild with a pinned npm lockfile. Node 22 is a build/test dependency; the runtime remains
the single Python API image. Docker builds browser assets in a separate stage. Local package
builds must run the web build first; wheel and sdist contain generated self-hosted assets.
Missing assets return an actionable 503, rather than silently serving a broken page.

## Identity boundary

Use maintained oidc-client-ts UserManager with authorization code and S256 PKCE, a generated
nonce, library state/response validation, and an exact /ui/callback URI. Full-page redirects
replace the Swagger popup. Request prompt=login for deliberate role switches. The private local
fixture gains only this exact callback; a loopback-only admin helper upgrades existing fixtures
and provider clients without recreating realms or resetting passwords. It never prints secrets.
Production identity still needs separately administered HTTPS callback/origin allowlists.

The callback uses fragment response mode to keep codes out of HTTP requests/access logs and
removes the fragment before processing so reload cannot reuse a code. Logout returns state
in the query; normalize that local callback to the manager's fragment response mode before
calling its validator. Missing/unknown logout state fails closed. Tokens and PKCE state
are scoped to sessionStorage, not localStorage; access tokens are never in URLs, output or HTML.
Standard provider logout includes an ID-token hint in the provider navigation URL; do not share
that address or browser traces. Application callbacks contain only opaque logout state. No automatic silent renewal is attempted: an expired token prompts explicit sign-in.
Application sign-out uses the provider end-session redirect and clears local tokens/drafts.
Account switching ends the current provider session before starting a fresh login. Exact logout
return addresses are allowlisted; this is not global revocation of previously issued access tokens.

Tradeoff: sessionStorage keeps tokens accessible to same-origin JavaScript. The UI uses only
textContent/DOM nodes for data, self-hosted scripts/styles, a restrictive CSP without inline
script, no arbitrary remote resources, no third-party analytics, no HTML interpretation of
notes and no cookie-authenticated API writes. Fetch omits cookies and sends bearer authorization.
Session cookies therefore do not authenticate mutations; an anti-CSRF cookie token is not added.
Production needs a wider session/logout, XSS, runtime privilege and deployment review.

## Delivery recovery and context

A new write receives one browser-generated UUID and the run's displayed revision. Until the
response is confirmed, keep the exact action/body/key in this tab's sessionStorage so a lost
response, reload or reauthentication can retry the original receipt without duplicate attempts.
Notes are thus private local draft data until resolved; explicit sign-out/discard clears them.
Do not put credentials in observations. Account switches cannot impersonate the original actor:
the server binds idempotency to verified issuer/subject and rejects changed-actor retries.

Pending input is locked while retrying. Known validation/conflict failures release the pending
delivery and retain visible input; a stale write requires an explicit refresh and review before
another submission. Network/ambiguous failures keep the original delivery for retry. A saved
receipt is acknowledged even if the subsequent read fails. Explicit discard warns that an
uncertain previous delivery may already exist. The API remains the concurrency boundary.

Show frozen environment and target configuration, pinned instructions/expected results and
server-ordered immutable history. Every device-run attempt requires explicit target selection
and confirmation. Statuses include text, controls have labels/keyboard focus, and the layout
adapts to narrow viewports. All roles can inspect authorized history; action controls follow
verified API permissions. Closing is confirmed, with cancellation reason required; closure
still means recording completeness, not a pass gate. Automated cases can receive manual
observations here but the screen clearly says it does not launch automation.

## References

- [OIDC client UserManager](https://authts.github.io/oidc-client-ts/classes/UserManager.html)
- [OIDC client settings](https://authts.github.io/oidc-client-ts/interfaces/UserManagerSettings.html)
- [Keycloak Admin REST API](https://www.keycloak.org/docs-api/latest/rest-api/)
