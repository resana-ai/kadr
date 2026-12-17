from collections.abc import Mapping
from typing import Any

Text = dict[str, str]
Param = str | int | Mapping[str, str]

NOTICES: dict[str, tuple[str, str]] = {
    "applicant_offer": (
        "{org} sent you an offer for “{job}”",
        "{org} برای «{job}» به شما پیشنهاد همکاری داد",
    ),
    "applicant_interview": (
        "Your interview for “{job}” is on {when}",
        "مصاحبه‌ی شما برای «{job}» {when} است",
    ),
    "applicant_interview_pending": (
        "Choose a new interview time for “{job}”",
        "برای مصاحبه‌ی «{job}» زمان تازه‌ای انتخاب کنید",
    ),
    "applicant_interview_moved": (
        "Your interview for “{job}” moved to {when}",
        "زمان مصاحبه‌ی شما برای «{job}» به {when} تغییر کرد",
    ),
    "applicant_interview_cancelled": (
        "Your interview for “{job}” was cancelled",
        "مصاحبه‌ی شما برای «{job}» لغو شد",
    ),
    "candidate_reply": ("A candidate replied to your message", "کاندید به پیام شما پاسخ داد"),
    "review_assigned": (
        "You were asked to review “{job}” by hand",
        "بررسی دوباره‌ی یک درخواست برای «{job}» به شما سپرده شد",
    ),
    "review_requested": (
        "A candidate asked for a human review on “{job}” — due in 7 days",
        "یک کاندید «{job}» بررسی دوباره خواسته است؛ ۷ روز مهلت دارید",
    ),
    "review_due": (
        "A human review request is due in {days} days",
        "{days} روز دیگر برای پاسخ به درخواست بررسی دوباره وقت دارید",
    ),
    "interview_reminder": ("Interview reminder: {when}", "یادآوری مصاحبه: {when}"),
    "schedule_link_expired": (
        "The candidate didn't pick an interview time in time",
        "مهلت تمام شد و کاندید زمان مصاحبه را انتخاب نکرد",
    ),
    "scorecard_reminder": ("Submit your interview scorecard", "کارت ارزیابی مصاحبه را بنویسید"),
    "offer_expiring": (
        "The offer for “{job}” expires within 48 hours",
        "مهلت پیشنهاد «{job}» تا ۴۸ ساعت دیگر تمام می‌شود",
    ),
    "offer_expired": ("The offer for “{job}” expired", "مهلت پیشنهاد «{job}» تمام شد"),
    "candidate_silent": (
        "A candidate for “{job}” hasn't answered for {days} days",
        "یک کاندید «{job}» {days} روز است پاسخ نداده",
    ),
    "guided_unposted": (
        "Posting “{job}” on {channel} hasn't been confirmed yet",
        "هنوز نگفته‌اید «{job}» در {channel} منتشر شده یا نه",
    ),
    "draft_expired": (
        "An action draft expired without a decision",
        "مهلت تأیید یکی از کارهای دستیار هوشمند تمام شد",
    ),
    "stage_rule": ("A candidate entered the “{stage}” stage", "یک کاندید وارد مرحله‌ی «{stage}» شد"),
    "automation": (
        "One of your automations needs you on “{job}”",
        "یک قانون خودکار در «{job}» منتظر شماست",
    ),
    "hired": ("A hire was recorded for “{job}”", "استخدام برای «{job}» ثبت شد"),
    "withdrawn": ("A candidate withdrew from “{job}”", "یک کاندید از «{job}» انصراف داد"),
    "draft_waiting": (
        "A rejection proposal for a “{job}” candidate is waiting for review",
        "رد کردن یک کاندید «{job}» منتظر تصمیم شماست",
    ),
    "agent_offer_waiting": (
        "Sending the offer for “{job}” is waiting for your approval",
        "ارسال پیشنهاد «{job}» منتظر تأیید شماست",
    ),
    "new_application": ("New application for “{job}”", "درخواست جدید برای «{job}»"),
    "mention": ("{who} mentioned you on “{job}”", "{who} در «{job}» شما را صدا زد"),
    "mention_outside": ("You were mentioned on “{job}”", "در آگهی «{job}» شما را صدا زدند"),
    "interview_assigned": (
        "You're interviewing for “{job}”",
        "مصاحبه‌ی «{job}» به شما سپرده شد",
    ),
    "interview_scheduled": ("Interview for “{job}”: {when}", "زمان مصاحبه‌ی «{job}»: {when}"),
    "interview_rescheduled": (
        "The candidate requested a new interview time for “{job}”",
        "متقاضی درخواست تغییر زمان مصاحبه‌ی «{job}» را داده است",
    ),
    "interview_cancelled": ("The interview for “{job}” was cancelled", "مصاحبه‌ی «{job}» لغو شد"),
    "job_approval_requested": (
        "The job “{job}” is waiting for your approval",
        "آگهی «{job}» منتظر تأیید شماست",
    ),
    "job_changes_requested": (
        "Changes were requested on the job “{job}”",
        "خواسته‌اند آگهی «{job}» را اصلاح کنید",
    ),
    "job_approved": ("The job “{job}” was approved", "آگهی «{job}» تأیید شد"),
    "team_added": (
        "You were added to the hiring team for “{job}”",
        "به تیم استخدام «{job}» اضافه شدید",
    ),
    "offer_approval_requested": (
        "The offer for “{job}” is waiting for your approval",
        "پیشنهاد «{job}» منتظر تأیید شماست",
    ),
    "offer_approved": ("The offer for “{job}” was approved", "پیشنهاد «{job}» تأیید شد"),
    "offer_changes_requested": (
        "Changes were requested on the offer for “{job}”",
        "خواسته‌اند پیشنهاد «{job}» را اصلاح کنید",
    ),
    "offer_accepted": ("The offer for “{job}” was accepted 🎉", "پیشنهاد «{job}» پذیرفته شد 🎉"),
    "offer_declined": ("The offer for “{job}” was declined", "پیشنهاد «{job}» رد شد"),
    "large_export": (
        "An export of {rows} candidate rows was downloaded",
        "از {rows} کاندید خروجی گرفته شد",
    ),
    "manual_removal": ("Remove “{job}” from {channel}", "آگهی «{job}» را از {channel} بردارید"),
    "channel_failed": (
        "Publishing “{job}” on {channel} failed three times",
        "انتشار «{job}» در {channel} سه بار انجام نشد",
    ),
}

TOPICS: dict[str, str] = {
    "approval_requested": "approval_requested",
    "automation": "automation",
    "interview_assigned": "interview_assigned",
    "mention": "mention",
    "applicant_interview": "candidate_step",
    "applicant_interview_cancelled": "candidate_step",
    "applicant_interview_pending": "candidate_step",
    "applicant_interview_moved": "candidate_step",
    "applicant_offer": "candidate_step",
    "approval_result": "offer_decision",
    "candidate_reply": "message",
    "candidate_silent": "candidate_step",
    "channel_failed": "deadline",
    "draft_expired": "deadline",
    "draft_waiting": "approval_requested",
    "guided_unposted": "deadline",
    "hired": "offer_decision",
    "interview_cancelled": "interview_assigned",
    "interview_reminder": "interview_assigned",
    "interview_rescheduled": "interview_assigned",
    "interview_scheduled": "interview_assigned",
    "manual_removal": "deadline",
    "new_application": "application_received",
    "offer_expiring": "deadline",
    "offer_result": "offer_decision",
    "review_request": "approval_requested",
    "schedule_link_expired": "candidate_step",
    "scorecard_reminder": "deadline",
    "stage_rule": "automation",
    "team_added": "mention",
    "withdrawn": "candidate_step",
}


def topic_of(kind: str) -> str | None:
    return TOPICS.get(kind)


SOMEONE: Text = {"en": "A teammate", "fa": "یک همکار"}


def _value(param: Param, locale: str) -> str:
    if isinstance(param, Mapping):
        return str(param.get(locale) or param.get("en") or param.get("fa") or "")
    return str(param)


def notice(key: str, **params: Param) -> Text:
    en, fa = NOTICES[key]
    return {
        "en": en.format(**{k: _value(v, "en") for k, v in params.items()}),
        "fa": fa.format(**{k: _value(v, "fa") for k, v in params.items()}),
    }


def job_name(job: Any) -> Text:
    title = str(getattr(job, "title", "") or "")
    return {"en": str(getattr(job, "title_en", None) or title), "fa": title}


def stage_name(stage: Any) -> Text:
    name = str(getattr(stage, "name", "") or "")
    return {"en": str(getattr(stage, "name_en", None) or name), "fa": name}
