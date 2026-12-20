(() => {
  const root = document.querySelector(".tm");
  if (!root || !root.dataset.org) return;
  const t = JSON.parse(document.getElementById("tm-i18n").textContent);
  const csrf = root.dataset.csrf;
  const org = root.dataset.org;
  const paths = { agent: "agents", skill: "skills", connector: "connectors" };

  const api = async (method, url, body) => {
    const response = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRF-Token": csrf },
      body: body ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
    });
    if (response.status === 204) return {};
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || data.title || t.failed);
    return data;
  };

  const card = (node) => node.closest("[data-kind]");
  const item = (node) => JSON.parse(card(node).dataset.item);
  const dialog = (name) => root.querySelector(`[data-dialog="${name}"]`);
  const list = (text) =>
    String(text || "")
      .split(/[\s,]+/)
      .map((part) => part.trim())
      .filter(Boolean);

  const slugify = (text) =>
    text
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40);

  const fail = (form, error) => {
    const box = form.querySelector("[data-error]");
    box.textContent = error.message || t.failed;
    box.hidden = false;
  };

  const open = (kind, values) => {
    const box = dialog(kind);
    const form = box.querySelector("form");
    form.reset();
    form.querySelector("[data-error]").hidden = true;
    form.dataset.slug = values ? values.slug : "";
    const title = form.querySelector("[data-form-title]");
    title.textContent = values ? title.dataset.editLabel : title.dataset.newLabel;
    const slug = form.elements.slug;
    slug.disabled = Boolean(values);
    slug.dataset.touched = values ? "1" : "";
    if (values) {
      for (const [key, value] of Object.entries(values)) {
        const field = form.elements[key];
        if (!field || key === "secret") continue;
        if (field instanceof RadioNodeList && field[0] && field[0].type === "checkbox") {
          for (const option of field) option.checked = (value || []).includes(option.value);
        } else if (field instanceof RadioNodeList) {
          field.value = value ?? "";
        } else if (field.type === "checkbox") {
          field.checked = (value || []).includes(field.value);
        } else if (Array.isArray(value)) {
          field.value = value.join(", ");
        } else {
          field.value = value ?? "";
        }
      }
    }
    box.showModal();
    (values ? form.elements.name : form.elements.name).focus();
  };

  const checked = (form, name) =>
    [...form.querySelectorAll(`input[name="${name}"]:checked`)].map((input) => input.value);

  const read = (kind, form) => {
    const value = (name) => (form.elements[name] ? String(form.elements[name].value || "").trim() : "");
    if (kind === "skill") {
      return {
        name: value("name"),
        description: value("description"),
        instructions: value("instructions"),
        tools: list(value("tools")),
      };
    }
    if (kind === "agent") {
      return {
        name: value("name"),
        description: value("description"),
        instructions: value("instructions"),
        products: checked(form, "products"),
        skills: checked(form, "skills"),
        model: value("model") || (form.dataset.slug ? "default" : null),
        max_steps: Number(value("max_steps") || 8),
      };
    }
    const body = { name: value("name"), url: value("url"), trust: checked(form, "trust")[0] || "reads" };
    if (value("header_name") || !form.dataset.slug) body.header_name = value("header_name") || null;
    if (value("secret")) body.secret = value("secret");
    return body;
  };

  for (const form of root.querySelectorAll("[data-form]")) {
    const kind = form.dataset.form;
    const slug = form.elements.slug;
    slug.addEventListener("input", () => {
      slug.dataset.touched = "1";
    });
    form.elements.name.addEventListener("input", () => {
      if (!slug.disabled && !slug.dataset.touched) slug.value = slugify(form.elements.name.value);
    });
    form.addEventListener("submit", async (event) => {
      if (event.submitter && event.submitter.value === "cancel") return;
      event.preventDefault();
      const editing = form.dataset.slug;
      const body = { org_id: org, ...read(kind, form) };
      if (!editing) body.slug = String(slug.value || "").trim();
      const base = `/agents/api/${paths[kind]}`;
      try {
        if (editing) await api("PATCH", `${base}/${encodeURIComponent(editing)}`, body);
        else await api("POST", base, body);
        window.location.reload();
      } catch (error) {
        fail(form, error);
      }
    });
  }

  root.addEventListener("click", async (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;
    const fresh = target.closest("[data-new]");
    if (fresh) {
      open(fresh.dataset.new, null);
      return;
    }
    const holder = card(target);
    if (!holder) return;
    const kind = holder.dataset.kind;
    const base = `/agents/api/${paths[kind]}/${encodeURIComponent(holder.dataset.slug)}`;
    if (target.closest("[data-edit]")) {
      open(kind, item(target));
    } else if (target.closest("[data-show]")) {
      const values = item(target);
      const box = dialog("show");
      box.querySelector("[data-show-title]").textContent = values.name;
      box.querySelector("[data-show-about]").textContent = values.description;
      box.querySelector("[data-show-text]").textContent = values.instructions;
      const tags = box.querySelector("[data-show-tags]");
      tags.replaceChildren();
      for (const name of [...(values.tools || []), ...(values.skills || [])]) {
        const tag = document.createElement("li");
        tag.className = "tm-tag ltr";
        tag.textContent = name;
        tags.append(tag);
      }
      box.showModal();
    } else if (target.closest("[data-delete]")) {
      if (!(await window.kadr.ask(t.confirm_delete))) return;
      try {
        await api("DELETE", `${base}?org=${encodeURIComponent(org)}`);
        window.location.reload();
      } catch (error) {
        window.kadr.say(error.message || t.failed);
      }
    } else if (target.closest("[data-refresh]")) {
      const button = target.closest("[data-refresh]");
      button.disabled = true;
      try {
        await api("POST", `${base}/refresh?org=${encodeURIComponent(org)}`);
        window.location.reload();
      } catch (error) {
        button.disabled = false;
        window.kadr.say(error.message || t.failed);
      }
    }
  });

  root.addEventListener("change", async (event) => {
    const target = event.target instanceof HTMLInputElement ? event.target : null;
    if (!target || !target.matches("[data-toggle]")) return;
    const holder = card(target);
    const base = `/agents/api/${paths[holder.dataset.kind]}/${encodeURIComponent(holder.dataset.slug)}`;
    try {
      await api("PATCH", base, { org_id: org, enabled: target.checked });
      holder.classList.toggle("off", !target.checked);
      window.location.reload();
    } catch (error) {
      target.checked = !target.checked;
      window.kadr.say(error.message || t.failed);
    }
  });
})();
