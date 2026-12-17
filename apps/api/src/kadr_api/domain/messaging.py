import re
from enum import StrEnum
from typing import Any


class TemplateKind(StrEnum):
    ACK = "ack"
    REVIEWING = "reviewing"
    INVITE = "invite"
    REMINDER = "reminder"
    REJECT = "reject"
    OFFER = "offer"
    WITHDRAWN = "withdrawn"
    CUSTOM = "custom"
    STILL_REVIEWING = "still_reviewing"
    PORTAL_LINK = "portal_link"
    REVIEW_RESULT = "review_result"


_VAR = re.compile(r"\{\{\s*([a-z_][a-z0-9_.]*)\s*\}\}")


class TemplateError(ValueError):
    pass


def variables(template: str) -> list[str]:
    return sorted(set(_VAR.findall(template)))


def render(template: str, context: dict[str, Any], *, strict: bool = True) -> str:

    def lookup(path: str) -> str:
        value: Any = context
        for part in path.split("."):
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                if strict:
                    raise TemplateError(f"unknown variable {{{{{path}}}}}")
                return ""
        return "" if value is None else str(value)

    return _VAR.sub(lambda m: lookup(m.group(1)), template)


SMS_FORBIDDEN_VARIABLES = frozenset({"offer.amount", "offer.salary", "offer.compensation"})


def check_sms_template(template: str) -> None:
    bad = SMS_FORBIDDEN_VARIABLES & set(variables(template))
    if bad:
        raise TemplateError(f"offer amounts are never sent by SMS: {sorted(bad)}")


def _t(kind: str, channel: str, locale: str, body: str, subject: str = "") -> dict[str, str]:
    return {"kind": kind, "channel": channel, "locale": locale, "subject": subject, "body": body}


DEFAULT_TEMPLATES: tuple[dict[str, str], ...] = (
    _t(
        "ack",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، سلام.\n\nدرخواست شما برای «{{job.title}}» در {{org.name}} رسید.\n"
        "هوش مصنوعی کمک می‌کند رزومه‌ها را بخوانیم و با شرایط آگهی مقایسه کنیم؛ "
        "تصمیم همیشه با یک انسان است و حق دارید بخواهید یک نفر درخواستتان را دوباره بررسی کند.\n\n"
        "وضعیت درخواستتان را از این لینک ببینید: {{portal.url}}\nاگر شما نبودید، این پیام را نادیده بگیرید.\n\nبا احترام،\nتیم استخدام {{org.name}}",
        "درخواست شما برای {{job.title}} رسید",
    ),
    _t(
        "ack",
        "email",
        "en",
        "Hi {{candidate.first_name}},\n\nThanks for applying to {{job.title}} at {{org.name}}. An AI assistant helps us read "
        "résumés against the requirements; a person always makes the decision and you can ask for a human review.\n\n"
        "Track your application: {{portal.url}}\nIf this wasn't you, ignore this message.\n\n{{org.name}} hiring team",
        "We received your application for {{job.title}}",
    ),
    _t(
        "ack",
        "sms",
        "fa",
        "درخواست شما برای {{job.title}} در {{org.name}} رسید. هوش مصنوعی در بررسی کمک می‌کند و تصمیم با انسان است. پیگیری: {{portal.url}} اگر شما نبودید، این پیام را نادیده بگیرید.",
    ),
    _t(
        "ack",
        "sms",
        "en",
        "{{org.name}} received your application for {{job.title}}. AI assists, a person decides. Track it: {{portal.url}} If this wasn't you, ignore this message.",
    ),
    _t(
        "portal_link",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، سلام.\n\nلینک پیگیری درخواست شما برای «{{job.title}}» در {{org.name}}:\n{{portal.url}}\n\n"
        "از همین صفحه می‌توانید وضعیت را ببینید، زمان مصاحبه انتخاب کنید یا درخواستتان را پس بگیرید. اگر شما نبودید، این پیام را نادیده بگیرید.",
        "لینک پیگیری درخواست شما در {{org.name}}",
    ),
    _t(
        "portal_link",
        "email",
        "en",
        "Hi {{candidate.first_name}},\n\nHere is the link to follow your application for {{job.title}} at {{org.name}}:\n"
        "{{portal.url}}\n\nFrom this page you can see your status, pick interview times or withdraw. If this wasn't you, ignore this message.",
        "Your application link at {{org.name}}",
    ),
    _t(
        "portal_link",
        "sms",
        "fa",
        "لینک پیگیری درخواست شما در {{org.name}}: {{portal.url}} اگر شما نبودید، این پیام را نادیده بگیرید.",
    ),
    _t(
        "portal_link",
        "sms",
        "en",
        "Your {{org.name}} application link: {{portal.url}} If this wasn't you, ignore this message.",
    ),
    _t(
        "reviewing",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، تیم استخدام {{org.name}} درخواست شما برای «{{job.title}}» را بررسی می‌کند. "
        "تصمیم که گرفته شد خبرتان می‌کنیم. وضعیت: {{portal.url}}",
        "درخواست شما در حال بررسی است",
    ),
    _t(
        "reviewing",
        "email",
        "en",
        "Hi {{candidate.first_name}}, the {{org.name}} hiring team is now reviewing your application for {{job.title}}. "
        "We will let you know as soon as there is a decision. Status: {{portal.url}}",
        "Your application is being reviewed",
    ),
    _t(
        "reviewing",
        "sms",
        "fa",
        "درخواست شما برای {{job.title}} در {{org.name}} در حال بررسی است. وضعیت: {{portal.url}}",
    ),
    _t(
        "reviewing",
        "sms",
        "en",
        "{{org.name}} is reviewing your application for {{job.title}}. Status: {{portal.url}}",
    ),
    _t(
        "invite",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، سلام.\n\nخوشحالیم که شما را به مصاحبه‌ی «{{job.title}}» دعوت کنیم. "
        "لطفاً یکی از زمان‌های پیشنهادی را تا {{link.deadline}} انتخاب کنید:\n{{portal.url}}\n\nتیم استخدام {{org.name}}",
        "دعوت به مصاحبه — {{job.title}}",
    ),
    _t(
        "invite",
        "email",
        "en",
        "Hi {{candidate.first_name}},\n\nWe'd love to invite you to interview for {{job.title}}. Please pick one of the "
        "suggested times by {{link.deadline}}:\n{{portal.url}}\n\n{{org.name}} hiring team",
        "Interview invitation — {{job.title}}",
    ),
    _t(
        "invite",
        "sms",
        "fa",
        "{{candidate.first_name}} عزیز، برای مصاحبه‌ی {{job.title}} زمان مناسبتان را تا {{link.deadline}} انتخاب کنید: {{portal.url}}",
    ),
    _t(
        "invite",
        "sms",
        "en",
        "Hi {{candidate.first_name}}, pick your interview time for {{job.title}} by {{link.deadline}}: {{portal.url}}",
    ),
    _t(
        "reminder",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، یادآوری می‌کنیم که مصاحبه‌ی «{{job.title}}» {{interview.when}} است.\n"
        "محل یا لینک: {{interview.where}}\n\nاگر می‌خواهید زمان را عوض کنید: {{portal.url}}",
        "یادآوری مصاحبه — {{job.title}}",
    ),
    _t(
        "reminder",
        "email",
        "en",
        "Hi {{candidate.first_name}}, a reminder that your interview for {{job.title}} is on {{interview.when}}.\n"
        "Where: {{interview.where}}\n\nNeed another time? {{portal.url}}",
        "Interview reminder — {{job.title}}",
    ),
    _t(
        "reminder",
        "sms",
        "fa",
        "یادآوری مصاحبه‌ی {{job.title}}: {{interview.when}}. {{interview.where}}",
    ),
    _t(
        "reminder",
        "sms",
        "en",
        "Reminder: {{job.title}} interview on {{interview.when}}. {{interview.where}}",
    ),
    _t(
        "reject",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، سلام.\n\nممنون که برای «{{job.title}}» درخواست دادید و وقت گذاشتید. "
        "درخواستتان را بررسی کردیم و این بار نمی‌توانیم با شما ادامه بدهیم.\n\n"
        "اگر فکر می‌کنید درخواستتان درست بررسی نشده، از این لینک بخواهید یک نفر دیگر دوباره بررسی‌اش کند: "
        "{{portal.url}}\n\nموفق باشید.\nتیم استخدام {{org.name}}",
        "نتیجه‌ی درخواست شما برای {{job.title}}",
    ),
    _t(
        "reject",
        "email",
        "en",
        "Hi {{candidate.first_name}},\n\nThank you for the time you spent on your application for {{job.title}}. "
        "After careful review, we won't be moving forward with your application this time.\n\n"
        "If you think a different person should take another look, you can ask for a human review here: {{portal.url}}\n\n"
        "We wish you every success.\n{{org.name}} hiring team",
        "Your application for {{job.title}}",
    ),
    _t(
        "reject",
        "sms",
        "fa",
        "{{candidate.first_name}} عزیز، ممنون از درخواستتان برای {{job.title}}؛ این بار ادامه نمی‌دهیم. درخواست بررسی دوباره: {{portal.url}}",
    ),
    _t(
        "reject",
        "sms",
        "en",
        "Hi {{candidate.first_name}}, thank you for applying to {{job.title}}; we won't continue this time. Human review: {{portal.url}}",
    ),
    _t(
        "offer",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، سلام.\n\nپیشنهاد همکاری {{org.name}} برای «{{job.title}}» آماده است. "
        "جزئیات را ببینید و جواب بدهید:\n{{portal.url}}\n\nتیم استخدام {{org.name}}",
        "پیشنهاد همکاری — {{job.title}}",
    ),
    _t(
        "offer",
        "email",
        "en",
        "Hi {{candidate.first_name}},\n\nWe're happy to share that our offer for {{job.title}} at {{org.name}} is ready. "
        "See the details and respond here:\n{{portal.url}}\n\n{{org.name}} hiring team",
        "Your offer — {{job.title}}",
    ),
    _t(
        "offer",
        "sms",
        "fa",
        "پیشنهاد همکاری {{org.name}} برای {{job.title}} آماده است. دیدن و جواب: {{portal.url}}",
    ),
    _t(
        "offer",
        "sms",
        "en",
        "Your offer from {{org.name}} for {{job.title}} is ready. View and respond: {{portal.url}}",
    ),
    _t(
        "still_reviewing",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، درخواست شما برای «{{job.title}}» هنوز در حال بررسی است؛ فراموشتان نکرده‌ایم. وضعیت: {{portal.url}}",
        "درخواست شما هنوز در حال بررسی است",
    ),
    _t(
        "still_reviewing",
        "email",
        "en",
        "Hi {{candidate.first_name}}, your application for {{job.title}} is still being reviewed — it hasn't been forgotten. "
        "Status: {{portal.url}}",
        "Your application is still being reviewed",
    ),
    _t(
        "still_reviewing",
        "sms",
        "fa",
        "درخواست شما برای {{job.title}} هنوز در حال بررسی است. وضعیت: {{portal.url}}",
    ),
    _t(
        "still_reviewing",
        "sms",
        "en",
        "Your {{job.title}} application is still under review. Status: {{portal.url}}",
    ),
    _t(
        "withdrawn",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، انصراف شما از «{{job.title}}» ثبت شد. ممنون از وقتی که گذاشتید.",
        "انصراف شما ثبت شد",
    ),
    _t(
        "withdrawn",
        "email",
        "en",
        "Hi {{candidate.first_name}}, your withdrawal from {{job.title}} is confirmed. Thank you for your time.",
        "Your withdrawal is confirmed",
    ),
    _t(
        "withdrawn",
        "sms",
        "fa",
        "انصراف شما از {{job.title}} در {{org.name}} ثبت شد. ممنون از وقتی که گذاشتید.",
    ),
    _t(
        "withdrawn",
        "sms",
        "en",
        "Your withdrawal from {{job.title}} at {{org.name}} is confirmed. Thank you.",
    ),
    _t(
        "review_result",
        "email",
        "fa",
        "{{candidate.first_name}} عزیز، درخواست شما برای «{{job.title}}» دوباره توسط {{reviewer.role}} بررسی شد.\n\n"
        "{{review.result}}\n\n{{portal.url}}",
        "نتیجه‌ی بررسی دوباره‌ی درخواست شما",
    ),
    _t(
        "review_result",
        "email",
        "en",
        "Hi {{candidate.first_name}}, your application for {{job.title}} was reviewed again by {{reviewer.role}}.\n\n"
        "{{review.result}}\n\n{{portal.url}}",
        "The result of your human review",
    ),
    _t(
        "review_result",
        "sms",
        "fa",
        "نتیجه‌ی بررسی دوباره‌ی درخواست {{job.title}} آماده است: {{portal.url}}",
    ),
    _t(
        "review_result",
        "sms",
        "en",
        "The human review of your {{job.title}} application is ready: {{portal.url}}",
    ),
)
