import { test, expect } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { join } from "node:path";
const base = process.env.QE_BROWSER_URL;
const run = process.env.QE_BROWSER_RUN;
const credentials = base
  ? JSON.parse(readFileSync("../.local/identity/credentials.json", "utf8"))
      .users
  : {};
test.skip(
  !base || !run,
  "Requires isolated real API and local provider from pytest browser fixture",
);
async function login(page, username, switching = false) {
  await page
    .getByRole("button", {
      name: switching ? "Switch account / sign in again" : "Sign in",
      exact: true,
    })
    .click();
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(credentials[username]);
  await page.locator("#kc-login").click();
  await expect(page.getByText("smoke v1", { exact: true })).toBeVisible();
}
async function outcome(page, value, observation) {
  await page.locator("#target-select").selectOption({ index: 1 });
  await page.locator("#confirm-target").check();
  await page.locator("#outcome").selectOption(value);
  await page.locator("#observation").fill(observation);
  await page.getByRole("button", { name: "Save attempt", exact: true }).click();
}
test("real sign-in, confirmed target, retry, retest, stale refresh and closure", async ({
  page,
}) => {
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(`${base}/runs/${run}/execute`);
  await login(page, "demo-executor");
  await expect(page.locator("#run-meta")).toContainText("Revision 0");
  await page.locator("#outcome").selectOption("failed");
  await page.getByRole("button", { name: "Save attempt", exact: true }).click();
  await expect(page.locator("#notice")).toContainText("Select and confirm");
  // Simulate a lost response after the server commits: retry must not duplicate.
  let first = true;
  await page.route("**/api/v1/runs/*/attempts", async (route) => {
    if (first && route.request().method() === "POST") {
      first = false;
      await route.fetch();
      await route.abort("failed");
    } else await route.continue();
  });
  await page
    .getByRole("button", { name: "Add evidence reference", exact: true })
    .click();
  const log = page.locator(".evidence-entry").nth(0);
  await log.locator('[data-field="locator"]').fill("DEMO-LOG-004");
  await log.locator("summary").click();
  await log.locator('[data-field="step_index"]').fill("1");
  await log
    .locator('[data-field="domain"]')
    .fill("device_monotonic_since_boot");
  await log.locator('[data-field="units"]').fill("milliseconds");
  await log.locator('[data-field="native_start"]').fill("000123.4500");
  await page
    .getByRole("button", { name: "Add evidence reference", exact: true })
    .click();
  const video = page.locator(".evidence-entry").nth(1);
  await video.locator('[data-field="kind"]').selectOption("video");
  await video.locator('[data-field="locator_type"]').selectOption("https_uri");
  await video
    .locator('[data-field="locator"]')
    .fill("https://example.invalid/lab/video-004");
  await video.locator("summary").click();
  await video.locator('[data-field="domain"]').fill("video_presentation_time");
  await video.locator('[data-field="units"]').fill("seconds");
  await video.locator('[data-field="native_start"]').fill("0.000000");
  await outcome(
    page,
    "failed",
    "Synthetic browser failure <script>alert(1)</script>",
  );
  await expect(
    page.getByRole("button", { name: "Retry same submission" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Retry same submission" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Retry same submission" }).click();
  await expect(page.locator("#notice")).toContainText("Saved Failed attempt");
  await expect(page.locator("#run-meta")).toContainText("Revision 1");
  await expect(page.locator("#history")).toContainText("DEMO-LOG-004");
  await expect(page.locator("#history")).toContainText("000123.4500");
  await expect(page.locator("#history")).toContainText(
    "video_presentation_time",
  );
  await expect(page.locator("#history")).toContainText("Alignment unknown");
  let expired = true;
  await page.route("**/api/v1/runs/*/attempts", async (route) => {
    if (expired && route.request().method() === "POST") {
      expired = false;
      await route.fulfill({
        status: 401,
        contentType: "application/json",
        body: JSON.stringify({ detail: "Invalid access token" }),
      });
    } else await route.continue();
  });
  await outcome(page, "passed", "Synthetic retest succeeded");
  await expect(page.locator("#notice")).toContainText(
    "Sign-in is no longer valid",
  );
  await login(page, "demo-executor", true);
  await page.getByRole("button", { name: "Retry same submission" }).click();
  await expect(page.locator("#run-meta")).toContainText("Revision 2");
  // Force stale state by a concurrent real API write from this authenticated tab.
  await page.evaluate(async (run) => {
    const key = Object.keys(sessionStorage).find((k) =>
      k.startsWith("oidc.user:"),
    );
    const token = JSON.parse(sessionStorage.getItem(key)).access_token;
    const state = await fetch("/api/v1/runs/" + run, {
      headers: { Authorization: "Bearer " + token },
    }).then((r) => r.json());
    const result = await fetch("/api/v1/runs/" + run + "/attempts", {
      method: "POST",
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify({
        run_case_id: state.cases[0].run_case_id,
        run_target_id: state.targets[0].run_target_id,
        expected_revision: 2,
        outcome: "passed",
        observation: "Concurrent synthetic retest",
      }),
    });
    if (result.status !== 201) throw Error("Concurrent write failed");
  }, run);
  await outcome(page, "passed", "Stale draft retained");
  await expect(page.locator("#notice")).toContainText(
    "Another submission changed",
  );
  await page.getByRole("button", { name: "Refresh run", exact: true }).click();
  await expect(page.locator("#run-meta")).toContainText("Revision 3");
  await expect(page.locator("#observation")).toHaveValue(
    "Stale draft retained",
  );
  await page.getByRole("button", { name: /Lumen notes preserves/ }).click();
  await outcome(
    page,
    "skipped",
    "Synthetic manual walkthrough; automation not launched",
  );
  await expect(page.locator("#run-meta")).toContainText("Revision 4");
  await expect(page.locator("#history .attempt")).toHaveCount(4);
  await expect(page.locator("#history")).toContainText(
    "<script>alert(1)</script>",
  );
  await expect(page.locator("#history script")).toHaveCount(0);
  await page.screenshot({
    path: "/tmp/qe-execution-desktop.png",
    fullPage: true,
  });
  await login(page, "demo-author", true);
  await expect(page.locator("#result-form")).toBeHidden();
  await page.locator("#close-reason").fill("Synthetic browser review complete");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Complete run", exact: true }).click();
  await expect(page.locator("#run-meta")).toContainText(
    "Completed · Revision 5",
  );
  await expect(page.locator("#closure")).toContainText(
    "Synthetic browser review complete",
  );
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("#run-title")).toBeVisible();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.screenshot({
    path: "/tmp/qe-execution-browser.png",
    fullPage: true,
  });
  expect(errors).toEqual([]);
});

test("viewer is read only and author can cancel without fabricating outcomes", async ({
  page,
}) => {
  await page.goto(`${base}/runs/${process.env.QE_BROWSER_CANCEL_RUN}/execute`);
  await login(page, "demo-viewer");
  await expect(page.locator("#result-form")).toBeHidden();
  await expect(
    page.getByRole("button", { name: "Complete run", exact: true }),
  ).toBeHidden();
  await login(page, "demo-author", true);
  await page.getByRole("button", { name: "Cancel run", exact: true }).click();
  await expect(page.locator("#notice")).toContainText("Enter a reason");
  await page.locator("#close-reason").fill("Synthetic wrong build selection");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Cancel run", exact: true }).click();
  await expect(page.locator("#run-meta")).toContainText(
    "Cancelled · Revision 1",
  );
  await expect(page.locator("#progress")).toContainText(
    "0 of 2 cases recorded",
  );
  await expect(page.locator("#history")).toContainText(
    "No attempts recorded yet",
  );
});

test("project list and guided creation survive an uncertain delivery", async ({
  page,
}) => {
  await page.goto(`${base}/ui/`);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.locator("#username").fill("demo-author");
  await page.locator("#password").fill(credentials["demo-author"]);
  await page.locator("#kc-login").click();
  await expect(page.locator("#project-hub")).toBeVisible();
  await expect(page.locator("#project-runs a").first()).toBeVisible();
  const initialRunCount = await page.locator("#project-runs a").count();
  await page.locator("#plan-choice").selectOption({ index: 1 });
  await expect(page.getByLabel("build id *", { exact: true })).toBeVisible();
  await page
    .getByLabel("build id *", { exact: true })
    .fill("fictional-browser-build-C");
  await page
    .getByRole("button", { name: "Add registered target", exact: true })
    .click();
  await page
    .getByLabel("firmware *", { exact: true })
    .fill("fictional-browser-firmware-C");
  await page
    .getByLabel("I reviewed the actual build and target values.", {
      exact: false,
    })
    .check();
  await page
    .getByLabel("retry count", { exact: true })
    .fill("9007199254740993");
  await page
    .getByRole("button", { name: "Create frozen run", exact: true })
    .click();
  await expect(page.locator("#notice")).toContainText("valid finite number");
  await page.getByLabel("retry count", { exact: true }).fill("3");
  await page.getByLabel("calibrated", { exact: true }).selectOption("0");
  let first = true;
  const submissions = [];
  await page.route("**/api/v1/runs", async (route) => {
    if (route.request().method() !== "POST") {
      await route.continue();
      return;
    }
    submissions.push(route.request().postDataJSON().submission_id);
    if (first) {
      first = false;
      await route.fetch();
      await route.abort("failed");
    } else await route.continue();
  });
  await page
    .getByRole("button", { name: "Create frozen run", exact: true })
    .click();
  await expect(
    page.getByRole("button", { name: "Retry same run creation", exact: true }),
  ).toBeVisible();
  await page.reload();
  await page
    .getByRole("button", { name: "Retry same run creation", exact: true })
    .click();
  await expect(page.locator("#workspace")).toBeVisible();
  await expect(page.locator("#environment")).toContainText(
    "fictional-browser-build-C",
  );
  await expect(page.locator("#targets")).toContainText(
    "fictional-browser-firmware-C",
  );
  const state = await page.evaluate(async () => {
    const key = Object.keys(sessionStorage).find((k) =>
      k.startsWith("oidc.user:"),
    );
    const user = JSON.parse(sessionStorage.getItem(key));
    const id = location.pathname.split("/")[2];
    return fetch("/api/v1/runs/" + id, {
      headers: { Authorization: "Bearer " + user.access_token },
    }).then((r) => r.json());
  });
  expect(state.environment.snapshot.values.retry_count).toBe(3);
  expect(state.environment.snapshot.values.calibrated).toBe(true);
  expect(submissions).toHaveLength(2);
  expect(submissions[0]).toBe(submissions[1]);
  await page.goto(`${base}/ui/`);
  await expect(page.locator("#project-hub")).toBeVisible();
  await expect(page.locator("#project-runs a")).toHaveCount(
    initialRunCount + 1,
  );
  await page.screenshot({
    path: "/tmp/qe-project-workspace.png",
    fullPage: true,
  });
});

test("M1 acceptance: independent runs retain published instructions after Git changes", async ({
  page,
}) => {
  const a = process.env.QE_BROWSER_ACCEPTANCE_A;
  const b = process.env.QE_BROWSER_ACCEPTANCE_B;
  await page.goto(`${base}/runs/${a}/execute`);
  await login(page, "demo-executor");
  async function readRun(id) {
    return page.evaluate(async (id) => {
      const key = Object.keys(sessionStorage).find((k) =>
        k.startsWith("oidc.user:"),
      );
      const token = JSON.parse(sessionStorage.getItem(key)).access_token;
      const response = await fetch("/api/v1/runs/" + id, {
        headers: { Authorization: "Bearer " + token },
      });
      if (!response.ok) throw Error("Authorized acceptance read failed");
      return response.json();
    }, id);
  }
  const initialA = await readRun(a),
    initialB = await readRun(b);
  await outcome(page, "failed", "Synthetic build A indicator remained on");
  await expect(page.locator("#run-meta")).toContainText("Revision 1");
  await page.getByRole("button", { name: /Lumen notes preserves/ }).click();
  await outcome(page, "passed", "Synthetic build A draft preserved");
  await expect(page.locator("#run-meta")).toContainText("Revision 2");
  await page.goto(`${base}/runs/${b}/execute`);
  await expect(page.locator("#run-meta")).toContainText("Revision 0");
  await outcome(page, "passed", "Synthetic build B indicator turned off");
  await expect(page.locator("#run-meta")).toContainText("Revision 1");
  await page.getByRole("button", { name: /Lumen notes preserves/ }).click();
  await outcome(page, "blocked", "Synthetic build B note service unavailable");
  await expect(page.locator("#run-meta")).toContainText("Revision 2");
  const repository = process.env.QE_BROWSER_REPOSITORY;
  const source = join(repository, "examples/TC-DEVICE-01.yaml");
  writeFileSync(
    source,
    readFileSync(source, "utf8")
      .replace(
        "Lumen beacon enters safe idle",
        "Changed synthetic device instruction",
      )
      .replace(
        "The simulated output indicator turns off",
        "Changed synthetic expected result",
      ),
  );
  const gitArgs = [
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "user.name=Synthetic QE Acceptance",
    "-c",
    "user.email=synthetic@example.invalid",
    "-C",
    repository,
  ];
  const env = {
    ...process.env,
    GIT_CONFIG_GLOBAL: "/dev/null",
    GIT_CONFIG_NOSYSTEM: "1",
  };
  execFileSync("git", [...gitArgs, "add", "."], { env, stdio: "pipe" });
  execFileSync(
    "git",
    [...gitArgs, "commit", "-m", "Original synthetic edit after M1 execution"],
    { env, stdio: "pipe" },
  );
  const afterA = await readRun(a),
    afterB = await readRun(b);
  for (const [before, after] of [
    [initialA, afterA],
    [initialB, afterB],
  ]) {
    expect(after.plan_digest).toBe(before.plan_digest);
    expect(after.environment).toEqual(before.environment);
    expect(after.targets).toEqual(before.targets);
    expect(after.cases.map((c) => c.definition)).toEqual(
      before.cases.map((c) => c.definition),
    );
    expect(after.revision).toBe(2);
  }
  expect(afterA.cases.map((c) => c.status)).toEqual(["failed", "passed"]);
  expect(afterB.cases.map((c) => c.status)).toEqual(["passed", "blocked"]);
  expect(afterA.targets[0].target_id).toBe(afterB.targets[0].target_id);
  expect(afterA.targets[0].context.snapshot.values.firmware).toBe(
    "acceptance-fw-A",
  );
  expect(afterB.targets[0].context.snapshot.values.firmware).toBe(
    "acceptance-fw-B",
  );
  expect(afterA.environment.snapshot.values.build_id).toBe(
    "acceptance-build-A",
  );
  expect(afterB.environment.snapshot.values.build_id).toBe(
    "acceptance-build-B",
  );
  await login(page, "demo-viewer", true);
  for (const id of [a, b]) {
    await page.goto(`${base}/runs/${id}/execute`);
    await expect(
      page.getByRole("button", { name: /Lumen beacon enters safe idle/ }),
    ).toBeVisible();
    await expect(page.locator("#steps")).toContainText(
      "The simulated output indicator turns off",
    );
    await expect(page.locator("#history .attempt")).toHaveCount(2);
    await expect(page.locator("#result-form")).toBeHidden();
    await expect(page.locator("#workspace")).not.toContainText(
      "Changed synthetic",
    );
  }
});

test("reviewer can inspect unresolved entries from a real scoped CI import", async ({
  page,
  request,
}) => {
  const runId = process.env.QE_BROWSER_IMPORT_RUN;
  await page.goto(`${base}/runs/${runId}/execute`);
  await login(page, "demo-viewer");
  const credentialFile = JSON.parse(
    readFileSync("../.local/identity/credentials.json", "utf8"),
  );
  const config = await request.get(`${base}/ui/config`).then((r) => r.json());
  const tokenResponse = await request.post(
    config.issuer + "/protocol/openid-connect/token",
    {
      form: {
        grant_type: "client_credentials",
        client_id: "qe-ci",
        client_secret: credentialFile.ci_client_secret,
        scope: "attempts:ingest",
      },
    },
  );
  expect(tokenResponse.ok()).toBe(true);
  const token = (await tokenResponse.json()).access_token;
  const authorization = { Authorization: `Bearer ${token}` };
  const denied = await request.get(`${base}/api/v1/runs/${runId}`, {
    headers: authorization,
  });
  expect(denied.status()).toBe(403);
  // The CI producer receives assigned run/target IDs out of band, not project browsing rights.
  const imported = await request.post(
    `${base}/api/v1/runs/${runId}/imports/junit`,
    {
      params: {
        framework: "pytest",
        artifact_id: "SYNTHETIC-BROWSER-CI-1",
        expected_revision: "0",
        run_target_id: process.env.QE_BROWSER_IMPORT_TARGET,
      },
      headers: {
        ...authorization,
        "Content-Type": "application/xml",
        "Idempotency-Key": crypto.randomUUID(),
      },
      data: readFileSync("../examples/junit-preview/lumen.xml"),
    },
  );
  expect(imported.status()).toBe(201);
  await page.getByRole("button", { name: "Refresh run", exact: true }).click();
  await expect(page.locator("#run-meta")).toContainText("Revision 2");
  await expect(page.locator("#imports")).toContainText(
    "1 matched · 2 unresolved",
  );
  await page
    .getByRole("button", { name: "Inspect import", exact: true })
    .click();
  await expect(page.locator("#imports")).toContainText("future-demo-case");
  await expect(page.locator("#imports")).toContainText("missing stable id");
  await expect(page.locator("#history")).toContainText("junit");
  await expect(page.locator("#result-form")).toBeHidden();
});

test("reviewer downloads the displayed revision as JSON and Markdown", async ({
  page,
}) => {
  await page.goto(`${base}/runs/${run}/execute`);
  await login(page, "demo-viewer");
  await expect(page.locator("#summary-digest")).toContainText("Revision 5");
  const jsonDownload = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download JSON", exact: true })
    .click();
  const downloaded = await jsonDownload;
  expect(downloaded.suggestedFilename()).toBe(`qe-run-${run}-r5.json`);
  const report = JSON.parse(readFileSync(await downloaded.path(), "utf8"));
  expect(report.run.revision).toBe(5);
  expect(report.totals.selected).toBe(2);
  expect(report.totals.executed).toBe(1);
  expect(report.totals.skipped).toBe(1);
  expect(report.totals.recorded).toBe(2);
  const markdownDownload = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download Markdown", exact: true })
    .click();
  const markdown = await markdownDownload;
  expect(markdown.suggestedFilename()).toBe(`qe-run-${run}-r5.md`);
  const content = readFileSync(await markdown.path(), "utf8");
  expect(content).toContain("# QE Platform run report");
  expect(content).toContain(report.input_digest);
  expect(content).toContain("This report is not a release-gate decision.");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("gate evaluations preserve a failure after later passing attempts", async ({
  page,
}) => {
  const gateRun = process.env.QE_BROWSER_GATE_RUN;
  await page.goto(`${base}/runs/${gateRun}/execute`);
  await login(page, "demo-executor");
  await expect(
    page.getByRole("button", { name: "Record gate evaluation", exact: true }),
  ).toBeHidden();
  await outcome(page, "failed", "Synthetic gate failure");
  await expect(page.locator("#run-meta")).toContainText("Revision 1");
  await page.getByRole("button", { name: /Lumen notes preserves/ }).click();
  await outcome(page, "passed", "Synthetic secondary case passed");
  await expect(page.locator("#run-meta")).toContainText("Revision 2");
  await login(page, "demo-admin", true);
  await page
    .getByRole("button", { name: "Record gate evaluation", exact: true })
    .click();
  await expect(page.locator("#gate-history")).toContainText(
    "Evaluation 1 · Fail · Run revision 2",
  );
  await login(page, "demo-executor", true);
  await outcome(page, "passed", "Synthetic retest passed");
  await expect(page.locator("#run-meta")).toContainText("Revision 3");
  await login(page, "demo-admin", true);
  await page
    .getByRole("button", { name: "Record gate evaluation", exact: true })
    .click();
  await expect(page.locator("#gate-history")).toContainText(
    "Evaluation 2 · Pass · Run revision 3",
  );
  const original = page.locator("#gate-history > article").first();
  await original
    .getByRole("button", { name: "Inspect evaluation", exact: true })
    .click();
  await expect(original).toContainText("TC-DEVICE-01 · failed");
  await expect(original).toContainText("Historical decision");
  const gateDownload = page.waitForEvent("download");
  await original
    .getByRole("button", { name: "Download gate JSON", exact: true })
    .click();
  const gateFile = await gateDownload;
  const exportedGate = JSON.parse(readFileSync(await gateFile.path(), "utf8"));
  expect(exportedGate.evaluation.outcome).toBe("fail");
  expect(exportedGate.evaluation.run_revision).toBe(2);
  expect(exportedGate.evaluation.algorithm).toBe("qe-gate-evaluation-v2");
  expect(gateFile.suggestedFilename()).toBe(
    `qe-gate-${exportedGate.evaluation.evaluation_id}.json`,
  );
  const gateMarkdownDownload = page.waitForEvent("download");
  await original
    .getByRole("button", { name: "Download gate Markdown", exact: true })
    .click();
  const gateMarkdown = await gateMarkdownDownload;
  const gateText = readFileSync(await gateMarkdown.path(), "utf8");
  expect(gateText).toContain("Outcome: fail");
  expect(gateText).toContain(exportedGate.receipt_digest);

  await page.screenshot({ path: "/tmp/qe-gate-history.png", fullPage: true });
});

test("viewer compares pinned independent runs without changing history", async ({
  page,
}) => {
  const a = process.env.QE_BROWSER_ACCEPTANCE_A;
  const b = process.env.QE_BROWSER_ACCEPTANCE_B;
  await page.goto(`${base}/runs/${a}/execute`);
  await login(page, "demo-viewer");
  await page.goto(`${base}/ui/`);
  await expect(page.locator("#comparison-form")).toBeVisible();
  const row = page.locator("#project-runs article").filter({ hasText: a });
  await row
    .getByRole("button", { name: "Use as left comparison", exact: true })
    .click();
  await expect(page.locator("#compare-left")).toHaveValue(a);
  await page.locator("#compare-right").fill(b);
  await page.getByRole("button", { name: "Compare runs", exact: true }).click();
  const result = page.locator("#comparison-result");
  await expect(result).toContainText("Same published plan version.");
  await expect(result).toContainText("TC-DEVICE-01: failed → passed");
  await expect(result).toContainText("TC-SOFT-01: passed → blocked");
  await expect(page.locator("#compare-left-revision")).toHaveValue("2");
  await expect(page.locator("#compare-right-revision")).toHaveValue("2");
  await result
    .locator("details")
    .filter({ hasText: "/build_id" })
    .locator("summary")
    .click();
  await expect(result).toContainText("acceptance-build-A");
  await expect(result).toContainText("acceptance-build-B");
  await page.locator("#compare-left-revision").fill("0");
  await page.getByRole("button", { name: "Compare runs", exact: true }).click();
  await expect(result).toContainText("TC-DEVICE-01: not_run → passed");
  // Editing a form after rendering cannot silently change the downloaded pair.
  await page.locator("#compare-left-revision").fill("2");
  const jsonDownload = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download comparison JSON", exact: true })
    .click();
  const downloaded = await jsonDownload;
  expect(downloaded.suggestedFilename()).toContain(`-r0-${b}-r2.json`);
  const exported = JSON.parse(readFileSync(await downloaded.path(), "utf8"));
  expect(exported.left.run.revision).toBe(0);
  expect(exported.right.run.revision).toBe(2);
  const markdownDownload = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download comparison Markdown", exact: true })
    .click();
  const markdown = await markdownDownload;
  const content = readFileSync(await markdown.path(), "utf8");
  expect(content).toContain("# QE Platform run comparison");
  expect(content).toContain(exported.input_digest);

  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await result.scrollIntoViewIfNeeded();
  await page.screenshot({ path: "/tmp/qe-run-comparison.png", fullPage: true });
});

test("viewer filters frozen run context and clears filters without changing history", async ({
  page,
}) => {
  const a = process.env.QE_BROWSER_ACCEPTANCE_A;
  const b = process.env.QE_BROWSER_ACCEPTANCE_B;
  await page.goto(`${base}/runs/${a}/execute`);
  await login(page, "demo-viewer");
  await page.goto(`${base}/ui/`);
  await expect(page.locator("#project-runs article").first()).toBeVisible();
  await page.locator("#filter-build").fill("acceptance-build-B");
  await page.locator("#filter-firmware").fill("acceptance-fw-B");
  await page.locator("#filter-status").selectOption("in_progress");
  await page
    .getByRole("button", { name: "Apply run filters", exact: true })
    .click();
  await expect(page.locator("#project-runs article")).toHaveCount(1);
  await expect(page.locator("#project-runs")).toContainText(b);
  await expect(page.locator("#project-runs")).not.toContainText(a);
  await page.locator("#filter-build").fill("no-such-synthetic-build");
  await page
    .getByRole("button", { name: "Apply run filters", exact: true })
    .click();
  await expect(page.locator("#project-runs")).toContainText(
    "No runs match the applied filters.",
  );
  await page
    .getByRole("button", { name: "Clear run filters", exact: true })
    .click();
  await expect(page.locator("#project-runs")).toContainText(a);
  await expect(page.locator("#project-runs")).toContainText(b);
  await expect(page.locator("#filter-build")).toHaveValue("");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.locator("#run-filter-form").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "/tmp/qe-run-filters.png" });
});

test("per-target coverage retains a first-unit failure after a second-unit pass", async ({
  page,
}) => {
  const coverageRun = process.env.QE_BROWSER_COVERAGE_RUN;
  await page.goto(`${base}/runs/${coverageRun}/execute`);
  await login(page, "demo-executor");
  await outcome(page, "failed", "Original first-unit coverage failure");
  await expect(page.locator("#coverage-summary")).toContainText("Revision 1");
  await page.locator("#target-select").selectOption({ index: 2 });
  await page.locator("#confirm-target").check();
  await page.locator("#outcome").selectOption("passed");
  await page.locator("#observation").fill("Original second-unit coverage pass");
  await page.getByRole("button", { name: "Save attempt", exact: true }).click();
  await expect(page.locator("#coverage-summary")).toContainText(
    "Revision 2 · 4 case/scope pairs · 2 executed · 2 not run · 1 failed",
  );
  const rows = page
    .locator("#coverage-scopes li")
    .filter({ hasText: "TC-DEVICE-01" });
  await expect(rows).toHaveCount(2);
  await expect(rows.filter({ hasText: "Failed" })).toHaveCount(1);
  await expect(rows.filter({ hasText: "Passed" })).toHaveCount(1);
  await login(page, "demo-viewer", true);
  await expect(page.locator("#coverage-summary")).toContainText("1 failed");
  await expect(page.locator("#result-form")).toBeHidden();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.locator("#coverage-scopes").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "/tmp/qe-target-coverage.png" });
});

test("default coverage gate retains target failures and incomplete closure is refused", async ({
  page,
}) => {
  const coverageRun = process.env.QE_BROWSER_COVERAGE_RUN;
  await page.goto(`${base}/runs/${coverageRun}/execute`);
  await login(page, "demo-admin");
  await expect(page.locator("#gate-policy")).toHaveValue("2");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Complete run", exact: true }).click();
  await expect(page.locator("#notice")).toContainText(
    "case/target pairs have no outcome",
  );
  await expect(page.locator("#run-meta")).toContainText("Revision 2");
  await page
    .getByRole("button", { name: "Record gate evaluation", exact: true })
    .click();
  await expect(page.locator("#gate-history")).toContainText(
    "Evaluation 1 · Fail · Run revision 2",
  );
  await expect(page.locator("#gate-history")).toContainText(
    "default-release v2",
  );
  await page
    .getByRole("button", { name: "Inspect evaluation", exact: true })
    .click();
  await expect(page.locator("#gate-history")).toContainText(
    "Stored per-target coverage",
  );
  await expect(page.locator("#gate-history")).toContainText(
    "4 pairs · 2 not run",
  );
  await expect(page.locator("#gate-history")).toContainText("TC-DEVICE-01");
  const download = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download gate JSON", exact: true })
    .click();
  const receiptFile = await download;
  const exported = JSON.parse(readFileSync(await receiptFile.path(), "utf8"));
  expect(exported.evaluation.algorithm).toBe("qe-gate-evaluation-v2");
  expect(exported.evaluation.coverage.totals.selected).toBe(4);
  expect(exported.evaluation.outcome).toBe("fail");

  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.locator("#gate-history").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "/tmp/qe-coverage-policy.png" });
});

test("operator persona records a blocked result using only keyboard controls", async ({
  page,
}) => {
  await page.goto(
    `${base}/runs/${process.env.QE_BROWSER_OPERATOR_RUN}/execute`,
  );
  await login(page, "demo-executor");
  await expect(page.locator("#coverage-summary")).toContainText("Revision 0");
  async function tabTo(selector) {
    for (let index = 0; index < 100; index++) {
      if (
        await page
          .locator(selector)
          .evaluate((element) => element === document.activeElement)
      )
        return;
      await page.keyboard.press("Tab");
    }
    throw new Error(`Keyboard focus did not reach ${selector}`);
  }
  await tabTo("#target-select");
  await page.keyboard.press("ArrowDown");
  await tabTo("#confirm-target");
  await page.keyboard.press("Space");
  await tabTo("#outcome");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowDown");
  await expect(page.locator("#outcome")).toHaveValue("blocked");
  await tabTo("#observation");
  await page.keyboard.type(
    "Original operator demo: fictional power adapter unavailable.",
  );
  await tabTo("#save-result");
  await page.keyboard.press("Enter");
  await expect(page.locator("#notice")).toContainText("Saved Blocked");
  await expect(page.locator("#run-meta")).toContainText("Revision 1");
  await expect(page.locator("#history")).toContainText(
    "fictional power adapter unavailable",
  );
  await expect(page.locator("#coverage-summary")).toContainText("0 executed");
});
