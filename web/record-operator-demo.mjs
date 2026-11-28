// Explicit write demonstration on the fresh synthetic operator run from verify_docker_demo.py.
import { chromium, expect } from "@playwright/test";
import { readFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
process.umask(0o077);
const directory = resolve(process.argv[2] || "../.local/docker-demo");
const manifest = JSON.parse(
  readFileSync(resolve(directory, "verified-runs.json"), "utf8"),
);
const origin = new URL(manifest.origin);
if (
  origin.protocol !== "http:" ||
  origin.hostname !== "127.0.0.1" ||
  origin.pathname !== "/"
)
  throw new Error("Use only the isolated loopback demo");
if (!manifest.operator_run)
  throw new Error("Run the updated demo verifier first");
const credentials = JSON.parse(
  readFileSync(resolve(directory, "identity/credentials.json"), "utf8"),
);
const output = resolve(directory, "operator-recording");
mkdirSync(output, { recursive: true, mode: 0o700 });
const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 1280, height: 900 },
  recordVideo: { dir: output, size: { width: 1280, height: 900 } },
});
try {
  const page = await context.newPage();
  await page.goto(`${manifest.origin}/runs/${manifest.operator_run}/execute`);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.locator("#username").fill("demo-executor");
  await page.locator("#password").fill(credentials.users["demo-executor"]);
  await page.locator("#kc-login").click();
  await expect(page.locator("#coverage-summary")).toContainText("Revision 0");
  async function tabTo(selector) {
    for (let count = 0; count < 100; count++) {
      if (
        await page
          .locator(selector)
          .evaluate((element) => element === document.activeElement)
      )
        return;
      await page.keyboard.press("Tab");
    }
    throw new Error("Keyboard navigation did not reach the required control");
  }
  await tabTo("#target-select");
  await page.keyboard.press("ArrowDown");
  await tabTo("#confirm-target");
  await page.keyboard.press("Space");
  await tabTo("#outcome");
  for (let count = 0; count < 3; count++)
    await page.keyboard.press("ArrowDown");
  await expect(page.locator("#outcome")).toHaveValue("blocked");
  await tabTo("#observation");
  await page.keyboard.type(
    "Original operator demonstration: fictional power adapter unavailable.",
    { delay: 35 },
  );
  await tabTo("#save-result");
  await page.keyboard.press("Enter");
  await expect(page.locator("#notice")).toContainText("Saved Blocked");
  await expect(page.locator("#coverage-summary")).toContainText("Revision 1");
  await page.screenshot({
    path: resolve(output, "operator-blocked-receipt.png"),
    fullPage: true,
  });
  await page.waitForTimeout(1800);
  console.log(
    `Recorded keyboard-only synthetic operator workflow in ${output}`,
  );
} finally {
  await context.close();
  await browser.close();
}
