import http from "k6/http";
import { API, duration, json, ok, rate, staff } from "./lib.js";

const QUERIES = ["python", "designer", "Tehran", "sales", "0912", "تهران", "طراح"];

export const options = {
  scenarios: {
    reads: { executor: "constant-arrival-rate", exec: "reads", rate: rate("READ_RATE", 6), timeUnit: "1s", duration: duration(), preAllocatedVUs: 10, maxVUs: 40 },
    search: { executor: "constant-arrival-rate", exec: "search", rate: rate("SEARCH_RATE", 2), timeUnit: "1s", duration: duration(), preAllocatedVUs: 5, maxVUs: 20 },
    writes: { executor: "constant-arrival-rate", exec: "writes", rate: rate("WRITE_RATE", 1), timeUnit: "1s", duration: duration(), preAllocatedVUs: 5, maxVUs: 20 },
  },
  thresholds: {
    http_req_failed: ["rate<0.001"],
    "http_req_duration{kind:read}": ["p(95)<300"],
    "http_req_duration{kind:search}": ["p(95)<500"],
    "http_req_duration{kind:write}": ["p(95)<800"],
    checks: ["rate>0.999"],
  },
};

export function setup() {
  const headers = staff();
  const jobs = (json(http.get(`${API}/v1/jobs?status=open&limit=50`, { headers })) || {}).items || [];
  if (!jobs.length) throw new Error("no open jobs; run scripts/seed_demo.py first");
  const apps = [];
  for (const job of jobs) {
    const page = json(http.get(`${API}/v1/jobs/${job.id}/applications?limit=50`, { headers })) || {};
    for (const card of page.items || []) apps.push(card.id);
  }
  if (!apps.length) throw new Error("no applications to write notes on; apply to a job first");
  return { jobs: jobs.map((j) => j.id), apps };
}

function pick(list) {
  return list[Math.floor(Math.random() * list.length)];
}

export function reads(data) {
  const headers = staff();
  const job = pick(data.jobs);
  const routes = [
    ["jobs", "/v1/jobs?limit=20"],
    ["job", `/v1/jobs/${job}`],
    ["pipeline", `/v1/jobs/${job}/pipeline`],
    ["tasks", "/v1/me/tasks"],
    ["application", `/v1/applications/${pick(data.apps)}`],
    ["funnel", `/v1/reports/funnel?job_id=${job}`],
  ];
  const [route, path] = pick(routes);
  ok(http.get(`${API}${path}`, { headers, tags: { kind: "read", route } }), route);
}

export function search() {
  const res = http.get(`${API}/v1/candidates?q=${encodeURIComponent(pick(QUERIES))}&limit=20`, { headers: staff(), tags: { kind: "search", route: "candidates" } });
  ok(res, "candidate search");
}

export function writes(data) {
  const body = JSON.stringify({ body: `Load check ${Date.now()}`, visibility: "private", mentions: [] });
  const res = http.post(`${API}/v1/applications/${pick(data.apps)}/notes`, body, { headers: staff(), tags: { kind: "write", route: "note" } });
  ok(res, "note", 201);
}
