"use server";

import { redirect } from "@/i18n/navigation";
import { ApiError, send } from "@/lib/api";
import type { Locale } from "@/lib/types";
import { uploadFile } from "@/lib/upload";

interface Portal {
  token: string;
  locale: Locale;
}

function text(form: FormData, key: string): string {
  const value = form.get(key);
  return typeof value === "string" ? value.trim().slice(0, 2000) : "";
}

function go(portal: Portal, path: string, params: Record<string, string>): never {
  const query = new URLSearchParams(params).toString();
  return redirect({ href: `/p/${portal.token}${path}${query ? `?${query}` : ""}`, locale: portal.locale });
}

async function attempt(portal: Portal, path: string, run: () => Promise<Record<string, string>>): Promise<never> {
  let params: Record<string, string>;
  try {
    params = await run();
  } catch (error) {
    if (error instanceof ApiError) go(portal, path, { error: error.code || "generic" });
    throw error;
  }
  return go(portal, path, params);
}

export async function withdrawApplication(portal: Portal): Promise<void> {
  await attempt(portal, "", async () => {
    await send("POST", `/applications/${portal.token}/withdraw`);
    return { done: "withdrawn" };
  });
}

export async function requestReview(portal: Portal, form: FormData): Promise<void> {
  await attempt(portal, "", async () => {
    await send("POST", `/applications/${portal.token}/human-review`, { reason: text(form, "reason") || null });
    return { done: "review" };
  });
}

export async function bookSlot(portal: Portal, form: FormData): Promise<void> {
  const slot = text(form, "slot_id");
  await attempt(portal, "/schedule", async () => {
    await send("POST", `/applications/${portal.token}/slots/${encodeURIComponent(slot)}/book`);
    go(portal, "", { done: "booked" });
    return {};
  });
}

export async function rescheduleInterview(portal: Portal, form: FormData): Promise<void> {
  const id = text(form, "interview_id");
  await attempt(portal, "", async () => {
    await send("POST", `/applications/${portal.token}/interviews/${encodeURIComponent(id)}/reschedule`);
    go(portal, "/schedule", { done: "rescheduled" });
    return {};
  });
}

export async function cancelInterview(portal: Portal, form: FormData): Promise<void> {
  const id = text(form, "interview_id");
  await attempt(portal, "", async () => {
    await send("POST", `/applications/${portal.token}/interviews/${encodeURIComponent(id)}/cancel`);
    return { done: "cancelled" };
  });
}

export async function sendOfferCode(portal: Portal): Promise<void> {
  await attempt(portal, "/offer", async () => {
    const otp = await send<{ otp_id: string; destination: string }>("POST", `/applications/${portal.token}/offer/otp`);
    return { otp: otp.otp_id, dest: otp.destination };
  });
}

export async function acceptOffer(portal: Portal, form: FormData): Promise<void> {
  const otp = text(form, "otp_id");
  const dest = text(form, "dest");
  try {
    await send("POST", `/applications/${portal.token}/offer/accept`, { otp_id: otp, code: text(form, "code").replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d))), onboarding_consent: form.get("onboarding_consent") === "yes" });
  } catch (error) {
    if (error instanceof ApiError) go(portal, "/offer", { error: error.code || "generic", otp, dest });
    throw error;
  }
  go(portal, "/offer", { done: "accepted" });
}

export async function declineOffer(portal: Portal, form: FormData): Promise<void> {
  await attempt(portal, "/offer", async () => {
    await send("POST", `/applications/${portal.token}/offer/decline`, { reason_code: text(form, "reason_code") || null });
    return { done: "declined" };
  });
}

export async function updateContact(portal: Portal, form: FormData): Promise<void> {
  await attempt(portal, "/privacy", async () => {
    const body: Record<string, string> = {};
    const email = text(form, "email");
    const phone = text(form, "phone");
    if (email) body.email = email;
    if (phone) body.phone = phone;
    const file = form.get("resume");
    if (file instanceof File && file.size > 0) {
      const ticket = await uploadFile(`/applications/${portal.token}/uploads`, file);
      body.resume_upload_id = ticket.upload_id;
      body.resume_name = file.name;
      body.resume_type = file.type || "application/octet-stream";
    }
    await send("PATCH", `/applications/${portal.token}/contact`, body);
    return { done: "contact" };
  });
}

export async function selfIdentify(portal: Portal, form: FormData): Promise<void> {
  await attempt(portal, "/privacy", async () => {
    const gender = text(form, "gender");
    const age = text(form, "age_band");
    await send("POST", `/applications/${portal.token}/self-id`, { ...(gender ? { gender } : {}), ...(age ? { age_band: age } : {}) });
    return { done: "selfId" };
  });
}

export async function requestData(portal: Portal, form: FormData): Promise<void> {
  const kind = text(form, "kind") === "delete" ? "delete" : "export";
  const otp = text(form, "otp_id");
  const code = text(form, "code");
  await attempt(portal, "/privacy", async (): Promise<Record<string, string>> => {
    const result = await send<{ status: string; otp_id?: string; destination?: string }>(
      "POST",
      `/applications/${portal.token}/data-request`,
      otp && code ? { kind, otp_id: otp, code } : { kind },
    );
    if (result.status === "otp_sent" && result.otp_id) return { kind, otp: result.otp_id, dest: result.destination ?? "" };
    return { done: "dataRequested" };
  });
}

export async function resendLinks(locale: Locale, form: FormData): Promise<void> {
  const contact = text(form, "contact");
  if (contact.length >= 5) {
    try {
      await send("POST", "/portal-links", { contact, locale });
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
    }
  }
  redirect({ href: "/p?sent=1", locale });
}
