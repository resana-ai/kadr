(() => {
  const root = document.querySelector(".cp");
  if (!root || !root.dataset.org) return;
  const t = JSON.parse(document.getElementById("cp-i18n").textContent);
  const csrf = root.dataset.csrf;
  const org = root.dataset.org;
  const lang = root.dataset.lang === "fa" ? "fa" : "en";
  const thread = root.querySelector("[data-thread]");
  const composer = root.querySelector("[data-composer]");
  const goal = composer.querySelector("textarea");
  const send = composer.querySelector("[data-send]");
  let timer = null;
  let seen = -1;

  const el = (tag, attrs = {}, ...children) => {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else node.setAttribute(key, value);
    }
    for (const child of children) if (child) node.append(child);
    return node;
  };

  const api = async (method, url, body) => {
    const response = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": csrf },
      body: body ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || data.title || response.statusText);
    return data;
  };

  const fill = (text, values) => String(text || "").replace(/\{(\w+)\}/g, (match, key) => (key in values ? values[key] : match));

  const numeral = (value) => (lang === "fa" ? Number(value).toLocaleString("fa-IR") : String(value));

  const clock = (iso) => {
    const when = new Date(iso);
    if (Number.isNaN(when.getTime())) return "";
    return when.toLocaleTimeString(lang === "fa" ? "fa-IR" : "en-US", { hour: "2-digit", minute: "2-digit" });
  };

  const useGoal = (text) => {
    goal.value = text;
    goal.focus();
    goal.setSelectionRange(text.length, text.length);
    composer.scrollIntoView({ block: "center", behavior: "smooth" });
  };

  const idea = (item) => {
    const id = item.product || "";
    const card = el(
      "article",
      { class: "cp-idea" },
      el("span", { class: "cp-idea-product" }, el("span", { class: `cp-dot p-${id}` }), document.createTextNode(t.products[id] || id || t.copilot)),
      el("h3", { text: item.title, dir: "auto" }),
      el("p", { text: item.detail, dir: "auto" }),
    );
    const go = el("button", { type: "button", class: "btn sm ghost cp-idea-go", text: `${t.brief_ask} ${lang === "fa" ? "←" : "→"}` });
    go.addEventListener("click", () => useGoal(item.goal));
    card.append(go);
    return card;
  };

  const briefing = async (refresh) => {
    const box = thread.querySelector("[data-briefing]");
    if (!box) return;
    box.setAttribute("aria-busy", "true");
    box.classList.add("loading");
    const meta = box.querySelector("[data-brief-meta]");
    const items = box.querySelector("[data-brief-items]");
    const headline = box.querySelector("[data-brief-headline]");
    try {
      const data = await api("GET", `/copilot/api/briefing?org=${encodeURIComponent(org)}${refresh ? "&refresh=true" : ""}`);
      if (!thread.contains(box)) return;
      headline.textContent = data.headline || "";
      items.replaceChildren(...(data.items || []).map(idea));
      const parts = [fill(t.brief_updated, { time: clock(data.generated_at) })];
      if ((data.sources || []).length) parts.push(fill(t.brief_sources, { count: numeral(data.sources.length) }));
      meta.textContent = parts.join(" · ");
    } catch (error) {
      if (!thread.contains(box)) return;
      headline.textContent = t.brief_failed;
      items.replaceChildren();
      meta.textContent = "";
    } finally {
      box.removeAttribute("aria-busy");
      box.classList.remove("loading");
    }
  };

  const welcome = () => {
    thread.replaceChildren(root.querySelector("template[data-empty]").content.cloneNode(true));
    const refresh = thread.querySelector("[data-brief-refresh]");
    if (refresh) refresh.addEventListener("click", () => briefing(true));
    briefing(false);
  };

  const thinking = () => el("span", { class: "cp-thinking", "aria-label": t.thinking }, el("span"), el("span"), el("span"));

  const product = (tool) => (tool || "").split(".")[0];

  const pretty = (value) => JSON.stringify(value, null, 2);

  const draftLink = (result) => {
    if (!result || typeof result !== "object") return null;
    const inner = result.result && typeof result.result === "object" ? result.result : {};
    const url = result.confirm_url || result.review_url || inner.confirm_url || inner.review_url;
    return typeof url === "string" && url.startsWith("http") ? url : null;
  };

  const agentName = (slug) => (t.agents && t.agents[slug]) || slug || t.copilot;

  const handed = (run, s) => {
    const child = (run.children || []).find((c) => c.id === s.child_run_id);
    const slug = (s.arguments && s.arguments.agent) || (child && child.agent) || "";
    const card = el("div", { class: `cp-step cp-handed ${s.status || ""}` });
    card.append(
      el(
        "div",
        { class: "cp-step-head" },
        el("span", { class: "cp-spark" }),
        el("span", { class: "cp-product", text: fill(t.handed_to, { name: agentName(slug) }) }),
        el("span", { class: "cp-toolid", text: slug }),
        el("span", { class: "cp-state" }, child && child.status === "running" ? thinking() : document.createTextNode(s.status === "ok" ? "✓" : "")),
      ),
    );
    if (s.thought) card.append(el("p", { class: "cp-thought", text: s.thought, dir: "auto" }));
    if (s.arguments && s.arguments.task) card.append(el("p", { class: "cp-task", text: s.arguments.task, dir: "auto" }));
    if (child) {
      const inner = el("div", { class: "cp-nested" });
      for (const c of child.steps || []) inner.append(step(run, c));
      if (child.answer) {
        inner.append(
          el(
            "div",
            { class: "cp-msg answer" },
            el("span", { class: "cp-who" }, el("span", { class: "cp-spark" }), document.createTextNode(` ${agentName(slug)}`)),
            el("p", { text: child.answer, dir: "auto" }),
          ),
        );
      }
      card.append(inner);
    } else if (s.status === "error" && s.result && s.result.error) {
      card.append(el("p", { class: "cp-thought", text: String(s.result.error), dir: "auto" }));
    }
    return card;
  };

  const step = (run, s) => {
    if (s.tool === "resana.delegate") return handed(run, s);
    if (s.tool === "resana.use_skill") {
      const slug = (s.arguments && s.arguments.skill) || "";
      const name = (s.result && s.result.name) || (t.skills && t.skills[slug]) || slug;
      return el(
        "div",
        { class: `cp-step cp-skill ${s.status || ""}` },
        el(
          "div",
          { class: "cp-step-head" },
          el("span", { class: "cp-book" }),
          el("span", { class: "cp-product", text: fill(t.loaded_skill, { name }) }),
          el("span", { class: "cp-toolid", text: slug }),
          el("span", { class: "cp-state", text: s.status === "ok" ? "✓" : "" }),
        ),
        s.status === "error" ? el("p", { class: "cp-thought", text: t.error }) : null,
      );
    }
    if (s.tool === "resana.load_tools") {
      const names = (s.result && s.result.loaded) || (s.arguments && s.arguments.names) || [];
      return el(
        "div",
        { class: `cp-step cp-skill ${s.status || ""}` },
        el(
          "div",
          { class: "cp-step-head" },
          el("span", { class: "cp-book" }),
          el("span", { class: "cp-product", text: fill(t.loaded_tools, { count: String(names.length) }) }),
          el("span", { class: "cp-state", text: s.status === "ok" ? "✓" : "" }),
        ),
        names.length ? el("p", { class: "cp-toolids" }, ...names.map((name) => el("span", { class: "cp-toolid", text: name }))) : null,
        s.status === "error" ? el("p", { class: "cp-thought", text: t.error }) : null,
      );
    }
    const cls = s.class || "";
    const card = el("div", { class: `cp-step ${s.status || ""}` });
    const action = (s.tool || "").split(".").slice(1).join(".").replace(/_/g, " ");
    const head = el(
      "div",
      { class: "cp-step-head" },
      el("span", { class: `cp-dot p-${product(s.tool)}` }),
      el("span", { class: "cp-product", text: t.products[product(s.tool)] || product(s.tool) }),
      el("span", { class: "cp-action", text: action.charAt(0).toUpperCase() + action.slice(1) }),
      el("span", { class: "cp-toolid", text: s.tool || "" }),
      cls ? el("span", { class: `cp-class ${cls}`, text: t[`class_${cls}`] || cls }) : null,
      s.approved_retry ? el("span", { class: "cp-class write", text: t.retried }) : null,
      el("span", { class: "cp-state" }, s.status === "running" ? thinking() : document.createTextNode(s.status === "ok" ? "✓" : "")),
    );
    card.append(head);
    if (s.thought) card.append(el("p", { class: "cp-thought", text: s.thought, dir: "auto" }));
    if (s.arguments && Object.keys(s.arguments).length) {
      card.append(el("details", {}, el("summary", { text: t.arguments }), el("pre", { text: pretty(s.arguments) })));
    }
    if (s.status === "needs_arguments") {
      card.append(el("p", { class: "cp-thought", text: t.read_first }));
    } else if (s.result !== undefined && s.result !== null && s.status !== "pending_approval") {
      card.append(el("details", {}, el("summary", { text: t.result }), el("pre", { text: pretty(s.result) })));
    }
    if (s.status === "pending_approval") {
      if (s.decision) {
        card.append(el("p", { class: "cp-thought", text: s.decision === "approved" ? t.approved : t.rejected }));
      } else if (run.pending_approval_id === s.approval_id) {
        const actions = el("div", { class: "cp-actions" });
        const approve = el("button", { class: "btn sm", type: "button", text: t.approve });
        const reject = el("button", { class: "btn sm secondary", type: "button", text: t.reject });
        const decide = async (decision) => {
          approve.disabled = true;
          reject.disabled = true;
          try {
            render(await api("POST", `/copilot/api/runs/${run.id}/decisions`, { approval_id: s.approval_id, decision }));
            poll(run.id);
          } catch (error) {
            approve.disabled = false;
            reject.disabled = false;
            card.append(el("p", { class: "cp-thought", text: String(error.message || error) }));
          }
        };
        approve.addEventListener("click", () => decide("approve"));
        reject.addEventListener("click", () => decide("reject"));
        actions.append(approve, reject);
        card.append(el("p", { class: "cp-thought", text: t.needs_approval }), actions);
      }
    }
    if (s.status === "requires_human") {
      const link = draftLink(s.result);
      card.append(el("p", { class: "cp-thought", text: t.needs_human }));
      if (link) card.append(el("a", { class: "btn sm secondary", href: link, target: "_blank", rel: "noopener", text: t.open_draft }));
    }
    if (s.status === "error") card.append(el("p", { class: "cp-thought", text: t.error }));
    return card;
  };

  const busy = (run) => run.status === "running" || (run.children || []).some((child) => child.status === "running");

  const render = (run) => {
    const who = run.automation_id ? `⚡ ${t.automation}` : t.you;
    const speaker = run.agent ? agentName(run.agent) : t.copilot;
    const nodes = [
      el("div", { class: `cp-msg you${run.automation_id ? " auto" : ""}` }, el("span", { class: "cp-who", text: who }), el("p", { text: run.goal, dir: "auto" })),
    ];
    for (const s of run.steps || []) nodes.push(step(run, s));
    if (run.status === "running") {
      nodes.push(el("div", { class: "cp-msg" }, el("span", { class: "cp-who" }, el("span", { class: "cp-spark" }), document.createTextNode(` ${speaker}`)), thinking()));
    }
    if (run.answer) {
      nodes.push(
        el(
          "div",
          { class: `cp-msg answer` },
          el("span", { class: "cp-who" }, el("span", { class: "cp-spark" }), document.createTextNode(` ${speaker}`)),
          el("p", { text: run.answer, dir: "auto" }),
        ),
      );
    } else if (run.status === "failed") {
      nodes.push(el("div", { class: "cp-msg" }, el("p", { text: t.failed })));
    }
    thread.replaceChildren(...nodes);
    const inner = (run.children || []).reduce((sum, child) => sum + (child.steps || []).length + (child.answer ? 1 : 0), 0);
    const size = (run.steps || []).length + inner + (run.answer ? 1 : 0) + (run.status === "running" ? 0.5 : 0);
    if (size !== seen) {
      seen = size;
      const focus = thread.querySelector(".cp-step.pending_approval:last-of-type, .cp-msg.answer") || nodes[nodes.length - 1];
      focus.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  };

  const poll = (id) => {
    clearTimeout(timer);
    const tick = async () => {
      try {
        const run = await api("GET", `/copilot/api/runs/${id}`);
        render(run);
        if (busy(run)) timer = setTimeout(tick, 1400);
        else send.disabled = false;
      } catch (error) {
        timer = setTimeout(tick, 3000);
      }
    };
    timer = setTimeout(tick, 600);
  };

  composer.addEventListener("submit", async (event) => {
    event.preventDefault();
    const text = goal.value.trim();
    if (text.length < 3) return;
    send.disabled = true;
    thread.replaceChildren(
      el("div", { class: "cp-msg you" }, el("span", { class: "cp-who", text: t.you }), el("p", { text })),
      el("div", { class: "cp-msg" }, thinking()),
    );
    try {
      const pick = (name) => {
        const field = composer.querySelector(`[name="${name}"]`);
        return field && field.value ? field.value : null;
      };
      const run = await api("POST", "/copilot/api/runs", { goal: text, locale: lang, org_id: org, agent: pick("agent"), skill: pick("skill") });
      render(run);
      poll(run.id);
    } catch (error) {
      send.disabled = false;
      thread.append(el("div", { class: "cp-msg" }, el("p", { text: String(error.message || error) })));
    }
  });

  root.querySelectorAll("[data-example]").forEach((button) =>
    button.addEventListener("click", () => {
      goal.value = button.textContent.trim();
      goal.focus();
    }),
  );

  root.querySelectorAll("[data-run]").forEach((button) =>
    button.addEventListener("click", async () => {
      const run = await api("GET", `/copilot/api/runs/${button.dataset.run}`);
      render(run);
      if (busy(run)) poll(run.id);
    }),
  );

  const dialog = root.querySelector("[data-settings-dialog]");
  const opener = root.querySelector("[data-open-settings]");
  if (dialog && opener) {
    opener.addEventListener("click", () => dialog.showModal());
    const form = dialog.querySelector("[data-settings-form]");
    form.addEventListener("submit", async (event) => {
      if (event.submitter && event.submitter.value === "cancel") return;
      event.preventDefault();
      const data = new FormData(form);
      const body = {
        org_id: org,
        autonomy: data.get("autonomy") || "ask",
        products: data.getAll("products"),
        max_steps: Number(data.get("max_steps") || 8),
        instructions: String(data.get("instructions") || ""),
        model: data.get("model") || "resana-chat",
        tool_rules: Object.fromEntries([...form.querySelectorAll("[data-rule]")].map((select) => [select.dataset.rule, select.value])),
      };
      const saved = await api("POST", "/copilot/api/settings", body);
      const label = root.querySelector("[data-autonomy-label]");
      label.className = `cp-autonomy ${saved.autonomy}`;
      label.textContent = t[`autonomy_${saved.autonomy}`];
      dialog.close();
    });
  }

  const autoDialog = root.querySelector("[data-automation-dialog]");
  const newAuto = root.querySelector("[data-new-automation]");
  if (autoDialog && newAuto) {
    const autoForm = autoDialog.querySelector("[data-automation-form]");
    const failure = autoForm.querySelector("[data-automation-error]");
    newAuto.addEventListener("click", () => {
      failure.hidden = true;
      autoDialog.showModal();
    });
    autoForm.querySelectorAll("[data-recipe]").forEach((button) =>
      button.addEventListener("click", () => {
        const recipe = JSON.parse(button.dataset.recipe);
        autoForm.elements.trigger.value = recipe.trigger;
        autoForm.elements.name.value = recipe.name;
        autoForm.elements.instruction.value = recipe.instruction;
        autoForm.elements.locale.value = lang;
        const pickable = [...autoForm.elements.agent.options].some((option) => option.value === recipe.agent);
        autoForm.elements.agent.value = pickable ? recipe.agent : "";
      }),
    );
    autoForm.addEventListener("submit", async (event) => {
      if (event.submitter && event.submitter.value === "cancel") return;
      event.preventDefault();
      const data = new FormData(autoForm);
      try {
        await api("POST", "/copilot/api/automations", {
          org_id: org,
          name: String(data.get("name") || ""),
          trigger: String(data.get("trigger") || ""),
          instruction: String(data.get("instruction") || ""),
          agent: String(data.get("agent") || "") || null,
          locale: String(data.get("locale") || lang),
        });
        location.reload();
      } catch (error) {
        failure.textContent = String(error.message || error);
        failure.hidden = false;
      }
    });
  }
  root.querySelectorAll("[data-automation]").forEach((item) => {
    const id = item.dataset.automation;
    const toggle = item.querySelector("[data-toggle-automation]");
    if (toggle) {
      toggle.addEventListener("change", async () => {
        try {
          await api("PATCH", `/copilot/api/automations/${id}`, { org_id: org, enabled: toggle.checked });
        } catch (error) {
          toggle.checked = !toggle.checked;
          window.kadr.say(error.message || document.body.dataset.failed);
        }
      });
    }
    const remove = item.querySelector("[data-delete-automation]");
    if (remove) {
      remove.addEventListener("click", async () => {
        if (!(await window.kadr.ask(t.automation_confirm))) return;
        try {
          await api("DELETE", `/copilot/api/automations/${id}?org=${encodeURIComponent(org)}`);
          item.remove();
        } catch (error) {
          window.kadr.say(error.message || document.body.dataset.failed);
        }
      });
    }
  });

  welcome();
  const deep = new URLSearchParams(location.search).get("run");
  if (deep) api("GET", `/copilot/api/runs/${deep}`).then((run) => { render(run); if (run.status === "running") poll(run.id); });
})();
