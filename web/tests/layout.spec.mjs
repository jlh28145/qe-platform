import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

const base = process.env.QE_BROWSER_URL;
const run = process.env.QE_BROWSER_RUN;
test.skip(!base || !run, "Requires the isolated API/provider browser fixture");

test("run metadata stays within narrow viewports with fallback fonts", async ({
  page,
}) => {
  const credentials = JSON.parse(
    readFileSync("../.local/identity/credentials.json", "utf8"),
  ).users;
  await page.goto(`${base}/runs/${run}/execute`);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.locator("#username").fill("demo-executor");
  await page.locator("#password").fill(credentials["demo-executor"]);
  await page.locator("#kc-login").click();
  await expect(page.locator("#workspace")).toBeVisible();
  for (const font of ["Arial, sans-serif", "monospace"]) {
    await page.evaluate((font) => {
      document.documentElement.style.fontFamily = font;
      // Long build tags are valid profile strings; do not mutate test history to render one.
      document.querySelector("#run-meta").textContent =
        "build-" + "a".repeat(200);
    }, font);
    for (const width of [320, 390, 768]) {
      await page.setViewportSize({ width, height: 844 });
      const layout = await page.evaluate(() => ({
        viewport: innerWidth,
        scroll: document.documentElement.scrollWidth,
        offenders: [...document.querySelectorAll("main *")]
          .filter(
            (element) => element.getBoundingClientRect().right > innerWidth,
          )
          .slice(0, 8)
          .map((element) => ({ tag: element.tagName, id: element.id })),
      }));
      expect(layout.scroll, JSON.stringify(layout)).toBeLessThanOrEqual(
        layout.viewport,
      );
    }
  }
});
