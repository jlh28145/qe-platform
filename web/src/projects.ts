// Project browsing and run creation use server-owned plans/profiles, never authored YAML.
type Json = Record<string, any>;
type Api = (
  path: string,
  method?: string,
  body?: Json,
  key?: string,
) => Promise<Json>;
const $ = <T extends HTMLElement = HTMLElement>(id: string) =>
  document.getElementById(id) as T;
const el = (tag: string, value = "") => {
  const n = document.createElement(tag);
  n.textContent = value;
  return n;
};
const pendingKey = "qe.pending-run-create.v1";
let counter = 0;

function schemaFields(
  container: HTMLElement,
  schema: Json,
  example: Json = {},
): () => Json {
  if (
    schema.type !== "object" ||
    !schema.properties ||
    ["allOf", "anyOf", "oneOf", "if", "patternProperties"].some(
      (key) => key in schema,
    )
  )
    throw Error(
      "This profile needs the API tools; its schema is not supported by the guided form.",
    );
  const readers: Record<string, () => unknown> = Object.create(null);
  for (const [name, definition] of Object.entries(schema.properties) as [
    string,
    Json,
  ][]) {
    if (
      !definition ||
      typeof definition !== "object" ||
      Array.isArray(definition)
    )
      throw Error("Unsupported profile field.");
    const required = (schema.required || []).includes(name);
    const type =
      definition.type ||
      (definition.enum?.length ? typeof definition.enum[0] : null);
    if (["allOf", "anyOf", "oneOf", "if"].some((key) => key in definition))
      throw Error("This profile needs the API tools.");
    if (type === "object") {
      const group = el("fieldset");
      group.append(el("legend", name.replaceAll("_", " ")));
      container.append(group);
      readers[name] = schemaFields(group, definition, example[name] || {});
      continue;
    }
    const id = `profile-field-${++counter}`;
    const label = el(
      "label",
      `${definition.title || name.replaceAll("_", " ")}${required ? " *" : ""}`,
    ) as HTMLLabelElement;
    label.htmlFor = id;
    let input: HTMLInputElement | HTMLSelectElement;
    if (definition.enum || type === "boolean") {
      input = document.createElement("select");
      input.append(new Option("Choose a value", ""));
      const options = definition.enum || [true, false];
      options.forEach((value: unknown, index: number) =>
        input.append(new Option(String(value), String(index))),
      );
      const selected = options.findIndex(
        (value: unknown) => value === example[name],
      );
      if (selected >= 0) input.value = String(selected);
      readers[name] = () =>
        input.value === "" ? undefined : options[Number(input.value)];
    } else if (["string", "integer", "number"].includes(type)) {
      input = document.createElement("input");
      input.type = type === "string" ? "text" : "number";
      if (type !== "string") input.step = type === "integer" ? "1" : "any";
      if (definition.minimum !== undefined)
        input.min = String(definition.minimum);
      if (definition.maximum !== undefined)
        input.max = String(definition.maximum);
      if (definition.maxLength !== undefined)
        input.maxLength = definition.maxLength;
      if (definition.minLength !== undefined)
        input.minLength = definition.minLength;
      input.value = example[name] === undefined ? "" : String(example[name]);
      readers[name] = () => {
        if (input.value === "") return undefined;
        if (type === "string") return input.value;
        const value = Number(input.value);
        if (
          !Number.isFinite(value) ||
          (type === "integer" && !Number.isSafeInteger(value))
        )
          throw Error("Enter a valid finite number.");
        return value;
      };
    } else
      throw Error(
        "This profile contains an unsupported field type. Use the API tools.",
      );
    input.id = id;
    input.required = required;
    container.append(label, input);
    if (definition.description)
      container.append(el("p", definition.description));
  }
  return () =>
    Object.fromEntries(
      Object.entries(readers)
        .map(([key, read]) => [key, read()])
        .filter(([, value]) => value !== undefined),
    );
}

export async function mountProjects(
  api: Api,
  notify: (message: string, error?: boolean) => void,
  showIdentity: (identity: Json) => void,
) {
  const root = $("project-hub");
  root.hidden = false;
  const projectInput = $<HTMLInputElement>("project-key");
  projectInput.value = sessionStorage.getItem("qe.project") || "lumen-demo";
  let project = "";
  let runCursor: string | null = null;
  let appliedFilters = new URLSearchParams();
  let runLoadSequence = 0;
  let runsLoading = false;
  let planCursor: string | null = null;
  let targetCursor: string | null = null;
  let profiles: Json | undefined;
  let targets: Json[] = [];
  let creating = false;
  let browsing = false;
  let generation = 0;
  let readEnvironment: () => Json = () => ({});
  const targetReaders: (() => Json)[] = [];
  let pending: Json | null = null;
  try {
    const candidate = JSON.parse(sessionStorage.getItem(pendingKey) || "null");
    if (
      candidate?.project_id &&
      candidate?.submission_id &&
      candidate?.environment &&
      Array.isArray(candidate.targets)
    )
      pending = candidate;
  } catch {
    sessionStorage.removeItem(pendingKey);
  }
  if (pending) projectInput.value = pending.project_id;
  function pendingState() {
    $<HTMLFieldSetElement>("create-fields").disabled =
      Boolean(pending) || creating;
    $<HTMLButtonElement>("create-run").disabled =
      creating || (!pending && !profileValid);
    $<HTMLSelectElement>("environment-choice").disabled = !profiles;
    $<HTMLButtonElement>("discard-creation").hidden = !pending;
    $<HTMLButtonElement>("create-run").textContent = pending
      ? "Retry same run creation"
      : "Create frozen run";
    $<HTMLFormElement>("create-run-form").noValidate = Boolean(pending);
    projectInput.disabled = Boolean(pending) || creating;
    $<HTMLButtonElement>("browse-project").disabled =
      Boolean(pending) || creating;
  }
  async function loadRuns(reset = false) {
    if (!reset && runsLoading) return;
    const requestSequence = ++runLoadSequence;
    runsLoading = true;
    $<HTMLFieldSetElement>("run-filter-fields").disabled = true;
    $<HTMLButtonElement>("more-runs").disabled = true;
    try {
      if (reset) {
        $("more-runs").hidden = true;
        $("project-runs").replaceChildren();
        runCursor = null;
      }
      const params = new URLSearchParams(appliedFilters);
      params.set("limit", "25");
      if (runCursor) params.set("after", runCursor);
      const page = await api(
        `/api/v1/projects/${encodeURIComponent(project)}/runs?${params}`,
      );
      if (requestSequence !== runLoadSequence) return;
      for (const item of page.items) {
        const row = el("article");
        row.className = "attempt";
        const link = el("a", item.published_label) as HTMLAnchorElement;
        link.href = `/runs/${item.run_id}/execute`;
        row.append(
          link,
          el(
            "p",
            `${item.status.replaceAll("_", " ")} · Revision ${item.revision} · ${item.target_count} targets`,
          ),
          el("p", `${item.created_at} · ${item.run_id}`),
        );
        for (const side of ["left", "right"]) {
          const choose = el(
            "button",
            `Use as ${side} comparison`,
          ) as HTMLButtonElement;
          choose.type = "button";
          choose.className = "secondary";
          choose.onclick = () => {
            $<HTMLInputElement>(`compare-${side}`).value = item.run_id;
            $<HTMLInputElement>(`compare-${side}-revision`).value = String(
              item.revision,
            );
          };
          row.append(choose);
        }
        $("project-runs").append(row);
      }
      if (reset && !page.items.length)
        $("project-runs").append(
          el(
            "p",
            appliedFilters.size
              ? "No runs match the applied filters."
              : "No runs yet. Authors can create one below.",
          ),
        );
      runCursor = page.next_after;
      $("more-runs").hidden = !runCursor;
    } finally {
      if (requestSequence === runLoadSequence) {
        runsLoading = false;
        $<HTMLFieldSetElement>("run-filter-fields").disabled = false;
        $<HTMLButtonElement>("more-runs").disabled = false;
      }
    }
  }
  async function loadPlans(reset = false) {
    if (reset) {
      $("plan-choice").replaceChildren(
        new Option("Choose a published plan", ""),
      );
      planCursor = null;
    }
    const page = await api(
      `/api/v1/projects/${encodeURIComponent(project)}/plans?limit=25${planCursor ? "&after=" + planCursor : ""}`,
    );
    for (const plan of page.items)
      $("plan-choice").append(
        new Option(
          `${plan.published_label} · ${plan.case_count} cases`,
          plan.plan_version_id,
        ),
      );
    planCursor = page.next_after;
    $("more-plans").hidden = !planCursor;
  }
  async function loadTargets(reset = false) {
    if (reset) {
      targets = [];
      targetCursor = null;
    }
    const page = await api(
      `/api/v1/projects/${encodeURIComponent(project)}/targets?limit=100${targetCursor ? "&after=" + targetCursor : ""}`,
    );
    targets.push(...page.items);
    targetCursor = page.next_after;
    $("more-targets").hidden = !targetCursor;
  }
  function addTarget() {
    if (!profiles || !targets.length) {
      notify(
        "No registered targets are loaded. Register a target first or load more.",
        true,
      );
      return;
    }
    if (targetReaders.length >= 20) {
      notify("At most 20 targets per run.", true);
      return;
    }
    const group = el("fieldset");
    group.className = "evidence-entry";
    group.append(el("legend", "Target configuration"));
    const select = document.createElement("select");
    const profile = document.createElement("select");
    for (const target of targets)
      select.append(
        new Option(`${target.asset_id} · ${target.label}`, target.target_id),
      );
    for (const item of profiles.target_profiles)
      profile.append(new Option(`${item.id} v${item.version}`, item.id));
    if (!profiles.target_profiles.length) {
      notify("No target profiles exist at the selected plan commit.", true);
      return;
    }
    const targetLabel = el("label", "Registered target") as HTMLLabelElement;
    select.id = `target-choice-${++counter}`;
    targetLabel.htmlFor = select.id;
    const profileLabel = el("label", "Target profile") as HTMLLabelElement;
    profile.id = `target-profile-${++counter}`;
    profileLabel.htmlFor = profile.id;
    const fields = el("div");
    let readValues: () => Json = () => ({});
    let valid = false;
    function draw() {
      fields.replaceChildren();
      valid = false;
      try {
        const p = profiles!.target_profiles.find(
          (p: Json) => p.id === profile.value,
        );
        readValues = schemaFields(fields, p.configuration_schema, p.example);
        valid = true;
      } catch (error) {
        notify((error as Error).message, true);
      }
    }
    profile.onchange = draw;
    group.append(targetLabel, select, profileLabel, profile, fields);
    draw();
    const remove = el("button", "Remove target") as HTMLButtonElement;
    remove.type = "button";
    remove.className = "secondary";
    const reader = () => {
      if (!valid) throw Error("Choose a supported target profile.");
      return {
        target_id: select.value,
        profile_id: profile.value,
        configuration: readValues(),
      };
    };
    targetReaders.push(reader);
    remove.onclick = () => {
      targetReaders.splice(targetReaders.indexOf(reader), 1);
      group.remove();
    };
    group.append(remove);
    $("creation-targets").append(group);
  }
  let profileValid = false;
  async function selectPlan() {
    const sequence = ++generation;
    profiles = undefined;
    profileValid = false;
    $("environment-fields").replaceChildren();
    $("creation-targets").replaceChildren();
    targetReaders.length = 0;
    $<HTMLButtonElement>("create-run").disabled = true;
    const id = $<HTMLSelectElement>("plan-choice").value;
    if (!id) return;
    try {
      const data = await api(`/api/v1/plans/${id}/profiles`);
      if (sequence !== generation) return;
      profiles = data;
      $("environment-choice").replaceChildren();
      for (const p of data.environment_profiles)
        $("environment-choice").append(
          new Option(`${p.id} v${p.version}`, p.id),
        );
      drawEnvironment();
      pendingState();
    } catch (error) {
      if (sequence === generation) notify((error as Error).message, true);
    }
  }
  function drawEnvironment() {
    $("environment-fields").replaceChildren();
    profileValid = false;
    try {
      const p = profiles?.environment_profiles.find(
        (p: Json) => p.id === $<HTMLSelectElement>("environment-choice").value,
      );
      if (!p) throw Error("No environment profiles are available.");
      readEnvironment = schemaFields(
        $("environment-fields"),
        p.environment_schema,
        p.example,
      );
      profileValid = true;
    } catch (error) {
      notify((error as Error).message, true);
    }
  }
  async function browse() {
    if (creating || browsing) return;
    browsing = true;
    runLoadSequence++;
    runsLoading = false;
    $("more-runs").hidden = true;
    $<HTMLFieldSetElement>("run-filter-fields").disabled = true;
    projectInput.disabled = true;
    $<HTMLButtonElement>("browse-project").disabled = true;
    generation++;
    project = projectInput.value.trim();
    if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(project)) {
      notify("Enter a valid project key.", true);
      browsing = false;
      $<HTMLFieldSetElement>("run-filter-fields").disabled = false;
      pendingState();
      return;
    }
    sessionStorage.setItem("qe.project", project);
    $("create-run-form").hidden = true;
    $("project-runs").replaceChildren();
    profileValid = false;
    profiles = undefined;
    $("environment-fields").replaceChildren();
    $("environment-choice").replaceChildren(
      new Option("Select a published plan first", ""),
    );
    $("creation-targets").replaceChildren();
    targetReaders.length = 0;
    try {
      const identity = await api(
        `/api/v1/projects/${encodeURIComponent(project)}/identity`,
      );
      showIdentity(identity);
      await loadRuns(true);
      if (identity.permissions.includes("create_run")) {
        $("create-run-form").hidden = false;
        if (!pending) {
          await loadPlans(true);
          await loadTargets(true);
        } else
          notify(
            "An earlier run creation is unresolved. Retry the original submission or inspect existing runs before discarding it.",
          );
      }
      pendingState();
    } catch (error) {
      notify((error as Error).message, true);
    } finally {
      browsing = false;
      if (!runsLoading)
        $<HTMLFieldSetElement>("run-filter-fields").disabled = false;
      pendingState();
    }
  }
  function applyRunFilters() {
    appliedFilters = new URLSearchParams();
    for (const [id, key] of [
      ["filter-status", "status"],
      ["filter-plan", "plan_version_id"],
      ["filter-build", "build_id"],
      ["filter-target", "target_asset_id"],
      ["filter-firmware", "firmware"],
    ]) {
      const value = $<HTMLInputElement>(id).value;
      if (value !== "") appliedFilters.set(key, value);
    }
    $("run-filter-summary").textContent = appliedFilters.size
      ? `Applied: ${Array.from(appliedFilters)
          .map(([key, value]) => `${key}: ${value}`)
          .join(" · ")}`
      : "No filters applied.";
    void loadRuns(true).catch((error) => notify(error.message, true));
  }
  $("run-filter-form").onsubmit = (event) => {
    event.preventDefault();
    applyRunFilters();
  };
  $("clear-run-filters").onclick = () => {
    $<HTMLFormElement>("run-filter-form").reset();
    applyRunFilters();
  };
  $("project-form").onsubmit = (event) => {
    event.preventDefault();
    void browse();
  };
  $("more-runs").onclick = () =>
    void loadRuns().catch((error) => notify(error.message, true));
  $("more-plans").onclick = () =>
    void loadPlans().catch((error) => notify(error.message, true));
  $("more-targets").onclick = () =>
    void loadTargets().catch((error) => notify(error.message, true));
  $("plan-choice").onchange = () => void selectPlan();
  $("environment-choice").onchange = drawEnvironment;
  $("add-run-target").onclick = addTarget;
  $("discard-creation").onclick = () => {
    if (
      !creating &&
      confirm(
        "Discard the unresolved request? It may already have created a run. Inspect the list before creating another.",
      )
    ) {
      pending = null;
      sessionStorage.removeItem(pendingKey);
      pendingState();
      void browse();
    }
  };
  $("create-run-form").onsubmit = async (event) => {
    event.preventDefault();
    if (creating) return;
    if (!pending) {
      try {
        if (!profileValid)
          throw Error("Choose a plan and supported environment profile first.");
        const chosen = targetReaders.map((read) => read());
        if (new Set(chosen.map((t) => t.target_id)).size !== chosen.length)
          throw Error("Each target can be selected only once.");
        pending = {
          project_id: project,
          plan_version_id: $<HTMLSelectElement>("plan-choice").value,
          submission_id: crypto.randomUUID(),
          environment: {
            profile_id: $<HTMLSelectElement>("environment-choice").value,
            values: readEnvironment(),
          },
          targets: chosen,
        };
        sessionStorage.setItem(pendingKey, JSON.stringify(pending));
      } catch (error) {
        notify((error as Error).message, true);
        return;
      }
    }
    creating = true;
    pendingState();
    try {
      const result = await api("/api/v1/runs", "POST", pending!);
      sessionStorage.removeItem(pendingKey);
      pending = null;
      location.assign(`/runs/${result.run_id}/execute`);
    } catch (error) {
      const status = (error as { status?: number }).status;
      if (status && [403, 404, 409, 422].includes(status)) {
        pending = null;
        sessionStorage.removeItem(pendingKey);
      }
      notify(
        `${(error as Error).message} ${pending ? "Retry preserves the original submission." : ""}`,
        true,
      );
    } finally {
      creating = false;
      pendingState();
    }
  };
  await browse();
}
