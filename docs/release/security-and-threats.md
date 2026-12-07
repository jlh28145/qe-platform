# MVP security boundary and remaining production work

This is an independent local-team MVP and portfolio demo, not a production security certification.
Only original fictional fixtures belong in this repository. Never commit private `.env`, identity
imports/passwords, database dumps, browser storage, real evidence or employer material.

| Boundary/threat | Implemented control | Limit |
|---|---|---|
| Forged human/CI identity | Verify RS256 signature, fixed issuer/audience, expiry/issued-at, allowed clients; derive project permissions from verified claims | Provider and its clocks/keys are trusted; no production provider is provisioned |
| Anonymous/cross-project writes or reads | Server authorization on protected routes; independent authorization for comparison inputs | Browser visibility is convenience, not enforcement; authorization lasts for a token's validity |
| Production demo bypass | No bypass identity; development requires loopback issuer/host/client boundary; production requires non-loopback HTTPS issuer | Local Docker proxy/private network and Docker administrators are trusted operators |
| Tampering with historical results | Append-only ledgers/receipts, canonical digest/identity checks, update/delete/truncate guards, destructive downgrade refusal | Database owner can disable triggers/drop objects; runtime-role separation remains production work |
| Concurrent/uncertain writes | Parent locks, revision preconditions, actor-bound idempotency, atomic import receipts | Keep the original delivery key/body; a deliberately new key represents a new action |
| Unsafe Git/YAML | Allowlisted local roots, full commit IDs, no checkout/hooks/filters/network, size bounds, safe loader, duplicate/alias/symlink rejection | Source maintainers/reviewed Git are trusted; no remote authoring upload service |
| XML/report abuse | Bounded defused XML parsing, stable explicit identity mapping, preserved unresolved entries | No arbitrary test discovery or ZIP ingestion |
| Evidence URLs/secrets | Typed safe references, no URL retrieval, bounded native clocks/context schemas, best-effort nested credential-key heuristic, redaction guidance | Secret values under neutral keys are not detected; heuristic false positives are possible. Availability/checksums are unverified external metadata; raw uploads are not implemented |
| Browser/XSS or unsafe exports | Same-origin CSP, DOM text rendering, escaped Markdown/fences, authenticated no-store/nosniff attachments | Exported project reports are sensitive and have no independent cryptographic signature |
| Credential forwarding | CLI HTTPS/loopback origins, URL credential/path rejection, redirect refusal, bounded downloads; browser private downloads reject redirects | Operator credential environment/proxy/OS are trusted; no general secret manager |
| OAuth/query leakage in diagnostics | JSON route-template logs only; no raw paths/queries/headers/bodies; supplied servers disable access logging | Configure external proxy/platform logging separately; never publish raw auth diagnostics |

Author/admin publish, register targets and create/close runs. Executor/admin record manual attempts.
Author/admin or scoped CI import results. Reviewer/admin evaluate gates. Human project readers inspect reports, histories, coverage and exports. CI can ingest and inspect
only its own receipts, bound to subject/issuer/client/kind; receipt lists are filtered before paging. Executors do not edit authored Git definitions.

Private backups contain observations, source/context snapshots and actor identifiers. Encrypt/protect
copies as appropriate and restore into a separate empty database first. Retention, redaction,
malware scanning and safe binary downloads must be designed **before** enabling real artifact uploads.
No public evidence sharing endpoint exists. The default-release policies do not check evidence
integrity or authorize deployment; version 2 additionally checks all case/target pairs.

Production follow-up includes TLS/ingress/session review, separate migration/runtime DB roles,
provider provisioning/key rotation, operational recovery/RPO/RTO decisions, logging/monitoring
retention, load/accessibility/user studies and a security review of the eventual upload pipeline.

Credential detection checks normalized key substrings recursively in values and pinned profiles.
It is preventive, not a secret scanner or guarantee: never enter credentials under any key. Existing
immutable snapshots are not scrubbed/rehashed. If a real credential is found, rotate it and plan an
explicit retention/remediation process rather than silently editing historical records.
