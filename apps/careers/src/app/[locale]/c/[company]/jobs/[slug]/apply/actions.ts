"use server";

import { redirect } from "@/i18n/navigation";
import { ApiError, send } from "@/lib/api";
import { answerValue, type ApplyContext, type ApplyState, missingField, questionKey, TEXT_FIELDS } from "@/lib/apply";
import { MAX_RESUME_BYTES, uploadFile } from "@/lib/upload";

function text(form: FormData, key: string): string {
  const value = form.get(key);
  return typeof value === "string" ? value.slice(0, 5000) : "";
}

export async function submitApplication(context: ApplyContext, _previous: ApplyState, form: FormData): Promise<ApplyState> {
  const values: Record<string, string> = {};
  for (const key of TEXT_FIELDS) values[key] = text(form, key);
  for (const question of context.questions) values[questionKey(question.id)] = text(form, questionKey(question.id));
  values.ai_notice_seen = text(form, "ai_notice_seen");
  values.talent_pool = text(form, "talent_pool");

  let uploadId = text(form, "resume_upload_id");
  let resumeName = text(form, "resume_name");
  let resumeType = text(form, "resume_type");
  let resumeSize = Number(text(form, "resume_size") || 0);
  const file = form.get("resume");
  const hasFile = file instanceof File && file.size > 0;
  const missing = missingField(context, values, Boolean(uploadId) || hasFile);
  if (missing) return { status: "error", error: missing, field: missing, values };

  const work = text(form, "captcha_token");
  const captcha = work || `${text(form, "captcha_text_token")}:${text(form, "captcha_answer")}`;

  try {
    if (!uploadId && hasFile) {
      if (file.size > MAX_RESUME_BYTES) return { status: "error", error: "unsupported-file", field: "resume", values };
      const ticket = await uploadFile(`/jobs/${context.jobId}/uploads`, file);
      uploadId = ticket.upload_id;
      resumeName = file.name;
      resumeType = file.type || "application/octet-stream";
      resumeSize = file.size;
    }
    const answers = context.questions
      .filter((question) => question.type !== "file")
      .map((question) => ({ question_id: question.id, value: answerValue(question, values[questionKey(question.id)] ?? "") }))
      .filter((answer) => answer.value !== null);
    const result = await send<{ status: "received"; portal_link_sent_via: string[] }>(
      "POST",
      `/jobs/${context.jobId}/apply`,
      {
        name: values.name,
        phone: values.phone,
        email: values.email || null,
        city: values.city || null,
        cover_letter: values.cover_letter || null,
        links: [values.linkedin, values.portfolio].filter(Boolean),
        resume_upload_id: uploadId || null,
        resume_name: uploadId ? resumeName : null,
        resume_type: uploadId ? resumeType : null,
        resume_size: uploadId ? resumeSize : null,
        answers,
        consents: { ai_notice_seen: true, talent_pool: values.talent_pool === "yes" },
        tracking_code: context.tracking || null,
        referral_code: context.referral || null,
        captcha_token: captcha,
        locale: context.locale,
      },
    );
    const query = new URLSearchParams({ via: result.portal_link_sent_via.join(",") });
    redirect({ href: `/c/${context.company}/jobs/${context.slug}/applied?${query.toString()}`, locale: context.locale });
  } catch (error) {
    if (error instanceof ApiError) {
      const field = typeof (error.problem as { field?: unknown }).field === "string" ? String((error.problem as { field?: string }).field) : undefined;
      return { status: "error", error: error.code || "generic", field, values };
    }
    throw error;
  }
  return { status: "idle", values };
}
