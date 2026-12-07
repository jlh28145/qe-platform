import { mountComparison } from "./comparison";
import { mountProjects } from "./projects";
import { UserManager, WebStorageStateStore } from "oidc-client-ts";

type Json = Record<string, any>;
type Pending = { run: string; action: string; key: string; body: Json };
const $ = <T extends HTMLElement = HTMLElement>(id: string) =>
  document.getElementById(id) as T;
const text = (id: string, value: string) => {
  $(id).textContent = value;
};
function node(tag: string, value = "", className = "") {
  const e = document.createElement(tag);
  e.textContent = value;
  e.className = className;
  return e;
}
const statuses: Record<string, string> = {
  not_run: "Not run",
  passed: "Passed",
  failed: "Failed",
  blocked: "Blocked",
  skipped: "Skipped",
  created: "Created",
  in_progress: "In progress",
  completed: "Completed",
  cancelled: "Cancelled",
};
function badge(value: string) {
  return node("span", statuses[value] || value, `badge status-${value}`);
}
function notify(message: string, error = false) {
  text("notice", message);
  $("notice").className = error ? "error" : "";
}
const storageKey = "qe.pending-write.v1";
let manager: UserManager;
let run: Json | undefined;
let permissions: Json = {};
let selected = 0;
let busy = false;
let historyCursor: number | null = null;
let importCursor: number | null = null;
let gateCursor: number | null = null;
let gateBusy = false;
const gatePendingKey = "qe.pending-gate.v1";
let displayedReport: { runId: string; revision: number } | null = null;
let pending: Pending | null = null;
let identityLabel = "";
const pathMatch = location.pathname.match(
  /^\/runs\/([0-9a-f-]{36})\/execute$/i,
);
let runId =
  pathMatch?.[1] ||
  (location.pathname === "/ui/" ? "" : sessionStorage.getItem("qe.open-run")) ||
  "";
if (pathMatch) sessionStorage.setItem("qe.open-run", runId);
if (location.pathname === "/ui/") sessionStorage.removeItem("qe.open-run");

function savePending(value: Pending | null) {
  pending = value;
  if (value) sessionStorage.setItem(storageKey, JSON.stringify(value));
  else sessionStorage.removeItem(storageKey);
}
function uuid(value: string) {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}
class ApiError extends Error {
  constructor(
    public status: number,
    public body: Json,
  ) {
    super(body.message || body.detail || "Request failed");
  }
}
async function api(
  path: string,
  method = "GET",
  body?: Json,
  key?: string,
): Promise<Json> {
  const user = await manager.getUser();
  if (!user || user.expired)
    throw new ApiError(401, {
      message:
        "Your sign-in expired. Sign in again; any pending submission is retained in this tab.",
    });
  const headers: Record<string, string> = {
    Authorization: `Bearer ${user.access_token}`,
  };
  if (body) headers["Content-Type"] = "application/json";
  if (key) headers["Idempotency-Key"] = key;
  const response = await fetch(path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
    credentials: "omit",
    cache: "no-store",
  });
  const result = await response.json();
  if (!response.ok) throw new ApiError(response.status, result);
  return result;
}
function errorMessage(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401)
      return "Sign-in is no longer valid. Sign in again; the pending submission stays available for retry.";
    if (error.body.code === "STALE_RUN")
      return "Another submission changed this run. Your input is retained. Refresh, review the latest results, then submit deliberately with the new revision.";
    if (error.body.code === "RUN_CLOSED")
      return "This run is closed. Refresh to inspect its final state; new outcomes cannot be saved.";
    if (error.body.code === "RUN_INCOMPLETE")
      return "Some case/target pairs have no outcome. Record every pair before completing the run.";
    if (error.status === 403)
      return "Your signed-in account does not have permission for this action.";
    if (error.status === 404) return "That run was not found. Check its ID.";
    return error.message;
  }
  return "The request could not be confirmed. Check your connection, then retry the same submission.";
}
function values(container: HTMLElement, data: Json) {
  for (const [key, value] of Object.entries(data)) {
    const row = node("div", "", "context-value");
    row.append(
      node("span", key.replaceAll("_", " ")),
      node(
        "span",
        typeof value === "object" ? JSON.stringify(value) : String(value),
      ),
    );
    container.append(row);
  }
}
let evidenceCounter = 0;
function addEvidence(data: Json = {}) {
  if ($("evidence-editor").children.length >= 20) {
    notify("At most 20 references per attempt.", true);
    return;
  }
  const entry = node("fieldset", "", "evidence-entry");
  entry.append(node("legend", "Evidence reference"));
  function field(
    name: string,
    label: string,
    options?: string[],
    initial?: string,
  ) {
    const id = `evidence-${++evidenceCounter}`;
    const caption = node("label", label) as HTMLLabelElement;
    caption.htmlFor = id;
    const input = document.createElement(options ? "select" : "input") as
      | HTMLInputElement
      | HTMLSelectElement;
    input.id = id;
    input.dataset.field = name;
    if (options)
      for (const value of options)
        input.append(new Option(value.replaceAll("_", " "), value));
    if (input instanceof HTMLInputElement)
      input.maxLength = name === "locator" ? 2000 : 200;
    input.value = initial ?? data[name] ?? "";
    entry.append(caption, input);
    return input;
  }
  field(
    "kind",
    "Evidence kind",
    ["log", "video", "photo", "report", "trace", "other"],
    data.kind || "log",
  );
  field(
    "locator_type",
    "Reference type",
    ["artifact_id", "https_uri"],
    data.locator_type || "artifact_id",
  );
  const locator = field("locator", "Existing evidence ID or HTTPS URL");
  locator.required = true;
  field("label", "Description (optional)");
  const details = node("details");
  details.append(node("summary", "Step, checksum and native clock (optional)"));
  const start = entry.children.length;
  const step = field("step_index", "Step number (1-based)") as HTMLInputElement;
  step.type = "number";
  step.min = "1";
  step.step = "1";
  field("content_type", "Content type, e.g. text/plain");
  field("reported_sha256", "Source-reported SHA-256 (unverified)");
  for (const [name, label] of [
    ["domain", "Clock domain, e.g. device_monotonic_since_boot"],
    ["units", "Native units, e.g. milliseconds"],
    ["origin", "Clock origin / boot session"],
    ["native_start", "Native start (preserved as text)"],
    ["native_end", "Native end (preserved as text)"],
    ["source", "Recorder / source label"],
  ]) {
    field(name, label, undefined, data.timebase?.[name] || "");
  }
  for (const child of Array.from(entry.children).slice(start))
    details.append(child);
  details.append(
    node(
      "p",
      "Clock alignment is unknown. Source values are not converted or synchronized.",
      "muted",
    ),
  );
  entry.append(details);
  const remove = node(
    "button",
    "Remove reference",
    "secondary",
  ) as HTMLButtonElement;
  remove.type = "button";
  remove.onclick = () => entry.remove();
  entry.append(remove);
  $("evidence-editor").append(entry);
}
function collectEvidence(): Json[] {
  return Array.from($("evidence-editor").children).map((entry) => {
    const result: Json = {};
    const timebase: Json = {};
    for (const input of entry.querySelectorAll<
      HTMLInputElement | HTMLSelectElement
    >("[data-field]")) {
      const name = input.dataset.field!;
      if (!input.value) continue;
      if (
        [
          "domain",
          "units",
          "origin",
          "native_start",
          "native_end",
          "source",
        ].includes(name)
      )
        timebase[name] = input.value;
      else
        result[name] =
          name === "step_index" ? Number(input.value) : input.value;
    }
    if (Object.keys(timebase).length) {
      if (!timebase.domain || !timebase.units)
        throw new Error("Provide both clock domain and native units.");
      result.timebase = timebase;
    }
    return result;
  });
}
$("add-evidence").onclick = () => addEvidence();
function caseIndex(id: string) {
  return run?.cases.findIndex((item: Json) => item.run_case_id === id) ?? 0;
}
function renderCase(reset = true) {
  if (!run) return;
  const current = run.cases[selected];
  $("case-heading").replaceChildren(
    node("p", current.case_id, "eyebrow"),
    node("h2", current.definition.title),
    badge(current.status),
  );
  if (current.definition.test_type === "automated")
    $("case-heading").append(
      node(
        "p",
        "Manual observation only. This screen does not launch automation.",
        "muted",
      ),
    );
  $("steps").replaceChildren();
  for (const step of current.definition.steps) {
    const li = node("li");
    li.append(
      node("strong", "Action"),
      node("p", step.action),
      node("strong", "Expected result"),
      node("p", step.expected),
    );
    $("steps").append(li);
  }
  $("case-list").replaceChildren();
  run.cases.forEach((item: Json, index: number) => {
    const button = node("button", item.definition.title) as HTMLButtonElement;
    button.type = "button";
    button.setAttribute("aria-current", String(index === selected));
    button.append(
      node(
        "small",
        `${item.case_id} · ${statuses[item.status]} · ${item.attempt_count} attempts`,
      ),
    );
    button.disabled = Boolean(pending) || busy;
    button.onclick = () => {
      selected = index;
      renderCase();
    };
    $("case-list").append(button);
  });
  text(
    "progress",
    `${run.cases.filter((c: Json) => c.status !== "not_run").length} of ${run.cases.length} cases recorded`,
  );
  const closed = ["completed", "cancelled"].includes(run.status);
  const retryAttempt = pending?.action === "attempts";
  const canExecute = permissions.execute === true && (!closed || retryAttempt);
  $("result-form").hidden = !canExecute;
  $("read-only").hidden = canExecute;
  text(
    "read-only",
    closed
      ? "This run is closed. Every recorded attempt remains available below."
      : "Read-only access. Sign in with an executor or admin account to record outcomes.",
  );
  $<HTMLFieldSetElement>("result-fields").disabled = busy;
  for (const id of [
    "outcome",
    "observation",
    "target-select",
    "confirm-target",
  ])
    $<HTMLInputElement>(id).disabled = Boolean(pending) || busy;
  for (const input of document.querySelectorAll<
    HTMLInputElement | HTMLButtonElement | HTMLSelectElement
  >(
    "#evidence-editor input, #evidence-editor select, #evidence-editor button, #add-evidence",
  ))
    input.disabled = Boolean(pending) || busy;
  text("save-result", retryAttempt ? "Retry same submission" : "Save attempt");
  $("save-result").hidden = Boolean(pending && !retryAttempt);
  $("discard").hidden = !pending;
  $("global-discard").hidden = !pending;
  text(
    "pending-note",
    pending
      ? "A delivery is pending. Retry preserves its original key, actor and revision. Discard only if you intend to abandon this delivery."
      : "Each save appends a new attempt. Earlier results stay in history.",
  );
  $("target-choice").hidden = !run.targets.length;
  if (reset) {
    $<HTMLFormElement>("result-form").reset();
    $("evidence-editor").replaceChildren();
    if (retryAttempt && pending)
      for (const reference of pending.body.evidence_references || [])
        addEvidence(reference);
    $("target-select").replaceChildren(new Option("Choose a target", ""));
    for (const target of run.targets) {
      const snapshot = target.context.snapshot;
      $("target-select").append(
        new Option(
          `${snapshot.target.asset_id} · ${JSON.stringify(snapshot.values)}`,
          target.run_target_id,
        ),
      );
    }
    if (retryAttempt && pending) {
      $<HTMLSelectElement>("outcome").value = pending.body.outcome;
      $<HTMLTextAreaElement>("observation").value = pending.body.observation;
      $<HTMLSelectElement>("target-select").value =
        pending.body.run_target_id || "";
      $<HTMLInputElement>("confirm-target").checked = Boolean(
        pending.body.run_target_id,
      );
    }
  }
  for (const input of document.querySelectorAll<
    HTMLInputElement | HTMLButtonElement | HTMLSelectElement
  >(
    "#evidence-editor input, #evidence-editor select, #evidence-editor button, #add-evidence",
  ))
    input.disabled = Boolean(pending) || busy;
  const canClose =
    permissions.close_run === true &&
    (!closed || Boolean(pending && !retryAttempt));
  $("close-reason").hidden = !canClose;
  document
    .querySelector('label[for="close-reason"]')
    ?.toggleAttribute("hidden", !canClose);
  for (const action of ["complete", "cancel-run"]) {
    const button = $<HTMLButtonElement>(action);
    const kind = action === "complete" ? "complete" : "cancel";
    button.hidden = !canClose || Boolean(pending && pending.action !== kind);
    button.disabled = busy;
    button.textContent =
      pending?.action === kind
        ? `Retry ${kind} submission`
        : action === "complete"
          ? "Complete run"
          : "Cancel run";
  }
  $<HTMLTextAreaElement>("close-reason").disabled = Boolean(pending) || busy;
  if (pending && pending.action !== "attempts")
    $<HTMLTextAreaElement>("close-reason").value = pending.body.reason;
  text(
    "closure",
    run.closure
      ? `${statuses[run.closure.status]} · ${run.closure.recorded_at}\n${run.closure.reason}\nRecorded by ${run.closure.actor.subject}`
      : canClose
        ? ""
        : "Closure requires an author or admin account.",
  );
}
async function refresh(reset = false) {
  const next = await api(`/api/v1/runs/${runId}`);
  const identity = await api(
    `/api/v1/projects/${encodeURIComponent(next.project_id)}/identity`,
  );
  permissions = Object.fromEntries(
    identity.permissions.map((action: string) => [action, true]),
  );
  run = next;
  if (pending && pending.run === runId && pending.action === "attempts")
    selected = Math.max(0, caseIndex(pending.body.run_case_id));
  $("welcome").hidden = true;
  $("workspace").hidden = false;
  text("project", next.project_id);
  text("run-title", next.published_label);
  text(
    "run-meta",
    `${statuses[next.status]} · Revision ${next.revision} · ${next.run_id}`,
  );
  $("environment").replaceChildren();
  values($("environment"), next.environment.snapshot.values);
  $("targets").replaceChildren();
  for (const target of next.targets) {
    $("targets").append(
      node(
        "h3",
        `${target.context.snapshot.target.asset_id} — ${target.context.snapshot.target.label}`,
      ),
    );
    values($("targets"), target.context.snapshot.values);
  }
  if (!next.targets.length)
    $("targets").append(node("p", "Software-only run; no selected targets."));
  text(
    "provenance",
    JSON.stringify(
      {
        plan_version_id: next.plan_version_id,
        plan_digest: next.plan_digest,
        environment_digest: next.environment.canonical_digest,
        created_at: next.created_at,
        created_by: next.created_by,
        targets: next.targets.map((t: Json) => ({
          run_target_id: t.run_target_id,
          digest: t.context.canonical_digest,
        })),
      },
      null,
      2,
    ),
  );
  const user = await manager.getUser();
  identityLabel = `${user?.profile.preferred_username || "Signed in"} · ${identity.roles.join(", ")}`;
  renderSession(true);
  renderCase(reset);
  await loadHistory(true);
  await loadImports(true);
  await loadSummary();
  await loadGates(true);
  await loadCoverage();
}
async function loadCoverage() {
  if (!run) return;
  const id = run.run_id;
  const revision = run.revision;
  text("coverage-summary", `Loading coverage for revision ${revision}…`);
  text("coverage-digest", "");
  $("coverage-scopes").replaceChildren();
  const data = await api(`/api/v1/runs/${id}/coverage?revision=${revision}`);
  if (run?.run_id !== id || run.revision !== revision) return;
  text(
    "coverage-summary",
    `Revision ${data.run.revision} · ${data.totals.selected} case/scope pairs · ${data.totals.executed} executed · ${data.totals.not_run} not run · ${data.totals.failed} failed`,
  );
  text("coverage-digest", data.input_digest);
  $("coverage-scopes").replaceChildren();
  data.scopes.forEach((scope: Json, index: number) => {
    const detail = node("details") as HTMLDetailsElement;
    detail.open = index === 0;
    const cells = data.rows.map((row: Json) => row.cells[index]);
    detail.append(
      node(
        "summary",
        `${scope.asset_id ? scope.asset_id + " · " : ""}${scope.label} · ${cells.filter((cell: Json) => cell.status === "not_run").length} not run · ${cells.filter((cell: Json) => cell.status === "failed").length} failed`,
      ),
    );
    if (scope.target_id) {
      const identifiers = node("details");
      identifiers.append(
        node("summary", "Target identifiers"),
        node(
          "p",
          `Target ${scope.target_id} · Run target ${scope.run_target_id}`,
          "muted",
        ),
      );
      detail.append(identifiers);
    }
    const list = node("ul");
    data.rows.forEach((row: Json) => {
      const cell = row.cells[index];
      const item = node(
        "li",
        `${row.case_id} · ${row.title} · ${statuses[cell.status]} · ${cell.attempt_count} attempt${cell.attempt_count === 1 ? "" : "s"}`,
      );
      if (cell.latest_attempt_id)
        item.append(
          node(
            "small",
            ` · Revision ${cell.latest_revision} · Attempt ${cell.latest_attempt_id}`,
          ),
        );
      list.append(item);
    });
    detail.append(list);
    $("coverage-scopes").append(detail);
  });
}
async function loadHistory(reset = false) {
  if (reset) {
    historyCursor = 0;
    $("history").replaceChildren();
  }
  if (historyCursor === null) return;
  const page = await api(
    `/api/v1/runs/${runId}/attempts?after_revision=${historyCursor}&limit=25`,
  );
  for (const item of page.items) {
    const entry = node("article", "", "attempt");
    const caseName =
      run?.cases.find((c: Json) => c.run_case_id === item.run_case_id)
        ?.definition.title || item.run_case_id;
    entry.append(
      node("h3", `${caseName} · Revision ${item.revision}`),
      badge(item.outcome),
      node("p", item.observation || "No observation entered."),
    );
    entry.append(
      node(
        "p",
        `${item.recorded_at} · ${item.actor.subject} · ${item.source_id}`,
        "muted",
      ),
    );
    for (const reference of item.evidence_references || []) {
      const evidence = node("section", "", "evidence-read");
      evidence.append(
        node(
          "h3",
          `${reference.kind}: ${reference.label || reference.locator}`,
        ),
        node("p", reference.locator),
        node(
          "p",
          "External reference · Availability and checksum unverified",
          "muted",
        ),
      );
      if (reference.step_index)
        evidence.append(node("p", `Step ${reference.step_index}`));
      if (reference.timebase) {
        evidence.append(
          node(
            "p",
            `Clock: ${reference.timebase.domain} · Units: ${reference.timebase.units} · Alignment unknown`,
          ),
        );
        const metadata = node("div");
        values(
          metadata,
          Object.fromEntries(
            Object.entries(reference.timebase).filter(
              ([key, value]) =>
                !["domain", "units"].includes(key) &&
                value !== null &&
                value !== "",
            ),
          ),
        );
        evidence.append(metadata);
      }
      if (reference.reported_sha256)
        evidence.append(
          node("p", `Source-reported SHA-256: ${reference.reported_sha256}`),
        );
      entry.append(evidence);
    }
    const details = node("details");
    details.append(
      node("summary", "Receipt and target"),
      node(
        "pre",
        JSON.stringify(
          {
            attempt_id: item.attempt_id,
            run_target_id: item.run_target_id,
            submission_id: item.submission_id,
            payload_digest: item.payload_digest,
            client_recorded_at: item.client_recorded_at,
            import_receipt_id: item.import_receipt_id,
          },
          null,
          2,
        ),
      ),
    );
    entry.append(details);
    $("history").append(entry);
  }
  if (reset && !page.items.length)
    $("history").append(node("p", "No attempts recorded yet.", "muted"));
  historyCursor = page.next_after_revision;
  $("more-history").hidden = historyCursor === null;
}
async function loadImports(reset = false) {
  if (reset) {
    importCursor = 0;
    $("imports").replaceChildren();
  }
  if (importCursor === null) return;
  const page = await api(
    `/api/v1/runs/${runId}/imports?after_revision=${importCursor}&limit=5`,
  );
  for (const item of page.items) {
    const article = node("article", "", "attempt");
    article.append(
      node("h3", `${item.artifact_id} · Revision ${item.revision}`),
      node(
        "p",
        `${item.matched_count} matched · ${item.unresolved_count} unresolved · ${item.framework}`,
      ),
      node("p", item.recorded_at, "muted"),
    );
    const inspect = node(
      "button",
      "Inspect import",
      "secondary",
    ) as HTMLButtonElement;
    inspect.type = "button";
    const detail = node("div");
    inspect.onclick = async () => {
      inspect.disabled = true;
      try {
        const receipt = await api(
          `/api/v1/runs/${runId}/imports/${item.import_id}`,
        );
        detail.replaceChildren(
          node(
            "p",
            `Recorded by ${receipt.actor_kind} / ${receipt.client_id} · ${receipt.actor.subject} · ${receipt.actor.issuer}`,
            "muted",
          ),
          node(
            "p",
            `Original report SHA-256: ${receipt.report_digest}`,
            "muted",
          ),
        );
        let shown = 0;
        const more = node(
          "button",
          "Show more report entries",
          "secondary",
        ) as HTMLButtonElement;
        more.type = "button";
        function appendEntries() {
          const end = Math.min(shown + 25, receipt.entries.length);
          for (const entry of receipt.entries.slice(shown, end)) {
            const row = node("article", "", "evidence-read");
            row.append(
              node(
                "h3",
                `Entry ${entry.source_index} · ${entry.case_id || "Unresolved"}`,
              ),
              node(
                "p",
                `${entry.stable_test_id || "No stable test ID"} · ${entry.outcome}`,
              ),
            );
            if (entry.issue)
              row.append(node("p", entry.issue.replaceAll("_", " ")));
            if (entry.name) row.append(node("p", entry.name));
            if (entry.message) row.append(node("p", entry.message));
            if (entry.attempt_revision)
              row.append(
                node("p", `Saved at revision ${entry.attempt_revision}`),
              );
            if (entry.duration_seconds !== null)
              row.append(
                node(
                  "p",
                  `Reported duration: ${entry.duration_seconds} seconds`,
                ),
              );
            detail.insertBefore(row, more);
          }
          shown = end;
          more.hidden = shown >= receipt.entries.length;
        }
        more.onclick = appendEntries;
        detail.append(more);
        appendEntries();
        inspect.hidden = true;
      } catch (error) {
        inspect.disabled = false;
        notify(errorMessage(error), true);
      }
    };
    article.append(inspect, detail);
    $("imports").append(article);
  }
  if (reset && !page.items.length)
    $("imports").append(node("p", "No automated imports recorded.", "muted"));
  importCursor = page.next_after_revision;
  $("more-imports").hidden = importCursor === null;
}
$("more-imports").onclick = async () => {
  try {
    await loadImports();
  } catch (error) {
    notify(errorMessage(error), true);
  }
};
async function loadSummary() {
  const report = await api(
    `/api/v1/runs/${runId}/summary?revision=${run!.revision}`,
  );
  $("summary-totals").replaceChildren();
  for (const [key, label] of [
    ["selected", "Selected"],
    ["recorded", "Recorded"],
    ["executed", "Executed"],
    ["passed", "Passed"],
    ["failed", "Failed"],
    ["blocked", "Blocked"],
    ["skipped", "Skipped"],
    ["not_run", "Not run"],
  ]) {
    const stat = node("div", "", "summary-stat");
    stat.append(
      node("strong", String(report.totals[key])),
      node("span", label),
    );
    $("summary-totals").append(stat);
  }
  text(
    "summary-imports",
    `${report.totals.attempts} historical attempts · ${report.imports.receipts} imports · ${report.imports.unresolved_entries} unresolved import entries`,
  );
  text(
    "summary-digest",
    `Revision ${report.run.revision} · ${report.input_digest}`,
  );
  displayedReport = { runId: report.run.run_id, revision: report.run.revision };
  $<HTMLButtonElement>("download-json").disabled = false;
  $<HTMLButtonElement>("download-markdown").disabled = false;
}
async function privateDownload(path: string, filename: string) {
  const user = await manager.getUser();
  if (!user || user.expired) throw new Error("Sign in again");
  const response = await fetch(path, {
    headers: { Authorization: `Bearer ${user.access_token}` },
    credentials: "omit",
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok) throw new Error("Download failed");
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function downloadReport(format: "json" | "markdown") {
  if (!displayedReport) return;
  const { revision, runId: id } = displayedReport;
  const buttons = [
    $<HTMLButtonElement>("download-json"),
    $<HTMLButtonElement>("download-markdown"),
  ];
  buttons.forEach((button) => (button.disabled = true));
  try {
    const user = await manager.getUser();
    if (!user || user.expired)
      throw new ApiError(401, { message: "Sign in again before exporting." });
    const response = await fetch(
      `/api/v1/runs/${id}/report?revision=${revision}&format=${format}`,
      {
        headers: { Authorization: `Bearer ${user.access_token}` },
        credentials: "omit",
        cache: "no-store",
      },
    );
    if (!response.ok)
      throw new ApiError(response.status, await response.json());
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `qe-run-${id}-r${revision}.${format === "json" ? "json" : "md"}`;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    notify(
      `Downloaded the report for revision ${revision}. Later results do not change this file.`,
    );
  } catch (error) {
    notify(errorMessage(error), true);
  } finally {
    buttons.forEach((button) => (button.disabled = displayedReport === null));
  }
}
$("download-json").onclick = () => void downloadReport("json");
$("download-markdown").onclick = () => void downloadReport("markdown");
function gatePending(): Json | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(gatePendingKey) || "null");
    return value && value.run_id === runId ? value : null;
  } catch {
    return null;
  }
}
async function loadGates(reset = false) {
  const gateRunId = runId;
  if (reset) {
    gateCursor = 0;
    $("gate-history").replaceChildren();
  }
  const pendingEvaluation = gatePending();
  if (pendingEvaluation)
    $<HTMLSelectElement>("gate-policy").value = String(
      pendingEvaluation.body.policy_version,
    );
  $("evaluate-gate").hidden = permissions.evaluate_gate !== true;
  $<HTMLSelectElement>("gate-policy").disabled =
    gateBusy || Boolean(gatePending()) || permissions.evaluate_gate !== true;
  $<HTMLButtonElement>("evaluate-gate").disabled = gateBusy;
  text(
    "evaluate-gate",
    pendingEvaluation ? "Retry same gate evaluation" : "Record gate evaluation",
  );
  $("discard-gate").hidden = !pendingEvaluation;
  if (gateCursor === null) return;
  const page = await api(
    `/api/v1/runs/${gateRunId}/gate-evaluations?after_sequence=${gateCursor}&limit=10`,
  );
  if (runId !== gateRunId) return;
  for (const item of page.items) {
    const article = node("article", "", "attempt");
    const label =
      { pass: "Pass", fail: "Fail", needs_review: "Needs review" }[
        item.outcome as string
      ] || item.outcome;
    article.append(
      node(
        "h3",
        `Evaluation ${item.sequence} · ${label} · Run revision ${item.run_revision}`,
      ),
      node(
        "p",
        `${item.policy_id} v${item.policy_version} · ${item.evaluated_at}`,
        "muted",
      ),
    );
    if (item.run_revision !== run!.revision)
      article.append(
        node(
          "p",
          `Historical decision. Current run revision is ${run!.revision}.`,
          "muted",
        ),
      );
    const downloads = node("div", "", "inline");
    for (const format of ["json", "markdown"]) {
      const button = node(
        "button",
        format === "json" ? "Download gate JSON" : "Download gate Markdown",
        "secondary",
      ) as HTMLButtonElement;
      button.type = "button";
      button.onclick = async () => {
        button.disabled = true;
        try {
          await privateDownload(
            `/api/v1/runs/${gateRunId}/gate-evaluations/${item.evaluation_id}/report?format=${format}`,
            `qe-gate-${item.evaluation_id}.${format === "json" ? "json" : "md"}`,
          );
        } catch {
          notify(
            "Could not download the stored gate receipt. Check sign-in and project access.",
            true,
          );
        } finally {
          button.disabled = false;
        }
      };
      downloads.append(button);
    }
    article.append(downloads);
    const inspect = node(
      "button",
      "Inspect evaluation",
      "secondary",
    ) as HTMLButtonElement;
    inspect.type = "button";
    const detail = node("div");
    inspect.onclick = async () => {
      inspect.disabled = true;
      try {
        const saved = await api(
          `/api/v1/runs/${gateRunId}/gate-evaluations/${item.evaluation_id}`,
        );
        detail.replaceChildren(
          node(
            "p",
            `Recorded by ${saved.actor.subject} · ${saved.client_id}`,
            "muted",
          ),
        );
        const list = node("ul");
        for (const reason of saved.reasons)
          list.append(
            node(
              "li",
              `${reason.rule_id}: ${reason.outcome.replaceAll("_", " ")} — ${reason.message}${reason.case_ids.length ? " (" + reason.case_ids.join(", ") + ")" : ""}`,
            ),
          );
        detail.append(list);
        if (saved.coverage) {
          detail.append(node("h3", "Stored per-target coverage"));
          const pairs = node("ul");
          for (const reason of saved.reasons)
            for (const pair of reason.affected_pairs || []) {
              pairs.append(
                node(
                  "li",
                  `${pair.case_id} · ${pair.asset_id || "No-target scope"} · ${pair.status.replaceAll("_", " ")}`,
                ),
              );
            }
          detail.append(
            pairs,
            node(
              "p",
              `${saved.coverage.totals.selected} pairs · ${saved.coverage.totals.not_run} not run · Coverage digest ${saved.coverage_digest}`,
            ),
          );
        }
        detail.append(
          node(
            "h3",
            saved.coverage
              ? "Stored across-target case summary"
              : "Stored case outcomes",
          ),
        );
        for (const selected of saved.report.run.cases)
          detail.append(
            node(
              "p",
              `${selected.case_id} · ${selected.status.replaceAll("_", " ")} · ${selected.definition.title}`,
            ),
          );
        const provenance = node("details");
        provenance.append(
          node("summary", "Exact input and policy provenance"),
          node(
            "pre",
            JSON.stringify(
              {
                run_revision: saved.run_revision,
                input_digest: saved.input_digest,
                policy_digest: saved.policy_digest,
                report_digest: saved.report_digest,
                coverage_digest: saved.coverage_digest,
                policy: saved.policy,
              },
              null,
              2,
            ),
          ),
        );
        detail.append(provenance);
        inspect.hidden = true;
      } catch (error) {
        inspect.disabled = false;
        notify(errorMessage(error), true);
      }
    };
    article.append(inspect, detail);
    $("gate-history").append(article);
  }
  if (reset && !page.items.length)
    $("gate-history").append(
      node("p", "No release gate evaluations recorded.", "muted"),
    );
  gateCursor = page.next_after_sequence;
  $("more-gates").hidden = gateCursor === null;
}
$("more-gates").onclick = async () => {
  try {
    await loadGates();
  } catch (error) {
    notify(errorMessage(error), true);
  }
};
$("discard-gate").onclick = () => {
  if (
    !gateBusy &&
    confirm(
      "Discard the unresolved evaluation delivery? It may already be recorded. Inspect history before making another.",
    )
  ) {
    sessionStorage.removeItem(gatePendingKey);
    void loadGates(true);
  }
};
$("evaluate-gate").onclick = async () => {
  if (!run || gateBusy || busy) return;
  let delivery = gatePending();
  if (!delivery) {
    delivery = {
      run_id: runId,
      key: crypto.randomUUID(),
      body: {
        expected_revision: run.revision,
        policy_id: "default-release",
        policy_version: Number($<HTMLSelectElement>("gate-policy").value),
      },
    };
    sessionStorage.setItem(gatePendingKey, JSON.stringify(delivery));
  }
  gateBusy = true;
  $<HTMLSelectElement>("gate-policy").disabled = true;
  updateSessionButtons();
  $<HTMLButtonElement>("evaluate-gate").disabled = true;
  try {
    const result = await api(
      `/api/v1/runs/${runId}/gate-evaluations`,
      "POST",
      delivery.body,
      delivery.key,
    );
    sessionStorage.removeItem(gatePendingKey);
    notify(
      `Recorded gate ${result.outcome.replaceAll("_", " ")} for run revision ${result.run_revision}.`,
    );
    await loadGates(true);
  } catch (error) {
    if (
      error instanceof ApiError &&
      [403, 404, 409, 422].includes(error.status)
    )
      sessionStorage.removeItem(gatePendingKey);
    notify(errorMessage(error), true);
  } finally {
    gateBusy = false;
    $<HTMLSelectElement>("gate-policy").disabled = Boolean(gatePending());
    updateSessionButtons();
    $<HTMLButtonElement>("evaluate-gate").disabled = false;
    text(
      "evaluate-gate",
      gatePending() ? "Retry same gate evaluation" : "Record gate evaluation",
    );
    $("discard-gate").hidden = !gatePending();
  }
};
async function deliver() {
  if (!pending || busy) return;
  busy = true;
  updateSessionButtons();
  renderCase(false);
  try {
    const receipt = await api(
      `/api/v1/runs/${pending.run}/${pending.action}`,
      "POST",
      pending.body,
      pending.key,
    );
    savePending(null);
    notify(
      `Saved ${receipt.outcome ? statuses[receipt.outcome] + " attempt" : statuses[receipt.status]} · Revision ${receipt.revision}. Receipt ${receipt.attempt_id || receipt.event_id}.`,
    );
    try {
      await refresh(true);
    } catch {
      notify("Your submission was saved. Refresh to update the run display.");
    }
  } catch (error) {
    if (
      error instanceof ApiError &&
      [403, 404, 409, 422].includes(error.status)
    )
      savePending(null);
    notify(errorMessage(error), true);
  } finally {
    busy = false;
    updateSessionButtons();
    renderCase(false);
  }
}
function updateSessionButtons() {
  $("session")
    .querySelectorAll("button")
    .forEach((button) => {
      button.disabled = busy || gateBusy;
    });
}
function renderSession(signedIn: boolean) {
  const button = node(
    "button",
    signedIn ? "Switch account / sign in again" : "Sign in",
    "secondary",
  ) as HTMLButtonElement;
  button.onclick = async () => {
    if (busy || gateBusy) return;
    try {
      const user = await manager.getUser();
      if (user)
        await manager.signoutRedirect({
          post_logout_redirect_uri: location.origin + "/ui/signed-out",
          state: { signin: true },
        });
      else
        await manager.signinRedirect({
          prompt: "login",
          nonce: crypto.randomUUID(),
        });
    } catch {
      notify(
        "Sign-in could not start. Check that the identity provider is running.",
        true,
      );
    }
  };
  $("session").replaceChildren(
    node("span", signedIn ? identityLabel || "Signed in" : "Not signed in"),
    button,
  );
  if (signedIn) {
    const logout = node("button", "Sign out", "secondary") as HTMLButtonElement;
    logout.onclick = async () => {
      if (busy || gateBusy) return;
      savePending(null);
      sessionStorage.removeItem("qe.open-run");
      sessionStorage.removeItem("qe.pending-run-create.v1");
      sessionStorage.removeItem(gatePendingKey);
      try {
        await manager.signoutRedirect({
          post_logout_redirect_uri: location.origin + "/ui/signed-out",
          state: { signin: false },
        });
      } catch {
        await manager.removeUser();
        location.assign("/ui/");
      }
    };
    $("session").append(logout);
  }
  updateSessionButtons();
}
$("open-run").onsubmit = async (event) => {
  event.preventDefault();
  const value = $<HTMLInputElement>("run-id").value.trim();
  if (!uuid(value)) {
    notify("Paste a complete run UUID from the run creation response.", true);
    return;
  }
  if (pending && pending.run !== value) {
    notify(
      "Resolve or discard the pending submission before opening another run.",
      true,
    );
    return;
  }
  runId = value;
  sessionStorage.setItem("qe.open-run", value);
  history.replaceState(null, "", `/runs/${value}/execute`);
  try {
    await refresh(true);
  } catch (error) {
    notify(errorMessage(error), true);
  }
};
$("refresh").onclick = async () => {
  if (busy) return;
  try {
    await refresh();
    notify("Run refreshed. Review the current revision before saving.");
  } catch (error) {
    notify(errorMessage(error), true);
  }
};
$("more-history").onclick = async () => {
  try {
    await loadHistory();
  } catch (error) {
    notify(errorMessage(error), true);
  }
};
$("result-form").onsubmit = async (event) => {
  event.preventDefault();
  if (pending) {
    await deliver();
    return;
  }
  if (!run || busy) return;
  const outcome = $<HTMLSelectElement>("outcome").value;
  const observation = $<HTMLTextAreaElement>("observation").value;
  const target = $<HTMLSelectElement>("target-select").value || null;
  if (
    run.targets.length &&
    (!target || !$<HTMLInputElement>("confirm-target").checked)
  ) {
    notify("Select and confirm the frozen target before saving.", true);
    return;
  }
  if (
    !outcome ||
    (["failed", "blocked"].includes(outcome) && !observation.trim())
  ) {
    notify(
      "Choose an outcome and enter an observation for failed or blocked results.",
      true,
    );
    return;
  }
  let references: Json[];
  try {
    references = collectEvidence();
  } catch (error) {
    notify((error as Error).message, true);
    return;
  }
  savePending({
    run: runId,
    action: "attempts",
    key: crypto.randomUUID(),
    body: {
      run_case_id: run.cases[selected].run_case_id,
      run_target_id: target,
      expected_revision: run.revision,
      outcome,
      observation,
      evidence_references: references,
    },
  });
  await deliver();
};
const discardPending = () => {
  if (busy) return;
  if (
    confirm(
      "Abandon the pending delivery? A previous uncertain request may already have been saved. Refresh and inspect history before creating a new attempt.",
    )
  ) {
    savePending(null);
    renderCase(false);
    notify(
      "Pending delivery discarded. Refresh and inspect history before another save.",
    );
  }
};
$("discard").onclick = discardPending;
$("global-discard").onclick = discardPending;
for (const [id, action] of [
  ["complete", "complete"],
  ["cancel-run", "cancel"],
])
  $(id).onclick = async () => {
    if (!run || busy) return;
    if (pending) {
      if (pending.action === action) await deliver();
      return;
    }
    const reason = $<HTMLTextAreaElement>("close-reason").value;
    if (action === "cancel" && !reason.trim()) {
      notify("Enter a reason for cancellation.", true);
      return;
    }
    if (
      !confirm(
        `${action === "complete" ? "Complete" : "Cancel"} this run? It will close to further attempts.`,
      )
    )
      return;
    savePending({
      run: runId,
      action,
      key: crypto.randomUUID(),
      body: { expected_revision: run.revision, reason },
    });
    await deliver();
  };
async function start() {
  try {
    const config = await fetch("/ui/config", { cache: "no-store" }).then((r) =>
      r.json(),
    );
    if (!config.enabled) {
      notify(
        "Sign-in is not configured. Enable the local identity provider before using execution.",
        true,
      );
      return;
    }
    manager = new UserManager({
      authority: config.issuer,
      client_id: config.client_id,
      redirect_uri: location.origin + "/ui/callback",
      response_type: "code",
      response_mode: "fragment",
      scope: "openid",
      automaticSilentRenew: false,
      loadUserInfo: false,
      userStore: new WebStorageStateStore({ store: sessionStorage }),
      stateStore: new WebStorageStateStore({ store: sessionStorage }),
    });
    await manager.clearStaleState();
    if (location.pathname === "/ui/signed-out") {
      const callback = location.href;
      history.replaceState(null, "", "/ui/");
      // Keycloak returns logout state in the query. The manager is configured
      // for fragment sign-in responses, so adapt only this local logout callback.
      const logoutResponse = new URL(callback);
      if (!logoutResponse.searchParams.get("state"))
        throw new Error("Missing logout state");
      logoutResponse.hash = logoutResponse.search.slice(1);
      logoutResponse.search = "";
      const response = await manager.signoutRedirectCallback(
        logoutResponse.href,
      );
      if ((response.userState as { signin?: boolean } | undefined)?.signin) {
        await manager.signinRedirect({
          prompt: "login",
          nonce: crypto.randomUUID(),
        });
        return;
      }
    }
    if (location.pathname === "/ui/callback") {
      // Scrub the authorization code before processing; do not replay it on reload.
      const callback = location.href;
      history.replaceState(null, "", "/ui/");
      await manager.signinRedirectCallback(callback);
      history.replaceState(null, "", runId ? `/runs/${runId}/execute` : "/ui/");
    }
    const stored = sessionStorage.getItem(storageKey);
    if (stored) {
      try {
        const candidate = JSON.parse(stored);
        if (
          uuid(candidate.run) &&
          uuid(candidate.key) &&
          ["attempts", "complete", "cancel"].includes(candidate.action) &&
          candidate.body &&
          typeof candidate.body === "object"
        ) {
          pending = candidate;
          runId = candidate.run;
        } else savePending(null);
      } catch {
        savePending(null);
      }
    }
    const user = await manager.getUser();
    renderSession(Boolean(user && !user.expired));
    manager.events.addAccessTokenExpired(() => {
      renderSession(false);
      notify(
        "Sign-in expired. Sign in again before saving; pending delivery input is retained in this tab.",
        true,
      );
    });
    if (runId) $<HTMLInputElement>("run-id").value = runId;
    if (user && !user.expired && runId) await refresh(true);
    else if (user && !user.expired) {
      notify("Choose a project run, or create a new frozen run as an author.");
      mountComparison(api, notify, privateDownload);
      await mountProjects(api, notify, (identity) => {
        identityLabel = `Signed in · ${identity.roles.join(", ")}`;
        renderSession(true);
      });
    } else notify("Sign in to browse project runs.");
  } catch (error) {
    renderSession(false);
    notify(`Sign-in or run loading failed. ${errorMessage(error)}`, true);
  }
}
void start();
