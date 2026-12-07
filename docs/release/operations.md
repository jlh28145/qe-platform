# Local operations and recovery handover

Prefer the [isolated Docker demo](../development/docker-demo.md) for evaluation. Its ports,
credentials, Git source and volumes are separate from .env/.local/identity and personal run data.
Always use its matching compose.env and project name. Its startup migrates before API readiness.
The current head is 0009; protected history may prevent downgrade. Never disable history triggers
to force a rollback. Prefer a forward fix or a tested backup restored into a new empty database.

Stop/up retains history. down removes containers/network while retaining volumes. down -v is
intentional destruction, not a routine repair step. Keep generated credentials with their matching
Keycloak volume; rerunning realm generation does not rotate an existing realm. The application
never auto-loads .env; source it explicitly for the non-container development workflow.

## Back up and restore PostgreSQL

For the isolated demo, run from the repository root:

```bash
umask 077
mkdir -p .local/docker-demo/backups
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml exec -T postgres \
  pg_dump -U qe_demo -d qe_demo -Fc > .local/docker-demo/backups/app.dump
# Choose a new name that does not already exist; never restore over qe_demo.
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml exec -T postgres \
  createdb -U qe_demo qe_restore_review
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml exec -T postgres \
  pg_restore -U qe_demo -d qe_restore_review --exit-on-error < .local/docker-demo/backups/app.dump
docker compose --env-file .local/docker-demo/compose.env -f compose.demo.yaml exec -T postgres \
  psql -U qe_demo -d qe_restore_review -c 'SELECT version_num FROM alembic_version;'
```

Protect the dump; schema, observations/context and actor identifiers are sensitive. Verify actual
rows/canonical contents and application readback before changing a configured database URL. An
archive listing alone is not restore verification. Completion verification performs a real restore
into a separate disposable database, comparing normalized contents across every public table.
If restoring under a different local DB owner, use --no-owner --no-acl and review permissions.

This drill covers the application PostgreSQL database. Keep the matching private identity inputs,
source repository and Keycloak data backup/recovery plan separately. Production provider recovery,
external artifact retention and quantitative RPO/RTO objectives remain operational follow-up.

## Diagnose without exposing secrets

Use /health, /ready and generated X-Request-ID; logs contain matched route templates/status/timing.
Never print resolved docker compose config/environment or share tokens/full OAuth callback URLs.
`docker compose ... logs --tail 80 api migrate proxy` is the supplied local diagnostic entry point.
Check endpoint/port/migration/provider health before changing data. A 401 requires fresh legitimate
sign-in; a 409 requires reviewing revision or retry identity. A provider/account-console failure is
not a reason to delete application history or disable authentication.
