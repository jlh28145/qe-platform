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
  await context.close();
  console.log(`Recorded synthetic demo tour and screenshots in ${output}`);
} finally {
  await browser.close();
}
