(() => {
  const root = document.querySelector(".ex");
  const source = document.getElementById("ex-data");
  if (!root || !source) return;
  const data = JSON.parse(source.textContent || "{}");
  if (!data.org) return;
  const t = data.t || {};
  const lang = data.lang === "fa" ? "fa" : "en";
  const csrf = root.dataset.csrf;
  const form = root.querySelector("[data-new]");
  const select = form.querySelector("[data-dataset]");
  const hint = form.querySelector("[data-dataset-hint]");
  const filters = form.querySelector("[data-filters]");
  const plan = form.querySelector("[data-plan]");
  const submit = form.querySelector("[data-submit]");
  const error = form.querySelector("[data-error]");
  const jobsBody = root.querySelector("[data-jobs]");
  const scheduleList = root.querySelector("[data-schedules]");
  const datasets = new Map((data.datasets || []).map((item) => [item.id, item]));
  const timers = new Map();

  const el = (tag, attrs = {}, ...children) => {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else node.setAttribute(key, value === true ? "" : value);
    }
    for (const child of children) if (child) node.append(child);
    return node;
  };

  const api = async (method, url, body) => {
    const response = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": csrf },
      body: body ? JSON.stringify({ org_id: data.org, ...body }) : undefined,
      credentials: "same-origin",
    });
    if (response.status === 204) return {};
    const out = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(out.detail || out.title || response.statusText);
    return out;
  };

  const numeral = (value) => (lang === "fa" ? Number(value || 0).toLocaleString("fa-IR") : Number(value || 0).toLocaleString("en-US"));
  const when = (iso) => {
    if (!iso) return "";
    const moment = new Date(iso);
    if (Number.isNaN(moment.getTime())) return "";
    return moment.toLocaleString(lang === "fa" ? "fa-IR-u-ca-persian" : "en-US", { dateStyle: "medium", timeStyle: "short" });
  };
  const words = (key) => {
    const text = String(key).replace(/_/g, " ");
    return text.charAt(0).toUpperCase() + text.slice(1);
  };
  const showError = (message) => {
    error.textContent = message || "";
    error.hidden = !message;
  };

  const groups = new Map();
  for (const item of data.datasets || []) {
    if (!groups.has(item.product_name)) groups.set(item.product_name, []);
    groups.get(item.product_name).push(item);
  }
  select.append(el("option", { value: "", text: t.pick_dataset }));
  for (const [name, items] of groups) {
    const group = el("optgroup", { label: name });
    for (const item of items) group.append(el("option", { value: item.id, text: item.title }));
    select.append(group);
  }

  const fieldFor = (key, spec, required) => {
    const id = `ex-f-${key}`;
    let input;
    if (Array.isArray(spec.enum)) {
      input = el("select", { class: "input", id, name: key });
      if (!required) input.append(el("option", { value: "", text: t.any }));
      for (const option of spec.enum) input.append(el("option", { value: option, text: words(option) }));
    } else if (spec.type === "boolean") {
      input = el("select", { class: "input", id, name: key });
      input.append(el("option", { value: "", text: t.any }), el("option", { value: "true", text: t.yes }), el("option", { value: "false", text: t.no }));
    } else {
      const numeric = spec.type === "integer" || spec.type === "number";
      input = el("input", { class: "input", id, name: key, type: numeric ? "number" : "text", dir: "auto", required, min: spec.minimum, max: spec.maximum });
    }
    input.dataset.kind = spec.type || "string";
    return el(
      "div",
      { class: "field" },
      el("label", { for: id, text: `${spec.label || words(key)}${required ? " *" : ""}` }),
      input,
      spec.description ? el("p", { class: "hint", text: spec.description }) : null,
    );
  };

  const showDataset = () => {
    const item = datasets.get(select.value);
    filters.replaceChildren();
    hint.textContent = item ? item.description || "" : "";
    if (!item) return;
    const required = new Set(item.required || []);
    for (const [key, spec] of Object.entries(item.fields || {})) filters.append(fieldFor(key, spec, required.has(key)));
    const nameInput = form.querySelector("[name=name]");
    if (nameInput && !nameInput.dataset.touched) nameInput.placeholder = `${item.product_name} · ${item.title}`;
  };

  const collectArguments = () => {
    const out = {};
    for (const input of filters.querySelectorAll("input, select")) {
      const raw = input.value.trim();
      if (!raw) continue;
      if (input.dataset.kind === "integer") out[input.name] = parseInt(raw, 10);
      else if (input.dataset.kind === "number") out[input.name] = Number(raw);
      else if (input.dataset.kind === "boolean") out[input.name] = raw === "true";
      else out[input.name] = raw;
    }
    return out;
  };

  const weekday = form.querySelector("[data-weekday]");
  (data.weekdays || []).forEach((label, index) => weekday.append(el("option", { value: String(index), text: label, selected: index === 5 })));
  const hour = form.querySelector("[data-hour]");
  for (let h = 0; h < 24; h += 1) {
    const label = `${String(h).padStart(2, "0")}:00`;
    hour.append(el("option", { value: String(h), text: lang === "fa" ? label.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[d]) : label, selected: h === 8 }));
  }
  const cadence = form.querySelector("[data-cadence]");
  const syncCadence = () => {
    for (const node of form.querySelectorAll("[data-when]")) node.hidden = node.dataset.when !== cadence.value;
  };
  cadence.addEventListener("change", syncCadence);
  syncCadence();
  const people = form.querySelector("[data-people]");
  for (const member of data.members || []) {
    people.append(
      el(
        "label",
        { class: "check" },
        el("input", { type: "checkbox", name: "recipients", value: member.id, checked: member.id === data.me }),
        el("span", { class: "ex-person" }, el("strong", { text: member.name }), el("span", { class: "faint ltr", text: member.email })),
      ),
    );
  }
  form.querySelector("[name=name]")?.addEventListener("input", (event) => {
    event.target.dataset.touched = "1";
  });
  plan.addEventListener("toggle", () => {
    submit.textContent = plan.open ? t.save_schedule : t.export;
  });

  const badge = (job) => {
    const tone = { done: "green", failed: "red", expired: "", queued: "", running: "" }[job.status] || "";
    const label = t[job.status] || job.status;
    const node = el("span", { class: `badge ${tone}`.trim(), title: job.error || undefined }, document.createTextNode(label));
    if (job.status === "queued" || job.status === "running") node.prepend(el("span", { class: "ex-pulse", "aria-hidden": "true" }));
    return node;
  };

  const jobRow = (job) => {
    const actions = el("td", { class: "ex-row-actions" });
    if (job.status === "done") actions.append(el("a", { class: "btn sm secondary", href: `/exports/${job.id}/download`, text: t.download }));
    const remove = el("button", { type: "button", class: "cp-x", "aria-label": t.delete, title: t.delete, text: "×" });
    remove.addEventListener("click", async () => {
      if (!(await window.kadr.ask(t.confirm_delete))) return;
      try {
        await api("DELETE", `/exports/api/jobs/${job.id}`);
        row.remove();
        if (!jobsBody.children.length) emptyJobs();
      } catch (err) {
        window.kadr.say(err.message || t.error);
      }
    });
    actions.append(remove);
    const row = el(
      "tr",
      { "data-job": job.id, class: job.id === data.focus ? "ex-focus" : undefined },
      el("td", {}, el("strong", { dir: "auto", text: job.title }), el("div", { class: "faint ltr", text: job.dataset })),
      el("td", {}, el("span", { class: "ex-format", text: job.format.toUpperCase() })),
      el("td", { class: "num", text: job.status === "done" ? numeral(job.rows) : "—" }),
      el("td", {}, badge(job), job.status === "failed" && job.error ? el("div", { class: "ex-error", dir: "auto", text: job.error }) : null),
      el("td", { class: "faint", text: when(job.created_at) }),
      actions,
    );
    return row;
  };

  const emptyJobs = () => {
    jobsBody.replaceChildren(el("tr", { class: "ex-empty" }, el("td", { colspan: "6", class: "faint", text: t.no_exports })));
  };

  const watch = (jobId) => {
    if (timers.has(jobId)) return;
    let tries = 0;
    const tick = async () => {
      tries += 1;
      try {
        const job = await api("GET", `/exports/api/jobs/${jobId}`);
        const current = jobsBody.querySelector(`[data-job="${jobId}"]`);
        if (current) current.replaceWith(jobRow(job));
        if (job.status === "done" || job.status === "failed" || tries > 120) {
          clearInterval(timers.get(jobId));
          timers.delete(jobId);
        }
      } catch {
        clearInterval(timers.get(jobId));
        timers.delete(jobId);
      }
    };
    timers.set(jobId, setInterval(tick, 1000));
  };

  const cadenceText = (item) => {
    const at = `${String(item.hour).padStart(2, "0")}:00`;
    const time = lang === "fa" ? at.replace(/\d/g, (d) => "۰۱۲۳۴۵۶۷۸۹"[d]) : at;
    if (item.cadence === "daily") return `${t.every_day} ${t.at} ${time}`;
    if (item.cadence === "weekly") return `${t.every_week} ${(data.weekdays || [])[item.weekday] || ""} ${t.at} ${time}`;
    return `${t.every_month} ${numeral(item.day)} ${t.at} ${time}`;
  };

  const scheduleItem = (item) => {
    const toggle = el("input", { type: "checkbox", checked: item.enabled, "aria-label": t.enabled });
    toggle.addEventListener("change", async () => {
      try {
        await api("PATCH", `/exports/api/schedules/${item.id}`, { enabled: toggle.checked });
      } catch (err) {
        toggle.checked = !toggle.checked;
        window.kadr.say(err.message || t.error);
      }
    });
    const run = el("button", { type: "button", class: "btn sm ghost", text: t.run_now });
    run.addEventListener("click", async () => {
      run.disabled = true;
      try {
        const job = await api("POST", `/exports/api/schedules/${item.id}/run?org=${encodeURIComponent(data.org)}`, {});
        addJob(job);
      } catch (err) {
        window.kadr.say(err.message || t.error);
      } finally {
        run.disabled = false;
      }
    });
    const remove = el("button", { type: "button", class: "cp-x", "aria-label": t.delete, title: t.delete, text: "×" });
    const node = el(
      "li",
      { "data-schedule": item.id },
      el(
        "div",
        { class: "ex-schedule-main" },
        el("strong", { dir: "auto", text: item.name }),
        el("span", { class: "faint", text: `${item.format.toUpperCase()} · ${cadenceText(item)}` }),
        el("span", { class: "faint", text: `${t.next_run}: ${when(item.next_run_at)}` }),
      ),
      el("div", { class: "ex-schedule-actions" }, el("label", { class: "cp-switch", title: t.enabled }, toggle, el("span", { "aria-hidden": "true" })), run, remove),
    );
    remove.addEventListener("click", async () => {
      if (!(await window.kadr.ask(t.confirm_delete_schedule))) return;
      try {
        await api("DELETE", `/exports/api/schedules/${item.id}?org=${encodeURIComponent(data.org)}`);
        node.remove();
        if (!scheduleList.children.length) emptySchedules();
      } catch (err) {
        window.kadr.say(err.message || t.error);
      }
    });
    return node;
  };

  const emptySchedules = () => {
    scheduleList.replaceChildren(el("li", { class: "faint", text: t.no_schedules }));
  };

  const addJob = (job) => {
    jobsBody.querySelector(".ex-empty")?.remove();
    jobsBody.prepend(jobRow(job));
    if (job.status === "queued" || job.status === "running") watch(job.id);
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    showError("");
    if (!select.value) {
      showError(t.pick_dataset);
      select.focus();
      return;
    }
    const empty = [...filters.querySelectorAll("[required]")].find((input) => !input.value.trim());
    if (empty) {
      const label = filters.querySelector(`label[for="${empty.id}"]`);
      showError(`${t.fill_in} ${label ? label.textContent.replace(/\s*\*$/, "") : empty.name}`);
      empty.focus();
      return;
    }
    const body = {
      dataset: select.value,
      format: form.querySelector("[name=format]:checked").value,
      locale: form.querySelector("[name=locale]:checked").value,
      calendar: form.querySelector("[name=calendar]:checked").value,
      arguments: collectArguments(),
    };
    submit.disabled = true;
    submit.textContent = plan.open ? t.save_schedule : t.exporting;
    try {
      if (plan.open) {
        const recipients = [...form.querySelectorAll("[name=recipients]:checked")].map((input) => input.value);
        const item = await api("POST", "/exports/api/schedules", {
          ...body,
          name: form.querySelector("[name=name]").value.trim() || null,
          cadence: cadence.value,
          weekday: Number(weekday.value),
          day: Number(form.querySelector("[name=day]").value || 1),
          hour: Number(hour.value),
          recipients,
        });
        scheduleList.querySelector(".faint:only-child")?.remove();
        scheduleList.append(scheduleItem(item));
        plan.open = false;
      } else {
        addJob(await api("POST", "/exports/api/jobs", body));
      }
    } catch (err) {
      showError(err.message || t.error);
    } finally {
      submit.disabled = false;
      submit.textContent = plan.open ? t.save_schedule : t.export;
    }
  });

  select.addEventListener("change", showDataset);
  if (data.preset && datasets.has(data.preset)) select.value = data.preset;
  showDataset();
  if ((data.jobs || []).length) {
    for (const job of data.jobs) {
      jobsBody.append(jobRow(job));
      if (job.status === "queued" || job.status === "running") watch(job.id);
    }
  } else {
    emptyJobs();
  }
  if ((data.schedules || []).length) for (const item of data.schedules) scheduleList.append(scheduleItem(item));
  else emptySchedules();
  if (data.focus) jobsBody.querySelector(`[data-job="${data.focus}"]`)?.scrollIntoView({ block: "center" });
})();
