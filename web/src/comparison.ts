// Read-only comparison renders producer strings as text, never HTML.
type Json = Record<string, any>;
type Api = (path: string) => Promise<Json>;
const $ = <T extends HTMLElement = HTMLElement>(id: string) =>
  document.getElementById(id) as T;
function el(tag: string, text = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
export function mountComparison(
  api: Api,
  notify: (message: string, error?: boolean) => void,
  download: (path: string, filename: string) => Promise<void>,
) {
  $("comparison-form").onsubmit = async (event) => {
    event.preventDefault();
    const fields = $<HTMLFieldSetElement>("comparison-fields");
    const output = $("comparison-result");
    output.replaceChildren();
    fields.disabled = true;
    try {
      const params = new URLSearchParams();
      for (const side of ["left", "right"]) {
        params.set(
          `${side}_run_id`,
          $<HTMLInputElement>(`compare-${side}`).value.trim(),
        );
        const revision = $<HTMLInputElement>(`compare-${side}-revision`).value;
        if (revision !== "") params.set(`${side}_revision`, revision);
      }
      const result = await api(`/api/v1/run-comparison?${params}`);
      output.append(el("h3", "Pinned run comparison"));
      const pinned = new URLSearchParams({
        left_run_id: result.left.run.run_id,
        right_run_id: result.right.run.run_id,
        left_revision: String(result.left.run.revision),
        right_revision: String(result.right.run.revision),
      });
      const downloads = el("div");
      downloads.className = "inline";
      for (const format of ["json", "markdown"]) {
        const button = el(
          "button",
          format === "json"
            ? "Download comparison JSON"
            : "Download comparison Markdown",
        ) as HTMLButtonElement;
        button.type = "button";
        button.onclick = async () => {
          button.disabled = true;
          try {
            const extension = format === "json" ? "json" : "md";
            await download(
              `/api/v1/run-comparison/report?${pinned}&format=${format}`,
              `qe-comparison-${result.left.run.run_id}-r${result.left.run.revision}-${result.right.run.run_id}-r${result.right.run.revision}.${extension}`,
            );
          } catch {
            notify(
              "Could not download comparison. Sign in again and check access.",
              true,
            );
          } finally {
            button.disabled = false;
          }
        };
        downloads.append(button);
      }
      output.append(downloads);

      output.append(
        el(
          "p",
          result.same_plan_version
            ? "Same published plan version."
            : "Different published plan versions. Review definition changes before interpreting outcomes.",
        ),
      );
      for (const side of ["left", "right"]) {
        const report = result[side];
        $<HTMLInputElement>(`compare-${side}-revision`).value = String(
          report.run.revision,
        );
        const link = el(
          "a",
          `${side === "left" ? "Left" : "Right"}: ${report.run.run_id} · Revision ${report.run.revision}`,
        ) as HTMLAnchorElement;
        link.href = `/runs/${report.run.run_id}/execute`;
        output.append(
          link,
          el(
            "p",
            `${report.totals.passed} passed · ${report.totals.failed} failed · ${report.totals.blocked} blocked · ${report.totals.skipped} skipped · ${report.totals.not_run} not run`,
          ),
        );
      }
      const list = el("ul");
      for (const item of result.cases)
        list.append(
          el(
            "li",
            `${item.case_id}: ${item.left_status ?? "not selected"} → ${item.right_status ?? "not selected"} · ${item.selection.replaceAll("_", " ")}${item.definition_changed ? " · Definition changed" : ""}`,
          ),
        );
      output.append(el("h3", "Case outcomes (left → right)"), list);
      output.append(el("h3", "Frozen context differences"));
      if (!result.context_differences.length)
        output.append(el("p", "No frozen context differences."));
      for (const diff of result.context_differences) {
        const detail = el("details");
        detail.append(
          el("summary", diff.path),
          el(
            "pre",
            `Left: ${diff.left_present ? JSON.stringify(diff.left, null, 2) : "(absent)"}\nRight: ${diff.right_present ? JSON.stringify(diff.right, null, 2) : "(absent)"}`,
          ),
        );
        output.append(detail);
      }
      output.append(
        el(
          "p",
          "These are independent revision snapshots, not one simultaneous read or a release decision. Case outcomes summarize across targets; target differences do not establish per-target coverage.",
        ),
      );
      const provenance = el("details");
      provenance.append(
        el("summary", "Comparison provenance"),
        el(
          "pre",
          JSON.stringify(
            {
              algorithm: result.algorithm,
              input_digest: result.input_digest,
              left_report_digest: result.left.input_digest,
              right_report_digest: result.right.input_digest,
            },
            null,
            2,
          ),
        ),
      );
      output.append(provenance);
      notify(
        "Comparison loaded. Revisions are now pinned; clear either revision to read its latest state.",
      );
    } catch {
      notify(
        "Could not compare runs. Check both IDs, revisions and project access.",
        true,
      );
    } finally {
      fields.disabled = false;
    }
  };
}
