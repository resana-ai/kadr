import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { mkdtempSync, readFileSync } from "node:fs";
import http from "node:http";
import https from "node:https";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const sites = resolve(here, "sites");
const adapters = JSON.parse(readFileSync(resolve(here, "../src/shared/adapters.json"), "utf8"));

export const HOSTS = ["jobinja.ir", "jobvision.ir", "quera.org", "divar.ir", "www.linkedin.com", "github.com", "portal.fixture.test", "app.resana.test"];

function file(site, name) {
  return readFileSync(join(sites, site, name), "utf8");
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

function shell(lang, title, bar, body) {
  const dir = lang === "fa" ? "rtl" : "ltr";
  const tag = lang === "fa" ? "صفحه‌ی آزمایشی Resana، سایت واقعی نیست" : "Resana test fixture, not the real site";
  return `<!doctype html><html lang="${lang}" dir="${dir}"><head><meta charset="utf-8"><title>${esc(title)}</title><link rel="stylesheet" href="/fixture.css"></head><body><header class="bar"><strong>${esc(bar)}</strong><span class="fixture">${tag}</span></header><main>${body}</main></body></html>`;
}

function read(request) {
  return new Promise((done) => {
    const chunks = [];
    request.on("data", (chunk) => chunks.push(chunk));
    request.on("end", () => done(Buffer.concat(chunks).toString("utf8")));
  });
}

function form(text) {
  const out = {};
  for (const [key, value] of new URLSearchParams(text)) out[key.replace(/^job\[(.+)\]$/, "$1")] = value;
  return out;
}

function send(response, status, body, headers = {}) {
  const type = typeof body === "string" ? "text/html; charset=utf-8" : "application/json; charset=utf-8";
  response.writeHead(status, { "Content-Type": type, "Cache-Control": "no-store", ...headers });
  response.end(typeof body === "string" ? body : JSON.stringify(body));
}

function bytes(request) {
  return new Promise((done) => {
    const chunks = [];
    request.on("data", (chunk) => chunks.push(chunk));
    request.on("end", () => done(Buffer.concat(chunks)));
  });
}

const RESUMES = {
  101: ["Parisa Moradi", "parisa.moradi@fixture.test", "09121112233", "Backend developer, five years with Python, FastAPI and PostgreSQL."],
  102: ["Kamran Farhadi", "kamran.farhadi@fixture.test", "09352223344", "Software engineer, four years with Go, Python and Kubernetes."],
  103: ["Shirin Ahmadi", "shirin@fixture.test", "09123334455", "Data engineer, three years with Python, Airflow and SQL."],
};

function pdf(id) {
  const [name, email, phone, line] = RESUMES[id] ?? [`Applicant ${id}`, `applicant${id}@fixture.test`, "09120000000", "Software developer."];
  const lines = [name, `Email: ${email}`, `Mobile: ${phone}`, "Tehran, Iran", "", "Experience", line, "", "Skills", "Python, SQL, Git, Docker"];
  const content = `BT /F1 12 Tf 50 790 Td 16 TL ${lines.map((text) => `(${text.replace(/[()\\]/g, "")}) Tj T*`).join(" ")} ET`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let body = "%PDF-1.4\n";
  const offsets = objects.map((object, index) => {
    const at = body.length;
    body += `${index + 1} 0 obj\n${object}\nendobj\n`;
    return at;
  });
  const xref = body.length;
  body += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n${offsets.map((at) => `${String(at).padStart(10, "0")} 00000 n \n`).join("")}`;
  body += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(body, "latin1");
}

function redirect(response, to, headers = {}) {
  response.writeHead(302, { Location: to, ...headers });
  response.end();
}

function boards(store) {
  const next = (host) => `${host.slice(0, 2)}${String(store.posts.filter((post) => post.host === host).length + 1).padStart(3, "0")}`;
  const record = (host, fields) => {
    const post = { id: next(host), host, fields, closed: false, at: new Date().toISOString() };
    store.posts.push(post);
    return post;
  };
  const find = (host, id) => store.posts.find((post) => post.host === host && post.id === id);
  const signedIn = (request) => /(?:^|;\s*)sid=ok/.test(request.headers.cookie ?? "");

  return {
    "jobinja.ir": async (request, response, url) => {
      const path = url.pathname;
      if (path === "/") {
        return send(response, 200, shell("fa", "Jobinja", "Jobinja", '<h1>استخدام سریع‌تر</h1><p><a class="btn" href="/manage/jobs/create">ثبت آگهی استخدام</a> <a class="btn" href="/login">ورود کارفرما</a></p>'));
      }
      if (path === "/login" && request.method === "GET") {
        const target = esc(url.searchParams.get("next") ?? "/manage/jobs");
        return send(
          response,
          200,
          shell("fa", "ورود کارفرما", "Jobinja", `<h1>ورود کارفرما</h1><form method="post" action="/login"><input type="hidden" name="next" value="${target}"><div class="row"><label for="u">ایمیل</label><input id="u" name="email"></div><div class="row"><label for="p">گذرواژه</label><input id="p" name="password" type="password"></div><div class="actions"><button class="primary" type="submit">ورود</button></div></form>`),
        );
      }
      if (path === "/login" && request.method === "POST") {
        const body = form(await read(request));
        const to = body.next && body.next.startsWith("/") ? body.next : "/manage/jobs";
        return redirect(response, to, { "Set-Cookie": "sid=ok; Path=/; HttpOnly; Secure; SameSite=Lax" });
      }
      if (path.startsWith("/manage") && !signedIn(request)) return redirect(response, `/login?next=${encodeURIComponent(path)}`);
      if (path === "/manage/jobs/create") return send(response, 200, file("jobinja", "new-job.html").replace("{{ALERT}}", ""));
      const resume = /^\/manage\/resumes\/(\d+)\/download$/.exec(path);
      if (resume) {
        store.downloads.push(resume[1]);
        response.writeHead(200, { "Content-Type": "application/pdf", "Content-Disposition": `attachment; filename="resume-${resume[1]}.pdf"`, "Cache-Control": "no-store" });
        return response.end(pdf(resume[1]));
      }
      if (path === "/manage/jobs" && request.method === "POST") {
        const fields = form(await read(request));
        const missing = ["title", "category", "type", "description"].filter((key) => !fields[key]?.trim());
        if (missing.length) {
          const alert = `<div class="alert" role="alert">خطا: این موارد الزامی است: ${missing.join("، ")}</div>`;
          return send(response, 422, file("jobinja", "new-job.html").replace("{{ALERT}}", alert));
        }
        const post = record("jobinja.ir", fields);
        return redirect(response, `/manage/jobs/${post.id}?created=1`);
      }
      if (path === "/manage/jobs") {
        const rows = store.posts
          .filter((post) => post.host === "jobinja.ir")
          .map((post) => `<li><a href="/manage/jobs/${post.id}">${esc(post.fields.title)}</a></li>`)
          .join("");
        return send(response, 200, shell("fa", "آگهی‌های من", "Jobinja · پنل کارفرما", `<h1>آگهی‌های من</h1><ul>${rows}</ul><a class="btn" href="/manage/jobs/create">ثبت آگهی جدید</a>`));
      }
      const manage = /^\/manage\/jobs\/([a-z0-9]+)(\/close|\/applicants)?$/.exec(path);
      if (manage) {
        const post = find("jobinja.ir", manage[1]);
        if (!post) return send(response, 404, shell("fa", "پیدا نشد", "Jobinja", "<h1>پیدا نشد</h1>"));
        if (manage[2] === "/close" && request.method === "POST") {
          post.closed = true;
          return redirect(response, `/manage/jobs/${post.id}?closed=1`);
        }
        if (manage[2] === "/applicants") return send(response, 200, file("jobinja", "applicants.html").replace("{{TITLE}}", esc(post.fields.title)));
        const notice = url.searchParams.get("created")
          ? '<div class="toast" role="status">آگهی شما با موفقیت ثبت شد و پس از تأیید منتشر می‌شود.</div>'
          : url.searchParams.get("closed")
            ? '<div class="toast" role="status">آگهی با موفقیت بسته شد.</div>'
            : "";
        const close = post.closed
          ? '<p class="muted">این آگهی بسته شده است.</p>'
          : `<button type="button" id="close">بستن آگهی</button><dialog id="sure"><p>آگهی بسته شود؟</p><form method="post" action="/manage/jobs/${post.id}/close"><button class="primary" type="submit">تأیید</button></form></dialog><script>document.getElementById("close").addEventListener("click",function(){document.getElementById("sure").showModal()})</script>`;
        return send(
          response,
          200,
          shell("fa", post.fields.title, "Jobinja · پنل کارفرما", `<link rel="canonical" href="https://jobinja.ir/companies/fixture/jobs/${post.id}"><h1>${esc(post.fields.title)}</h1><p class="muted">شناسه: ${post.id}</p><p><a href="/manage/jobs/${post.id}/applicants">رزومه‌های دریافتی</a></p>${close}${notice}`),
        );
      }
      const open = /^\/companies\/fixture\/jobs\/([a-z0-9]+)$/.exec(path);
      if (open && find("jobinja.ir", open[1])) return send(response, 200, shell("fa", find("jobinja.ir", open[1]).fields.title, "Jobinja", `<h1>${esc(find("jobinja.ir", open[1]).fields.title)}</h1>`));
      return send(response, 404, shell("fa", "پیدا نشد", "Jobinja", "<h1>پیدا نشد</h1>"));
    },

    "jobvision.ir": async (request, response, url) => {
      const path = url.pathname;
      if (path === "/employer/jobs/new") return send(response, 200, file("jobvision", "new-job.html"));
      if (path === "/api/employer/jobs" && request.method === "POST") {
        const post = record("jobvision.ir", JSON.parse(await read(request)));
        return send(response, 201, { id: post.id, title: post.fields.title });
      }
      const people = /^\/employer\/jobs\/([a-z0-9]+)\/candidates$/.exec(path);
      if (people) return send(response, 200, file("jobvision", "applicants.html"));
      const open = /^\/(?:employer\/)?jobs\/([a-z0-9]+)$/.exec(path);
      if (open && find("jobvision.ir", open[1])) return send(response, 200, shell("fa", find("jobvision.ir", open[1]).fields.title, "JobVision", `<h1>${esc(find("jobvision.ir", open[1]).fields.title)}</h1>`));
      return send(response, 404, shell("fa", "پیدا نشد", "JobVision", "<h1>پیدا نشد</h1>"));
    },

    "quera.org": async (request, response, url) => {
      const path = url.pathname;
      if (path === "/magnet/company/jobs/new") return send(response, 200, file("quera", "new-job.html"));
      if (path === "/magnet/api/jobs" && request.method === "POST") {
        const post = record("quera.org", JSON.parse(await read(request)));
        return send(response, 201, { id: post.id });
      }
      const open = /^\/magnet\/jobs\/([a-z0-9]+)$/.exec(path);
      if (open && find("quera.org", open[1])) {
        const notice = url.searchParams.get("created") ? '<div class="toast" role="status">Job posted successfully. It is live now.</div>' : "";
        return send(response, 200, shell("en", find("quera.org", open[1]).fields.title, "Quera · Magnet", `<h1>${esc(find("quera.org", open[1]).fields.title)}</h1>${notice}`));
      }
      return send(response, 404, shell("en", "Not found", "Quera", "<h1>Not found</h1>"));
    },

    "divar.ir": async (request, response, url) => {
      const path = url.pathname;
      if (path === "/new") return send(response, 200, file("divar", "new.html"));
      if (path === "/api/posts" && request.method === "POST") {
        const post = record("divar.ir", JSON.parse(await read(request)));
        return send(response, 201, { id: post.id });
      }
      const open = /^\/v\/([a-z0-9]+)$/.exec(path);
      if (open && find("divar.ir", open[1])) {
        return send(response, 200, shell("fa", find("divar.ir", open[1]).fields.title, "Divar", `<h1>${esc(find("divar.ir", open[1]).fields.title)}</h1><div class="toast" role="status">آگهی شما با موفقیت ثبت شد و در صف انتشار است.</div>`));
      }
      return send(response, 404, shell("fa", "پیدا نشد", "Divar", "<h1>پیدا نشد</h1>"));
    },

    "www.linkedin.com": async (_request, response, url) => {
      if (/^\/in\/[^/]+\/?$/.test(url.pathname)) return send(response, 200, file("linkedin", "profile.html"));
      return send(response, 200, shell("en", "Feed", "LinkedIn", "<h1>Feed</h1>"));
    },

    "github.com": async (_request, response, url) => {
      if (url.pathname === "/amirnouri") return send(response, 200, file("github", "profile.html"));
      return send(response, 200, shell("en", "Repository", "GitHub", "<h1>amirnouri / tracekit</h1>"));
    },

    "portal.fixture.test": async (request, response, url) => {
      if (url.pathname === "/hr/employees" && request.method === "POST") {
        store.people.push(form(await read(request)));
        return send(response, 200, shell("fa", "ثبت شد", "سامانه‌ی منابع انسانی", "<h1>ثبت شد</h1>"));
      }
      return send(response, 200, file("generic", "hr-portal.html"));
    },

    "app.resana.test": async (_request, response, url) => {
      const core = esc(url.searchParams.get("core") ?? "");
      const code = esc(url.searchParams.get("code") ?? "");
      return send(
        response,
        200,
        `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="resana-companion" content="1"><title>Browser companion</title><link rel="stylesheet" href="/fixture.css"></head><body><main><h1>Browser companion</h1><p id="seen">Looking for the extension</p><button class="primary" id="pair">Pair this browser</button><button id="nudge">Check for work</button></main><script>window.addEventListener("message",function(e){if(e.source===window&&e.data&&e.data.source==="resana-overlay"){document.getElementById("seen").textContent="Extension "+e.data.version+(e.data.paired?" paired":" not paired")}});document.getElementById("pair").addEventListener("click",function(){window.postMessage({source:"resana-web",type:"pair",core:"${core}",code:"${code}"},location.origin)});document.getElementById("nudge").addEventListener("click",function(){window.postMessage({source:"resana-web",type:"nudge"},location.origin)});window.postMessage({source:"resana-web",type:"ping"},location.origin)</script></body></html>`,
      );
    },
  };
}

function core(store) {
  const view = (task, full) => {
    const { payload, result, ...rest } = task;
    return full ? { ...rest, payload, result } : rest;
  };
  const me = () => ({
    device: { id: "cdv_fixture", name: "Fixture browser", online: true },
    user: { id: "usr_sara", name: "Sara Rezaei", locale: store.locale },
    org: { id: "org_diginow", name: "DigiNow", role: "recruiter" },
    products: store.products,
    sites: store.sites,
    adapters_version: adapters.version,
  });
  return async (request, response, url) => {
    const path = url.pathname.replace(/^\/platform\/v1\/companion/, "");
    const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "authorization,content-type,if-none-match", "Access-Control-Allow-Methods": "GET,POST,PUT,OPTIONS" };
    const json = (status, body) => send(response, status, body, cors);
    if (request.method === "OPTIONS") return send(response, 204, "", cors);
    const uploaded = /^\/__upload\/(file_[a-z0-9]+)$/.exec(url.pathname);
    if (uploaded && request.method === "PUT") {
      const ticket = store.files.find((item) => item.id === uploaded[1]);
      if (!ticket) return json(404, { title: "not_found", detail: "no such upload" });
      const data = await bytes(request);
      ticket.received = data.length;
      ticket.head = data.subarray(0, 8).toString("latin1");
      ticket.type = request.headers["content-type"];
      return send(response, 204, "", cors);
    }
    if (url.pathname.startsWith("/__test/")) {
      const body = request.method === "POST" ? JSON.parse((await read(request)) || "{}") : {};
      if (url.pathname === "/__test/reset") {
        Object.assign(store, fresh());
        return json(200, { ok: true });
      }
      if (url.pathname === "/__test/task") {
        const task = { id: `ctk_${randomUUID().slice(0, 8)}`, product: "kadr", provider: "jobinja", kind: "publish_job", ref: null, title: "Task", status: "queued", attempts: 0, attention: null, payload: {}, result: {}, ...body };
        store.tasks.push(task);
        return json(201, task);
      }
      if (url.pathname === "/__test/set") {
        Object.assign(store, body);
        return json(200, { ok: true });
      }
      return json(200, store);
    }
    if (path === "/pair" && request.method === "POST") {
      const body = JSON.parse(await read(request));
      store.pairings.push(body);
      if (String(body.code).replace(/-/g, "") !== store.code) return json(400, { title: "pairing_code", detail: "this pairing code is not valid or has expired", code: "CORE_PAIRING_CODE" });
      return json(201, { token: store.token, ...me() });
    }
    if (request.headers.authorization !== `Bearer ${store.token}`) return json(401, { title: "invalid_token", detail: "this browser is not paired", code: "CORE_INVALID_TOKEN" });
    if (path === "/me") return json(200, me());
    if (path === "/adapters") return json(200, { ...adapters, sites: store.sites });
    if (path === "/work") return json(200, { items: store.tasks.filter((task) => task.status === "queued").map((task) => view(task, false)), poll_seconds: 30 });
    const work = /^\/work\/([a-z0-9_]+)\/(claim|progress|result)$/.exec(path);
    if (work && request.method === "POST") {
      const task = store.tasks.find((item) => item.id === work[1]);
      if (!task) return json(404, { title: "not_found", detail: "task not found" });
      const body = JSON.parse((await read(request)) || "{}");
      if (work[2] === "claim") {
        if (task.status !== "queued" && task.status !== "claimed") return json(409, { title: "conflict", detail: "another browser already picked this up" });
        task.status = "claimed";
        task.attempts += 1;
        task.attention = null;
        return json(200, view(task, true));
      }
      if (work[2] === "progress") {
        task.progress = body.note;
        store.notes.push({ id: task.id, note: body.note });
        return json(200, view(task, false));
      }
      store.results.push({ id: task.id, ...body });
      if (body.outcome === "done") {
        task.status = "done";
        task.result = body.result ?? {};
      } else if (body.outcome === "attention") {
        task.status = "queued";
        task.attention = { code: body.error_code, message: body.error ?? "" };
      } else if (body.retryable && task.attempts < 3) {
        task.status = "queued";
      } else {
        task.status = "failed";
        task.error = body.error;
        task.error_code = body.error_code;
      }
      return json(200, view(task, false));
    }
    if (path === "/files" && request.method === "POST") {
      const body = JSON.parse(await read(request));
      const id = `file_${randomUUID().replace(/-/g, "").slice(0, 12)}`;
      store.files.push({ id, ...body, received: 0 });
      return json(201, { file_id: id, upload_url: `http://${request.headers.host}/__upload/${id}`, method: "PUT", max_bytes: 10485760 });
    }
    if (path === "/sites" && request.method === "POST") {
      const body = JSON.parse(await read(request));
      store.sites[body.provider] = { ...(store.sites[body.provider] ?? {}), [body.page]: body.url };
      store.learned.push(body);
      return send(response, 204, "", cors);
    }
    if (path === "/call" && request.method === "POST") {
      const body = JSON.parse(await read(request));
      store.calls.push(body);
      const scripted = store.tools[body.tool];
      if (scripted === undefined) return json(403, { title: "tool_not_allowed", detail: `${body.tool} is not available to the browser companion`, code: "CORE_TOOL_NOT_ALLOWED" });
      if (scripted?.status === "error") return json(200, { status: "error", class: "read", data: scripted.text, approval_id: null });
      const waits = scripted?.status === "pending_approval";
      const human = scripted?.status === "requires_human";
      if (!waits && !human && (body.tool === "kadr.publish_job" || body.tool === "fori.post_opening")) {
        const [product] = body.tool.split(".");
        const channel = body.arguments.channels?.[0]?.channel ?? "jobinja";
        const ref = scripted?.publications?.[0]?.publication_id ?? `pub_${body.arguments.job_id ?? body.arguments.opening_id}`;
        store.tasks.push({ id: `ctk_${randomUUID().slice(0, 8)}`, product, provider: channel, kind: "publish_job", ref, title: `Post “${store.job.title}”`, status: "queued", attempts: 0, attention: null, payload: { job: store.job }, result: {} });
      }
      return json(200, { status: waits ? "pending_approval" : human ? "requires_human" : "ok", class: waits || human ? "outward" : "read", data: scripted, approval_id: null });
    }
    if (path === "/assist" && request.method === "POST") {
      const body = JSON.parse(await read(request));
      store.assists.push(body);
      const answer = store.assist[body.task] ?? {};
      const picked = body.task === "classify" && answer.pick ? body.labels.find((label) => label.description.includes(answer.pick)) : null;
      return json(200, {
        task: body.task,
        headline: answer.headline ?? "",
        points: answer.points ?? [],
        label: picked ? { value: picked.value, confidence: 0.9, rationale: "fixture" } : null,
        actions: [],
        draft: answer.draft ?? null,
        source: answer.source ?? "model",
        model: "fixture",
        cached: false,
        generated_at: new Date().toISOString(),
      });
    }
    return json(404, { title: "not_found", detail: "no such route" });
  };
}

export function fresh() {
  return {
    code: "123456789",
    token: "rcd_fixture_token",
    locale: "en",
    posts: [],
    people: [],
    tasks: [],
    results: [],
    notes: [],
    learned: [],
    calls: [],
    assists: [],
    pairings: [],
    files: [],
    downloads: [],
    sites: {},
    job: {},
    products: [
      { id: "kadr", name: "Kadr", name_fa: "کادر", app_url: "https://kadr.resana.test", tools: ["get_job", "import_applicants", "import_candidate", "list_open_roles", "publish_job"] },
      { id: "ahanroba", name: "Ahanroba", name_fa: "آهن‌ربا", app_url: "https://ahanroba.resana.test", tools: ["import_talent", "list_pools"] },
      { id: "pazira", name: "Pazira", name_fa: "پذیرا", app_url: "https://pazira.resana.test", tools: ["get_new_hire_form", "list_new_hires"] },
    ],
    tools: {},
    assist: {},
  };
}

function certificate() {
  const dir = mkdtempSync(join(tmpdir(), "resana-fixture-"));
  execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "7", "-subj", "/CN=resana-fixture", "-keyout", join(dir, "key.pem"), "-out", join(dir, "cert.pem")], { stdio: "ignore" });
  return { key: readFileSync(join(dir, "key.pem")), cert: readFileSync(join(dir, "cert.pem")) };
}

export async function start({ sitesPort = 0, corePort = 0 } = {}) {
  const store = fresh();
  const handlers = boards(store);
  const css = readFileSync(join(sites, "fixture.css"), "utf8");
  const pixel = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");
  const web = https.createServer(certificate(), (request, response) => {
    const host = (request.headers.host ?? "").split(":")[0];
    const url = new URL(request.url ?? "/", `https://${host}`);
    if (url.pathname === "/fixture.css") {
      response.writeHead(200, { "Content-Type": "text/css; charset=utf-8" });
      return response.end(css);
    }
    if (url.pathname.startsWith("/static/") || url.pathname === "/favicon.ico") {
      response.writeHead(200, { "Content-Type": "image/png" });
      return response.end(pixel);
    }
    const handler = handlers[host];
    if (!handler) return send(response, 404, "unknown host");
    store.hits = (store.hits ?? 0) + 1;
    return handler(request, response, url).catch((error) => send(response, 500, String(error)));
  });
  const api = http.createServer((request, response) => {
    const url = new URL(request.url ?? "/", "http://127.0.0.1");
    core(store)(request, response, url).catch((error) => send(response, 500, { error: String(error) }));
  });
  await new Promise((done) => web.listen(sitesPort, "127.0.0.1", done));
  await new Promise((done) => api.listen(corePort, "127.0.0.1", done));
  const ports = { sites: web.address().port, core: api.address().port };
  return {
    store,
    ports,
    coreUrl: `http://127.0.0.1:${ports.core}`,
    resolverRules: HOSTS.map((host) => `MAP ${host} 127.0.0.1:${ports.sites}`).join(", "),
    close: () => Promise.all([new Promise((done) => web.close(done)), new Promise((done) => api.close(done))]),
  };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const running = await start({ sitesPort: Number(process.env.FIXTURE_SITES_PORT ?? 8443), corePort: Number(process.env.FIXTURE_CORE_PORT ?? 8477) });
  console.log(JSON.stringify({ ports: running.ports, coreUrl: running.coreUrl, resolverRules: running.resolverRules }));
}
