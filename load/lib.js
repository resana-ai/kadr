import http from "k6/http";
import { check } from "k6";

export const API = (__ENV.API_URL || "http://localhost:8000").replace(/\/$/, "");
export const CAREERS = (__ENV.CAREERS_URL || "http://localhost:3100").replace(/\/$/, "");
export const SITE = __ENV.CAREERS_SITE || "diginow";

export function rate(name, fallback) {
  return Number(__ENV[name] || fallback);
}

export function duration() {
  return __ENV.DURATION || "1m";
}

export function staff() {
  if (!__ENV.TOKEN) throw new Error("set TOKEN (and ORG) from scripts/demo_token.py");
  const headers = { Authorization: `Bearer ${__ENV.TOKEN}`, "Content-Type": "application/json" };
  if (__ENV.ORG) headers["X-Resana-Org"] = __ENV.ORG;
  return headers;
}

export function ok(res, route, status = 200) {
  return check(res, { [`${route} answers ${status}`]: (r) => r.status === status });
}

export function json(res) {
  try {
    return res.json();
  } catch {
    return null;
  }
}

export function openJobs() {
  const res = http.get(`${API}/v1/public/sites/${SITE}/jobs`, { tags: { route: "public_jobs" } });
  ok(res, "public_jobs");
  const items = (json(res) || {}).items || [];
  if (!items.length) throw new Error(`careers site ${SITE} has no open jobs; run scripts/seed_demo.py`);
  return items;
}

export function visitor() {
  return { "X-Forwarded-For": `203.0.113.${((__VU * 31 + __ITER) % 250) + 1}` };
}
