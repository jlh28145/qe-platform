# Lessons learned and explicit non-goals

A full Git commit and content digest answer different questions: keep both. Git authoring is not a
transactional execution store; materialize published contents so later edits/offline sources cannot
change what a run means. New selector fields must not silently change existing canonical hashes.

Idempotency is about a delivery, not a test case. Preserve the same key/body after an uncertain
response and create new attempts deliberately. Revision checks and parent locks complement keys;
atomic imports need one observable receipt boundary rather than exposed intermediate revisions.

A current case outcome across targets can hide a failure on another unit. Keep that established
summary/policy meaning versioned and add explicit per-target coverage plus an opt-in policy rather
than rewriting prior decisions. Gate exports must read original saved inputs and outcomes.

Readable execution needs server-created IDs and guided forms. Swagger examples are not real run IDs.
The application supplies OAuth client/callback handling; a user's login name is not the client ID.
A keyboard-only synthetic operator workflow is useful evidence but cannot replace an independent
non-engineer usability session. One transient provider sign-in failure was observed during audit;
it did not reproduce in the rerun or ten additional verified sign-ins. No auth checks were relaxed.

Health, request IDs and bounded error codes aid diagnosis without logging OAuth codes or private
payloads. A dump listing is not restore proof: test an actual restore into an isolated database and
compare contents. A clean-checkout startup is stronger evidence than reusing a developer environment.

This release deliberately excludes raw artifact uploads, scanning/redaction/retention management,
resumable video, clock synchronization/alignment, offline-first operation, multi-tenant SaaS,
enterprise inventory, automatic CI orchestration, AI decisions, applicability waivers, broad trends,
production hosting, and claims of formal security/accessibility certification. Selected P1 comparison,
filter, target-coverage and export increments are present; the entire P1 roadmap is not complete.
