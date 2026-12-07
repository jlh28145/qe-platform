// Capture real synthetic UI sections only. No browser chrome, storage or auth traces.
import { chromium, expect } from "@playwright/test";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
process.umask(0o077);
const directory = resolve(process.argv[2]);
const output = resolve(process.argv[3]);
const manifest = JSON.parse(
  readFileSync(resolve(directory, "verified-runs.json")),
);
const origin = new URL(manifest.origin);
if (
  origin.protocol !== "http:" ||
  origin.hostname !== "127.0.0.1" ||
  origin.pathname !== "/"
)
  throw new Error("Only a verified isolated loopback demo is supported");
const credentials = JSON.parse(
  readFileSync(resolve(directory, "identity/credentials.json")),
);
mkdirSync(output, { recursive: true, mode: 0o700 });
const browser = await chromium.launch();
async function signedIn(role, path) {
  const context = await browser.newContext({
    viewport: { width: 1280, height: 960 },
  });
  const page = await context.newPage();
  await page.goto(manifest.origin + path);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.locator("#username").fill(`demo-${role}`);
  await page.locator("#password").fill(credentials.users[`demo-${role}`]);
  await page.locator("#kc-login").click();
  await expect(page.locator("#session")).toContainText("Signed in");
  return { context, page };
}
try {
  const { context, page } = await signedIn("admin", "/ui/");
  await page.locator("#project-key").fill("lumen-demo");
  await page
    .getByRole("button", { name: "Browse project", exact: true })
    .click();
  await expect(page.locator("#project-runs article")).toHaveCount(3);
  await page
    .locator("#project-runs")
    .screenshot({ path: resolve(output, "project-workspace.png") });
  await page.locator("#compare-left").fill(manifest.run_a);
  await page.locator("#compare-right").fill(manifest.run_b);
  await page.getByRole("button", { name: "Compare runs", exact: true }).click();
  const comparison = page.locator("#comparison-result");
  await expect(comparison).toContainText("Same published plan version.");
  await expect(comparison).toContainText("passed → not_run");
  for (const detail of await comparison.locator("details").all()) {
    const label = await detail.locator("summary").textContent();
    if (label.endsWith("/build_id") || label.endsWith("/firmware"))
      await detail.locator("summary").click();
  }
  await expect(comparison).toContainText("portfolio-build-A");
  await expect(comparison).toContainText("fictional-fw-B");
  await comparison.screenshot({ path: resolve(output, "run-comparison.png") });
  await page.goto(`${manifest.origin}/runs/${manifest.run_a}/execute`);
  await expect(page.locator("#coverage-summary")).toContainText("Revision 4");
  const gates = page.locator("#gate-history");
  await expect(gates).toContainText("Evaluation 1 · Fail · Run revision 3");
  await expect(gates).toContainText("Evaluation 2 · Pass · Run revision 4");
  await gates
    .locator("article")
    .first()
    .getByRole("button", { name: "Inspect evaluation", exact: true })
    .click();
  await expect(gates).toContainText("TC-DEVICE-01 · failed");
  await gates
    .locator("..")
    .screenshot({ path: resolve(output, "gate-history.png") });
  await context.close();
  const operator = await signedIn(
    "executor",
    `/runs/${manifest.operator_run}/execute`,
  );
  await expect(operator.page.locator("#coverage-summary")).toContainText(
    "Revision 0",
  );
  await operator.page.locator("#target-select").selectOption({ index: 1 });
  await operator.page.locator("#confirm-target").check();
  await operator.page.locator("#outcome").selectOption("blocked");
  await operator.page
    .locator("#observation")
    .fill("Synthetic showcase: fictional power adapter unavailable.");
  await operator.page
    .locator(".execution-grid")
    .screenshot({ path: resolve(output, "operator-workflow.png") });
  await operator.page
    .getByRole("button", { name: "Save attempt", exact: true })
    .click();
  await expect(operator.page.locator("#notice")).toContainText("Saved Blocked");
  await expect(operator.page.locator("#coverage-summary")).toContainText(
    "Revision 1",
  );
  await operator.context.close();
  console.log(
    "Captured four authentic synthetic showcase screenshots; operator save verified.",
  );
} finally {
  await browser.close();
}
