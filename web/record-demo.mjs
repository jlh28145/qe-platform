// Record a read-only tour of the separately verified synthetic Docker demo.
import { chromium, expect } from "@playwright/test";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
process.umask(0o077);
const directory = resolve(process.argv[2] || "../.local/docker-demo");
const manifest = JSON.parse(
  readFileSync(resolve(directory, "verified-runs.json"), "utf8"),
);
const url = new URL(manifest.origin);
if (
  url.protocol !== "http:" ||
  url.hostname !== "127.0.0.1" ||
  url.pathname !== "/"
)
  throw new Error("Recording supports only the isolated loopback demo");
const credentials = JSON.parse(
  readFileSync(resolve(directory, "identity/credentials.json"), "utf8"),
);
const output = resolve(directory, "recording");
mkdirSync(output, { recursive: true, mode: 0o700 });
const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  recordVideo: { dir: output, size: { width: 1440, height: 1000 } },
  acceptDownloads: true,
});
try {
  const page = await context.newPage();
  await page.goto(`${manifest.origin}/runs/${manifest.run_a}/execute`);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.locator("#username").fill("demo-admin");
  await page.locator("#password").fill(credentials.users["demo-admin"]);
  await page.locator("#kc-login").click();
  await expect(page.locator("#summary-digest")).toContainText("Revision 4");
  await expect(page.locator("#coverage-summary")).toContainText(
    "2 case/scope pairs",
  );
  await expect(page.locator("#coverage-digest")).toContainText("sha256:");
  await page.screenshot({ path: resolve(output, "run-a-summary.png") });
  await page.waitForTimeout(1500);
  const original = page.locator("#gate-history > article").first();
  await original
    .getByRole("button", { name: "Inspect evaluation", exact: true })
    .click();
  await expect(original).toContainText("TC-DEVICE-01 · failed");
  await expect(page.locator("#gate-history")).toContainText(
    "Evaluation 2 · Pass · Run revision 4",
  );
  await original.scrollIntoViewIfNeeded();
  await page.screenshot({
    path: resolve(output, "immutable-gate-history.png"),
  });
  await page.waitForTimeout(2000);
  await page.locator("#gate-history > article").last().scrollIntoViewIfNeeded();
  await page.waitForTimeout(1500);
  await page
    .getByRole("button", { name: "Download Markdown", exact: true })
    .scrollIntoViewIfNeeded();
  const download = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "Download Markdown", exact: true })
    .click();
  await (await download).saveAs(resolve(output, "run-a-report.md"));
  await page.goto(`${manifest.origin}/runs/${manifest.run_b}/execute`);
  await expect(page.locator("#run-meta")).toContainText("Revision 0");
  await expect(
    page.getByText("portfolio-build-B", { exact: true }),
  ).toBeVisible();
  await page.screenshot({
    path: resolve(output, "run-b-independent-context.png"),
  });
  await page.waitForTimeout(2000);

  // The comparison is a real read-only API projection of two pinned revisions.
  // Do not rely on project-list ordering: demo histories may contain older runs.
  await page.goto(`${manifest.origin}/ui/`);
  await expect(page.locator("#project-hub")).toBeVisible();
  await page.locator("#project-key").fill("lumen-demo");
  await page
    .getByRole("button", { name: "Browse project", exact: true })
    .click();
  await expect(page.locator("#project-runs article").first()).toBeVisible();
  await page.locator("#compare-left").fill(manifest.run_a);
  await page.locator("#compare-left-revision").fill("4");
  await page.locator("#compare-right").fill(manifest.run_b);
  await page.locator("#compare-right-revision").fill("0");
  await page
    .getByRole("button", { name: "Compare runs", exact: true })
    .click();
  const comparison = page.locator("#comparison-result");
  await expect(comparison).toContainText("Same published plan version.");
  await expect(comparison).toContainText("passed → not_run");
  for (const detail of await comparison.locator("details").all()) {
    const summary = await detail.locator("summary").textContent();
    if (summary?.endsWith("/build_id") || summary?.endsWith("/firmware")) {
      await detail.locator("summary").click();
    }
  }
  await expect(comparison).toContainText("portfolio-build-A");
  await expect(comparison).toContainText("fictional-fw-B");
  await comparison.scrollIntoViewIfNeeded();
  await page.screenshot({
    path: resolve(output, "pinned-run-comparison.png"),
  });
  await page.waitForTimeout(4500);
  await context.close();
  console.log(
    `Recorded read-only synthetic run/gate/comparison tour in ${output}`,
  );
} finally {
  await browser.close();
}
