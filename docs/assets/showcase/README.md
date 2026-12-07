# Authentic synthetic showcase media

These PNGs are real Chromium captures of the local Docker app, not generated artwork or mockups.
Capture tooling reads only freshly verified generated Lumen fixtures; all projects, targets, build
labels and observations are fictional. Browser chrome, sign-in screens, credential files, tokens,
storage state and traces are excluded. Generated actor/run/target UUIDs are synthetic identifiers, not personal accounts or credentials.
No text or outcomes are fabricated by editing the DOM.
Page-section screenshots crop the surrounding page; no pixel redaction is needed for this dataset.

| Image | Actual scenario |
|---|---|
| [Project workspace](project-workspace.png) | Three newly seeded synthetic run cards, including two independent contexts and a dedicated operator run |
| [Operator workflow](operator-workflow.png) | Authored instructions and expected result, selected/confirmed frozen target, blocked outcome and fictional observation immediately before save; capture script then verifies the saved receipt/revision |
| [Run comparison](run-comparison.png) | Same plan at A revision 4 versus B revision 0, with real build/firmware differences expanded |
| [Gate history](gate-history.png) | Original failed evaluation at revision 3 remains beside later pass at revision 4; first receipt inspected |

## Reproduce and review

Use a **new isolated** demo directory/project and unused ports as described in the
[demo guide](../../development/docker-demo.md). Run its verifier once: capture expects exactly
three new run cards and an untouched operator run at revision 0. Do not target an operator's real runs.
Then, with Node 22+, web dependencies and Playwright Chromium installed:

```bash
# Replace the demo path with your freshly generated private directory.
# Output stays private until visual/security review.
cd web
node capture-showcase.mjs ../.local/YOUR-DEMO ../.local/showcase-captures
cd ..
```

The script signs in through real OIDC, asserts loaded comparison/gate content, captures four page
sections, then saves one blocked attempt in the dedicated synthetic operator run. It refuses an
already used operator baseline through its revision assertion. No storage/auth trace is written.
Re-seed a new set of synthetic runs before repeating (old history is retained; use a new stack if
exactly three project cards are needed). Review all four images at full size, scan for private data,
then explicitly copy approved PNGs into this directory. Do not recursively copy `.local/`.

Current captures use default policy 2; their complete source commit and hashes are in [the manifest](manifest.json).

Current capture date, environment, verification results and limitations are recorded in the
[showcase readiness report](../../release/portfolio-readiness.md). Screenshots prove only these
rendered synthetic states, not field usability, evidence integrity or production security.
