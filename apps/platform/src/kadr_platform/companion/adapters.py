from typing import Any

VERSION = 1

BOARD = "job_board"
NETWORK = "network"
MESSENGER = "messenger"

PROVIDERS: dict[str, dict[str, Any]] = {
    "jobinja": {
        "name": "Jobinja",
        "name_fa": "جابینجا",
        "kind": BOARD,
        "hosts": ["jobinja.ir"],
        "locale": "fa",
    },
    "jobvision": {
        "name": "JobVision",
        "name_fa": "جاب‌ویژن",
        "kind": BOARD,
        "hosts": ["jobvision.ir"],
        "locale": "fa",
    },
    "quera": {
        "name": "Quera",
        "name_fa": "کوئرا",
        "kind": BOARD,
        "hosts": ["quera.org"],
        "locale": "fa",
        "profiles": True,
    },
    "irantalent": {
        "name": "IranTalent",
        "name_fa": "ایران‌تلنت",
        "kind": BOARD,
        "hosts": ["irantalent.com"],
        "locale": "fa",
    },
    "e-estekhdam": {
        "name": "e-Estekhdam",
        "name_fa": "ای‌استخدام",
        "kind": BOARD,
        "hosts": ["e-estekhdam.com"],
        "locale": "fa",
    },
    "karboom": {
        "name": "Karboom",
        "name_fa": "کاربوم",
        "kind": BOARD,
        "hosts": ["karboom.io"],
        "locale": "fa",
    },
    "divar": {
        "name": "Divar",
        "name_fa": "دیوار",
        "kind": BOARD,
        "hosts": ["divar.ir"],
        "locale": "fa",
    },
    "linkedin": {
        "name": "LinkedIn",
        "name_fa": "LinkedIn",
        "kind": NETWORK,
        "hosts": ["linkedin.com"],
        "locale": "en",
        "profiles": True,
        "messages": True,
    },
    "x": {
        "name": "X",
        "name_fa": "ایکس",
        "kind": NETWORK,
        "hosts": ["x.com", "twitter.com"],
        "locale": "en",
        "profiles": True,
    },
    "github": {
        "name": "GitHub",
        "name_fa": "GitHub",
        "kind": NETWORK,
        "hosts": ["github.com"],
        "locale": "en",
        "profiles": True,
    },
    "telegram": {
        "name": "Telegram",
        "name_fa": "تلگرام",
        "kind": MESSENGER,
        "hosts": ["web.telegram.org"],
        "locale": "fa",
        "messages": True,
    },
    "bale": {
        "name": "Bale",
        "name_fa": "بله",
        "kind": MESSENGER,
        "hosts": ["web.bale.ai"],
        "locale": "fa",
        "messages": True,
    },
    "instagram": {
        "name": "Instagram",
        "name_fa": "اینستاگرام",
        "kind": NETWORK,
        "hosts": ["instagram.com"],
        "locale": "fa",
        "profiles": True,
        "messages": True,
    },
}

FIELDS: dict[str, list[str]] = {
    "title": [
        "عنوان شغلی",
        "عنوان آگهی",
        "عنوان موقعیت",
        "عنوان",
        "job title",
        "position title",
        "title",
    ],
    "description": [
        "شرح شغل",
        "شرح موقعیت شغلی",
        "توضیحات آگهی",
        "توضیحات",
        "شرح وظایف",
        "job description",
        "description",
        "about the role",
    ],
    "requirements": [
        "شرایط احراز",
        "مهارت‌های مورد نیاز",
        "شاخص‌های کلیدی",
        "requirements",
        "qualifications",
    ],
    "city": ["شهر", "استان", "محل کار", "موقعیت مکانی", "city", "location"],
    "employment_type": [
        "نوع همکاری",
        "نوع قرارداد",
        "نوع استخدام",
        "employment type",
        "job type",
        "contract type",
    ],
    "remote_type": ["دورکاری", "نحوه همکاری", "حضوری", "workplace type", "remote", "workplace"],
    "category": ["دسته‌بندی شغلی", "دسته بندی", "گروه شغلی", "حوزه فعالیت", "category", "function"],
    "seniority": ["سطح ارشدیت", "سابقه کار", "سطح", "seniority", "experience level"],
    "salary_min": [
        "حداقل حقوق",
        "حقوق از",
        "حقوق پیشنهادی",
        "حقوق",
        "minimum salary",
        "salary from",
        "salary",
    ],
    "salary_max": ["حداکثر حقوق", "حقوق تا", "maximum salary", "salary to"],
    "apply_url": [
        "لینک ارسال رزومه",
        "نحوه ارسال رزومه",
        "آدرس ارسال رزومه",
        "application link",
        "apply url",
        "external apply",
    ],
    "skills": ["مهارت‌ها", "مهارت ها", "تگ‌ها", "skills", "tags"],
    "headcount": ["تعداد نفرات", "تعداد مورد نیاز", "headcount", "openings"],
}

CHOICES: dict[str, dict[str, list[str]]] = {
    "employment_type": {
        "full_time": ["تمام وقت", "تمام‌وقت", "full-time", "full time"],
        "part_time": ["پاره وقت", "پاره‌وقت", "نیمه وقت", "part-time", "part time"],
        "contract": ["پروژه‌ای", "پروژه ای", "قراردادی", "contract", "freelance"],
        "internship": ["کارآموزی", "internship", "intern"],
    },
    "remote_type": {
        "onsite": ["حضوری", "on-site", "onsite", "in office"],
        "hybrid": ["هیبرید", "ترکیبی", "hybrid"],
        "remote": ["دورکاری", "دورکار", "remote"],
    },
}

SUBMIT = [
    "انتشار آگهی",
    "ثبت آگهی",
    "انتشار",
    "ثبت و انتشار",
    "ثبت",
    "publish",
    "post job",
    "submit",
]
REMOVE = [
    "بستن آگهی",
    "غیرفعال کردن",
    "حذف آگهی",
    "توقف انتشار",
    "close job",
    "deactivate",
    "unpublish",
]
NEXT = ["ادامه", "بعدی", "مرحله بعد", "مرحله‌ی بعد", "next", "continue", "next step"]
ENTRY = [
    "ثبت آگهی استخدام",
    "ثبت آگهی جدید",
    "آگهی جدید",
    "ایجاد آگهی",
    "درج آگهی",
    "post a job",
    "new job",
    "create job",
]
JOB_CATEGORY = ["استخدام و کاریابی", "استخدام", "jobs", "recruitment", "hiring"]
CONFIRM = ["تأیید", "تایید", "بله", "confirm", "yes", "ok"]
SIGN_IN = ["ورود", "ورود کارفرما", "وارد شوید", "sign in", "log in", "login"]


def config() -> dict[str, Any]:
    return {
        "version": VERSION,
        "providers": PROVIDERS,
        "fields": FIELDS,
        "choices": CHOICES,
        "submit": SUBMIT,
        "remove": REMOVE,
        "confirm": CONFIRM,
        "sign_in": SIGN_IN,
        "next": NEXT,
        "entry": ENTRY,
        "job_category": JOB_CATEGORY,
    }


def provider_for(host: str) -> str | None:
    name = host.lower().removeprefix("www.")
    for provider, meta in PROVIDERS.items():
        if any(name == h or name.endswith(f".{h}") for h in meta["hosts"]):
            return provider
    return None
