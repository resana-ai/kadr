import http from "k6/http";
import { sleep } from "k6";
import { API, CAREERS, SITE, duration, ok, openJobs, rate, visitor } from "./lib.js";

export const options = {
  scenarios: {
    careers: { executor: "constant-arrival-rate", exec: "careers", rate: rate("CAREERS_RATE", 10), timeUnit: "1s", duration: duration(), preAllocatedVUs: 20, maxVUs: 60 },
    public_api: { executor: "constant-arrival-rate", exec: "publicApi", rate: rate("PUBLIC_RATE", 3), timeUnit: "1s", duration: duration(), preAllocatedVUs: 10, maxVUs: 30 },
  },
  thresholds: {
    http_req_failed: ["rate<0.001"],
    "http_req_waiting{route:careers_page}": ["p(95)<400"],
    "http_req_waiting{route:job_page}": ["p(95)<400"],
    "http_req_duration{route:public_jobs}": ["p(95)<300"],
    "http_req_duration{route:public_job}": ["p(95)<300"],
    checks: ["rate>0.999"],
  },
};

export function setup() {
  return { jobs: openJobs().map((j) => ({ id: j.id, slug: j.slug || j.id })) };
}

export function careers(data) {
  const locale = Math.random() < 0.3 ? "/fa" : "";
  ok(http.get(`${CAREERS}${locale}/c/${SITE}`, { headers: visitor(), tags: { route: "careers_page" } }), "careers_page");
  const job = data.jobs[Math.floor(Math.random() * data.jobs.length)];
  ok(http.get(`${CAREERS}${locale}/c/${SITE}/jobs/${job.slug}`, { headers: visitor(), tags: { route: "job_page" } }), "job_page");
  sleep(Math.random());
}

export function publicApi(data) {
  ok(http.get(`${API}/v1/public/sites/${SITE}/jobs`, { headers: visitor(), tags: { route: "public_jobs" } }), "public_jobs");
  const job = data.jobs[Math.floor(Math.random() * data.jobs.length)];
  ok(http.get(`${API}/v1/public/jobs/${job.id}`, { headers: visitor(), tags: { route: "public_job" } }), "public_job");
}
