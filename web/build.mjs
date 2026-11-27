import { build } from "esbuild";
import { mkdir, copyFile } from "node:fs/promises";
const outdir = "../src/qe_platform/web_assets";
await mkdir(outdir, { recursive: true });
await build({
  entryPoints: ["src/main.ts"],
  bundle: true,
  minify: true,
  format: "esm",
  target: "es2022",
  outfile: `${outdir}/app.js`,
});
await copyFile("src/style.css", `${outdir}/style.css`);
await copyFile("src/index.html", `${outdir}/index.html`);
