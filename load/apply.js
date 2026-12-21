import http from "k6/http";
import crypto from "k6/crypto";
import { check } from "k6";
import { API, json, ok, openJobs, rate } from "./lib.js";

const resume = open("../e2e/fixtures/resume.pdf", "b");

export const options = {
  scenarios: {
    apply: { executor: "per-vu-iterations", vus: rate("APPLY_VUS", 2), iterations: rate("APPLY_ITERATIONS", 3), maxDuration: "5m" },
  },
  thresholds: {
    http_req_failed: ["rate<0.001"],
    "http_req_duration{route:apply}": ["p(95)<1000"],
    "http_req_duration{route:upload_ticket}": ["p(95)<800"],
    checks: ["rate>0.999"],
  },
};

export function setup() {
  return { jobs: openJobs().map((j) => j.id) };
}

function leadingZeroBits(bytes) {
  let bits = 0;
  for (const byte of bytes) {
    if (byte === 0) {
      bits += 8;
      continue;
    }
    bits += Math.clz32(byte) - 24;
    break;
  }
  return bits;
}

function solve(token, difficulty) {
  for (let counter = 0; ; counter++) {
    const digest = new Uint8Array(crypto.sha256(`${token}:${counter}`, "binary"));
    if (leadingZeroBits(digest) >= difficulty) return `${token}:${counter}`;
  }
}

function clientAddress() {
  return `198.51.100.${(__VU * 37 + __ITER) % 250 + 1}`;
}

export default function (data) {
  const job = data.jobs[(__VU + __ITER) % data.jobs.length];
  const headers = { "Content-Type": "application/json", "X-Forwarded-For": clientAddress() };
  const ticket = http.post(`${API}/v1/public/jobs/${job}/uploads`, JSON.stringify({ name: "resume.pdf", content_type: "application/pdf", size: resume.byteLength }), { headers, tags: { route: "upload_ticket" } });
  if (!ok(ticket, "upload ticket", 201)) return;
  const { upload_id: uploadId, upload_url: uploadUrl } = json(ticket);
  const put = http.put(uploadUrl, resume, { headers: { "Content-Type": "application/pdf" }, tags: { route: "upload" } });
  check(put, { "résumé stored": (r) => r.status >= 200 && r.status < 300 });
  const challenge = json(http.get(`${API}/v1/public/captcha`, { headers, tags: { route: "captcha" } }));
  const body = {
    name: `Load Applicant ${__VU}-${__ITER}`,
    phone: `0912${String((Date.now() + __VU * 7919 + __ITER * 104729) % 10000000).padStart(7, "0")}`,
    email: `load.${__VU}.${__ITER}.${Date.now()}@example.com`,
    city: "Tehran",
    resume_upload_id: uploadId,
    resume_name: "resume.pdf",
    resume_type: "application/pdf",
    resume_size: resume.byteLength,
    consents: { ai_notice_seen: true, privacy: true },
    captcha_token: solve(challenge.token, challenge.difficulty),
    locale: "en",
  };
  ok(http.post(`${API}/v1/public/jobs/${job}/apply`, JSON.stringify(body), { headers, tags: { route: "apply" } }), "apply", 201);
}
