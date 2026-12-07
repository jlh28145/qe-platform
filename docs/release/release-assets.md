# Release asset preparation

Prepare local assets from a clean, approved commit; this procedure does not create a tag, publish
packages or upload a GitHub release. Do not reuse the November MVP ZIP: it predates remediation.
The final release commit must be identified explicitly after finalization is merged and approved.

From the repository root, with Python 3.12+, uv and Node 22+ available:

```bash
git status --short
# Stop if tracked files have uncommitted changes.
uv sync --locked --python 3.12
npm ci --prefix web
npm --prefix web run check
npm --prefix web run build
artifact_dir=".local/release-candidates/$(git rev-parse --short=12 HEAD)"
mkdir -p "$artifact_dir"
uv build --out-dir "$artifact_dir"
git archive --format=tar.gz --prefix=qe-platform/ --output="$artifact_dir/qe-platform-source.tar.gz" HEAD
git rev-parse HEAD > "$artifact_dir/SOURCE_COMMIT"
(
  cd "$artifact_dir"
  sha256sum *.whl *.tar.gz SOURCE_COMMIT > SHA256SUMS
  sha256sum -c SHA256SUMS
)
```

Expected candidate files:

- `qe_platform-0.1.0-py3-none-any.whl`: application code and built self-hosted browser assets.
- `qe_platform-0.1.0.tar.gz`: Python source distribution, including migration scripts and web assets.
- `qe-platform-source.tar.gz`: tracked source/documentation/example snapshot at `SOURCE_COMMIT`.
- `SOURCE_COMMIT` and `SHA256SUMS`: provenance and transfer-integrity checks, not signatures.

The wheel is not an independent server deployment: readiness/migrations require the migration
configuration shipped in the source checkout/image. The supported onboarding path remains the
[Docker demo](../development/docker-demo.md). No package-registry publication is implied.

The sdist configuration explicitly selects public source roots so `.gitignore` exceptions cannot
reintroduce nested `.local/` verification checkouts. Build outputs must still be inspected.

Inspect archive member lists and exclude `.env` (except the public `.env.example` template),
generated realm/password files, browser storage, database dumps, raw logs, private reports and
`.local/`. Never zip the entire workspace. Use tracked source plus explicitly selected build outputs.
Large recordings remain private unless separately reviewed and approved as release assets.

The finalization candidate may be built before its PR is merged. Such assets must retain their
candidate commit identity; rebuild for the approved final release commit rather than relabeling
them. GitHub-generated tag archives become available only after a separately approved tag exists.
