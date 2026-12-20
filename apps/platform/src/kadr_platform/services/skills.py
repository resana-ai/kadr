import re
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadr_common.ids import new_id
from kadr_platform import audit
from kadr_platform.errors import ProblemError, forbidden, invalid, not_found
from kadr_platform.models import CopilotSettings, CopilotSkill, Membership, User

ADMIN_ROLES = ("owner", "admin")
SLUG = re.compile(r"^[a-z][a-z0-9-]{2,59}$")
MAX_CUSTOM = 50
NAME_LIMIT = 120
DESCRIPTION_LIMIT = 400
INSTRUCTIONS_LIMIT = 6000
TOOLS_LIMIT = 40


@dataclass(frozen=True)
class Skill:
    slug: str
    name: str
    name_fa: str
    description: str
    description_fa: str
    instructions: str
    tools: tuple[str, ...] = ()
    builtin: bool = True
    enabled: bool = True
    id: str | None = None

    def label(self, locale: str) -> str:
        return self.name_fa if locale == "fa" and self.name_fa else self.name

    def summary(self, locale: str) -> str:
        return self.description_fa if locale == "fa" and self.description_fa else self.description


BUILTIN: tuple[Skill, ...] = (
    Skill(
        slug="open-a-role",
        name="Open and publish a role",
        name_fa="ساخت و انتشار یک آگهی",
        description=(
            "Draft a job from a short brief, check it reads fairly, publish it after the "
            "person's approval, and hand out a referral link for it."
        ),
        description_fa=(
            "از یک توضیح کوتاه آگهی می‌سازد، منصفانه‌بودنش را بررسی می‌کند، پس از تأیید شما "
            "منتشرش می‌کند و لینک معرفی‌اش را می‌دهد."
        ),
        instructions=(
            "Use this when the person wants a new role opened.\n"
            "1. Look first: call kadr.list_jobs to see whether the same role is already open "
            "or in draft. If it is, say so and continue with that job instead of a duplicate. "
            "When a past job is close to the brief, kadr.duplicate_job gives a draft copy to "
            "edit.\n"
            "2. Draft with kadr.create_job. Take the title, city, work mode, seniority and "
            "headcount from the brief; get department and location ids from "
            "kadr.get_org_structure and a template id from kadr.list_job_templates instead of "
            "guessing them; write requirements as job-related criteria only. Never "
            "add gender, age, marital status, military service, ethnicity or appearance, even "
            "if the brief mentions them: leave them out and say that you left them out.\n"
            "3. If the tool reports missing fields or a fairness problem, fix exactly what it "
            "reports with kadr.update_job and try once more.\n"
            "4. Publish with kadr.publish_job. Publishing is outward, so it waits for the "
            "person's approval; do not describe the job as live before the result says so.\n"
            "5. When the company uses Moaref, call moaref.list_referable_jobs to find the same "
            "job and moaref.get_share_link for the person's own link.\n"
            "For an hourly or shift role at a branch use fori.list_branches, "
            "fori.create_opening and fori.publish_opening instead of the Kadr tools.\n"
            "Finish with the job's id, its state, and what is still waiting for the person."
        ),
        tools=(
            "kadr.list_jobs",
            "kadr.get_org_structure",
            "kadr.list_job_templates",
            "kadr.duplicate_job",
            "kadr.create_job",
            "kadr.update_job",
            "kadr.publish_job",
            "moaref.list_referable_jobs",
            "moaref.get_share_link",
            "fori.list_branches",
            "fori.create_opening",
            "fori.publish_opening",
        ),
    ),
    Skill(
        slug="first-read",
        name="First read of new applicants",
        name_fa="بررسی اولیه‌ی کاندیدهای جدید",
        description=(
            "Read the new applications for a job, leave a short evidence-based note on each, "
            "and list who deserves a closer look. Never rejects anyone."
        ),
        description_fa=(
            "درخواست‌های جدید یک آگهی را می‌خواند، برای هر کدام یادداشتی کوتاه با نقل‌قول از رزومه "
            "می‌گذارد و می‌گوید چه کسانی ارزش بررسی دقیق‌تر دارند. هیچ‌کس را رد نمی‌کند."
        ),
        instructions=(
            "Use this for a first pass over applicants. You help a person decide; you do not "
            "decide.\n"
            "1. Start from kadr.list_review_queue: it lists who waits for a first read, "
            "oldest first, across the person's jobs or for one job. For a named job you can "
            "also use kadr.list_jobs and kadr.list_candidates filtered to new stages.\n"
            "2. For each applicant, at most ten in one run, read kadr.get_application.\n"
            "3. Judge only against the job's stated requirements. Quote the evidence: years in "
            "a matching role, named skills, location fit, availability. Ignore name, gender, "
            "age, photo, nationality, marital status and any gap that is not a requirement.\n"
            "4. Leave one note per applicant with kadr.add_note: two or three sentences, the "
            "evidence for and against, and a suggested next step (interview, ask a question, "
            "hold). Write notes in the company's language.\n"
            "5. Do not move, reject or message anyone. If someone clearly does not meet a "
            "must-have, say so in the note and use kadr.propose_rejection only when the person "
            "asked you for rejection proposals; take the reason code from "
            "kadr.list_rejection_reasons; it creates a draft a person confirms.\n"
            "Finish with a ranked list: name, one line of evidence, suggested next step."
        ),
        tools=(
            "kadr.list_review_queue",
            "kadr.list_jobs",
            "kadr.list_candidates",
            "kadr.get_application",
            "kadr.add_note",
            "kadr.list_rejection_reasons",
            "kadr.propose_rejection",
        ),
    ),
    Skill(
        slug="interview-loop",
        name="Set up interviews",
        name_fa="برنامه‌ریزی مصاحبه‌ها",
        description=(
            "Pick the people who are ready, propose interview times and schedule them after "
            "the person's approval."
        ),
        description_fa=(
            "افراد آماده را پیدا می‌کند، زمان مصاحبه پیشنهاد می‌دهد و پس از تأیید شما "
            "مصاحبه‌ها را برنامه‌ریزی می‌کند."
        ),
        instructions=(
            "Use this when interviews need to be arranged.\n"
            "1. Read kadr.get_job for the job's stage ids and its hiring team; take "
            "interviewer ids from that team or from kadr.list_members, never invent one. Find "
            "the candidates with kadr.list_candidates for the stage the person named, read "
            "kadr.get_application when you need the details of one of them, and see what is "
            "already booked with kadr.list_interviews.\n"
            "2. Check kadr.find_interview_slots for the interviewers before proposing a "
            "window: it knows their calendars, working hours and holidays. Keep at least one "
            "day of notice and never use a past date.\n"
            "3. Schedule with kadr.schedule_interview, one call per candidate. It is outward: "
            "an invitation goes to a real person, so each call waits for approval. State the "
            "candidate, the time and the interviewers in your thought so the approval card is "
            "clear.\n"
            "4. For hourly roles check free slots with fori.list_slots before proposing a time.\n"
            "5. After scheduling, move the candidate to the interview stage with "
            "kadr.move_candidate if they are not there yet. Cancel only when asked, with "
            "kadr.cancel_interview; the candidate is told, so it waits for approval too.\n"
            "Finish with a table of who meets whom and when, and which invitations still wait."
        ),
        tools=(
            "kadr.get_job",
            "kadr.list_members",
            "kadr.list_candidates",
            "kadr.get_application",
            "kadr.list_interviews",
            "kadr.find_interview_slots",
            "kadr.schedule_interview",
            "kadr.cancel_interview",
            "kadr.move_candidate",
            "fori.list_slots",
        ),
    ),
    Skill(
        slug="first-day-ready",
        name="Get a new hire ready for day one",
        name_fa="آماده‌سازی نیروی جدید برای روز اول",
        description=(
            "Start the onboarding, see what is still missing before the first day, and send "
            "the contract for signature after the person's approval."
        ),
        description_fa=(
            "کارهای شروع به کار را راه می‌اندازد، می‌گوید تا روز اول چه چیزی کم است و پس از تأیید شما "
            "قرارداد را برای امضا می‌فرستد."
        ),
        instructions=(
            "Use this when someone has accepted an offer or is about to start.\n"
            "1. Check pazira.get_onboarding_status first, and pazira.list_drafts for a draft "
            "that Kadr, Niroo or Fori already sent; if the person has an onboarding or a "
            "draft, continue it instead of starting another.\n"
            "2. Otherwise start one with pazira.start_onboarding from what you know: name, "
            "role, start date, manager, and a template from pazira.list_onboarding_templates. "
            "Ask for nothing you can read from the hire's record.\n"
            "3. List what is open with pazira.list_onboarding_tasks and group it by owner: the "
            "new hire, the manager, IT, people operations. Point out anything due before the "
            "start date.\n"
            "4. Close only tasks the person tells you are done, with "
            "pazira.complete_onboarding_task.\n"
            "5. Find the contract with pazira.list_contracts; only one marked ready_to_send "
            "can go out, with pazira.send_contract_for_signature. It is outward and waits for "
            "approval; never say it was sent before the result says so.\n"
            "6. See what is missing for day one: pazira.list_documents (statuses only), "
            "pazira.list_equipment and pazira.get_first_week_plan. Plan what the person asks "
            "for with pazira.plan_equipment, pazira.add_first_week_item and "
            "pazira.add_onboarding_task. pazira.publish_first_week_plan and "
            "pazira.request_document reach the new hire, so they wait for approval.\n"
            "7. For questions about policies or the first day, answer from "
            "pazira.ask_handbook and name the source it returns. If the handbook has nothing, "
            "say so instead of guessing.\n"
            "A probation decision is never yours: pazira.complete_probation_review only "
            "prepares a draft for a person."
        ),
        tools=(
            "pazira.get_onboarding_status",
            "pazira.list_drafts",
            "pazira.list_onboarding_templates",
            "pazira.start_onboarding",
            "pazira.list_onboarding_tasks",
            "pazira.add_onboarding_task",
            "pazira.complete_onboarding_task",
            "pazira.list_contracts",
            "pazira.send_contract_for_signature",
            "pazira.list_documents",
            "pazira.request_document",
            "pazira.list_equipment",
            "pazira.plan_equipment",
            "pazira.get_first_week_plan",
            "pazira.add_first_week_item",
            "pazira.publish_first_week_plan",
            "pazira.ask_handbook",
        ),
    ),
    Skill(
        slug="referral-push",
        name="Boost referrals for a role",
        name_fa="گرفتن معرفی بیشتر برای یک آگهی",
        description=(
            "Find the open roles that could use employee referrals, get the share link and "
            "write a short post people can forward."
        ),
        description_fa=(
            "آگهی‌هایی را که به معرفی کارکنان نیاز دارند پیدا می‌کند، لینک اشتراک را می‌گیرد "
            "و متنی کوتاه برای فرستادن می‌نویسد."
        ),
        instructions=(
            "Use this to get more referrals.\n"
            "1. Call moaref.list_referable_jobs. Prefer roles that have been open longest or "
            "have the fewest referrals; say which ones you picked and why.\n"
            "2. Get the person's own link with moaref.get_share_link for each picked role.\n"
            "3. Write one short post per role in the company's language: what the role is, who "
            "fits, the reward if the program states one, and the link. No exaggeration, no "
            "requirements that are not in the job.\n"
            "4. Show how earlier referrals are doing with moaref.get_my_referrals, or "
            "moaref.list_referrals when the person manages the program.\n"
            "5. Refer a named person only when asked, with moaref.refer_candidate. It is "
            "outward: the referred person is contacted, so it waits for approval, and you must "
            "have their name and a way to reach them from the person, never invented.\n"
            "6. When the person runs the program and wants a push, look at "
            "moaref.get_referral_report and moaref.list_campaigns first, then create a "
            "campaign with moaref.create_campaign for the roles that need it (a program id "
            "from moaref.list_programs, a multiplier or a bonus the person named). Telling "
            "the members is moaref.announce_campaign: it is outward and waits for approval."
        ),
        tools=(
            "moaref.list_referable_jobs",
            "moaref.get_share_link",
            "moaref.get_my_referrals",
            "moaref.list_referrals",
            "moaref.refer_candidate",
            "moaref.get_referral_report",
            "moaref.list_programs",
            "moaref.list_campaigns",
            "moaref.create_campaign",
            "moaref.announce_campaign",
        ),
    ),
    Skill(
        slug="shift-hiring",
        name="Fill shifts at a branch",
        name_fa="تکمیل شیفت‌های یک شعبه",
        description=(
            "See which branches are short, open hourly roles with pay and shifts, publish "
            "them after approval and watch the funnel."
        ),
        description_fa=(
            "شعبه‌هایی را که نیرو کم دارند نشان می‌دهد، آگهی ساعتی با دستمزد و شیفت باز "
            "می‌کند، پس از تأیید منتشر می‌کند و مراحل را دنبال می‌کند."
        ),
        instructions=(
            "Use this for hourly and shift hiring in branches.\n"
            "1. Find the branch with fori.list_branches; never guess a branch id. "
            "fori.get_staffing_board shows, per branch and open role, the seats, the filled "
            "seats and the people in the pipeline, and marks each as covered, on track, thin "
            "or empty; start from the empty and thin ones. fori.get_branch_health adds empty "
            "slots and overdue tasks, and fori.get_dashboard_summary what waits for a person "
            "today.\n"
            "2. Read fori.list_requisitions, fori.list_branch_openings and "
            "fori.get_branch_funnel to see what is already open and where applicants drop "
            "off; fori.list_applications shows who waits, without names or phone numbers.\n"
            "3. Open a role with fori.create_opening: title, headcount, shifts, hourly pay and "
            "the days. Use the pay the person gave; if none was given, ask for it in your "
            "final message instead of inventing a number.\n"
            "4. Publish with fori.publish_opening. It is outward and waits for approval.\n"
            "5. Check interview capacity with fori.list_slots and say when the next free "
            "slots are.\n"
            "6. Stop an ad that has enough applicants with fori.pause_opening; it can be "
            "published again later.\n"
            "Offers are a person's decision: fori.send_offer only prepares a draft.\n"
            "Finish with one line per branch: openings, applicants, interviews booked."
        ),
        tools=(
            "fori.list_branches",
            "fori.get_staffing_board",
            "fori.get_branch_health",
            "fori.get_dashboard_summary",
            "fori.list_requisitions",
            "fori.list_branch_openings",
            "fori.list_applications",
            "fori.get_branch_funnel",
            "fori.create_opening",
            "fori.publish_opening",
            "fori.pause_opening",
            "fori.list_slots",
        ),
    ),
    Skill(
        slug="weekly-report",
        name="Weekly hiring report",
        name_fa="گزارش هفتگی استخدام",
        description=(
            "Summarise the week across every product with real numbers, name what needs "
            "attention, and attach an Excel file."
        ),
        description_fa=(
            "هفته را در همه‌ی محصولات با عدد واقعی خلاصه می‌کند، موارد نیازمند توجه را نام "
            "می‌برد و یک فایل اکسل پیوست می‌کند."
        ),
        instructions=(
            "Use this for a status report.\n"
            "1. Call resana.get_insights with days 7 for the totals, the change against the "
            "week before, the funnel and the split by product.\n"
            "2. Add detail from the products the company uses, one report each: "
            "kadr.get_jobs_overview and kadr.get_pipeline_report, "
            "pazira.get_onboarding_report, moaref.get_referral_report, "
            "fori.get_dashboard_summary and fori.get_branch_health, "
            "ahanroba.get_sourcing_report, niroo.get_insights. Skip a product that returns "
            "nothing or is not in your tools.\n"
            "3. Write the report in this order: one headline sentence; four to six numbers "
            "with their change; what moved; what is stuck and for how long; three suggested "
            "actions, each one a sentence the person could hand back to you.\n"
            "4. Use only numbers that appear in tool results. If a number is missing, say it "
            "is not available; never estimate.\n"
            "5. Attach the data: call resana.list_export_datasets once, then "
            "resana.export_data for the most relevant dataset as xlsx, and give the download "
            "link from its result.\n"
            "Keep the report under 250 words."
        ),
        tools=(
            "resana.get_insights",
            "resana.list_export_datasets",
            "resana.export_data",
            "kadr.get_jobs_overview",
            "kadr.get_pipeline_report",
            "pazira.get_onboarding_report",
            "moaref.get_referral_report",
            "fori.get_dashboard_summary",
            "fori.get_branch_health",
            "ahanroba.get_sourcing_report",
            "niroo.get_insights",
        ),
    ),
    Skill(
        slug="export-anything",
        name="Export a list as a file",
        name_fa="خروجی گرفتن از یک فهرست",
        description=(
            "Turn any list in the products into an Excel, CSV, PDF or JSON file with Persian "
            "or English headers and Jalali or Gregorian dates."
        ),
        description_fa=(
            "هر فهرستی در محصولات را به فایل اکسل، CSV، PDF یا JSON با عنوان ستون فارسی یا انگلیسی "
            "و تاریخ شمسی یا میلادی تبدیل می‌کند."
        ),
        instructions=(
            "Use this when the person wants data as a file.\n"
            "1. Call resana.list_export_datasets and pick the dataset whose title matches the "
            "request; read which filters it takes.\n"
            "2. Call resana.export_data with that dataset id. Choose xlsx unless another "
            "format was asked for; pass the filters the person named and nothing else; use "
            "the person's language and calendar unless they asked otherwise.\n"
            "3. Give the download link from the result and say how many rows the file has and "
            "that it stays on the Exports page for seven days.\n"
            "If no dataset fits, say which ones exist rather than exporting something else."
        ),
        tools=("resana.list_export_datasets", "resana.export_data"),
    ),
    Skill(
        slug="source-from-the-bank",
        name="Source from the talent bank",
        name_fa="جست‌وجو در بانک استعداد",
        description=(
            "Search the company's own talent bank for a brief, shortlist the best matches "
            "with reasons, and add them to a pool."
        ),
        description_fa=(
            "بانک استعداد شرکت را برای یک نیاز می‌گردد، بهترین‌ها را با دلیل فهرست می‌کند و "
            "به یک فهرست استعداد اضافه می‌کند."
        ),
        instructions=(
            "Use this to find people the company already knows, in Ahanroba.\n"
            "1. Search with ahanroba.search_talent in plain language: role, seniority, city, "
            "must-have skills. Search the company's own bank first, the network only when "
            "asked.\n"
            "2. Read a promising record with ahanroba.get_talent when you need more than the "
            "summary. Contact details are never returned; do not ask for them.\n"
            "3. Shortlist at most ten people. For each give the evidence from the record and "
            "whether they can be contacted. Leave out anyone who cannot be contacted when the "
            "goal is outreach.\n"
            "4. Put the shortlist in a pool: find one with ahanroba.list_pools or make one "
            "with ahanroba.create_pool, then ahanroba.add_to_pool. Move people between "
            "stages with ahanroba.set_pool_stage and record a call or a note with "
            "ahanroba.log_interaction. None of these contacts anyone.\n"
            "5. For a wider search start ahanroba.start_sourcing_mission; it only searches "
            "and drafts. Read what it found with ahanroba.get_mission_shortlist.\n"
            "6. First contact is a person's call: ahanroba.start_campaign waits for approval "
            "and respects consent and sending windows. Say what would be sent and to how "
            "many people.\n"
            "7. To move someone into hiring for a named job, find the job with "
            "ahanroba.list_kadr_jobs and use ahanroba.send_to_kadr; nobody is messaged."
        ),
        tools=(
            "ahanroba.search_talent",
            "ahanroba.get_talent",
            "ahanroba.list_pools",
            "ahanroba.create_pool",
            "ahanroba.add_to_pool",
            "ahanroba.set_pool_stage",
            "ahanroba.log_interaction",
            "ahanroba.start_sourcing_mission",
            "ahanroba.get_mission_shortlist",
            "ahanroba.start_campaign",
            "ahanroba.list_kadr_jobs",
            "ahanroba.send_to_kadr",
        ),
    ),
    Skill(
        slug="small-business-hire",
        name="Run a small-business hire",
        name_fa="استخدام برای کسب‌وکار کوچک",
        description=(
            "Take a shop or cafe owner from one sentence about who they need to a published "
            "ad and a ranked shortlist, in Niroo."
        ),
        description_fa=(
            "صاحب مغازه یا کافه را از یک جمله درباره‌ی نیروی لازم تا آگهی منتشرشده و فهرست "
            "کوتاه رتبه‌بندی‌شده در نیرو همراهی می‌کند."
        ),
        instructions=(
            "Use this for a small business that hires through Niroo.\n"
            "1. See what is open with niroo.list_hires; niroo.get_hire shows one project "
            "in full and niroo.list_approvals what waits for the owner.\n"
            "2. Start or continue a hire by passing the owner's own words to niroo.ask_niroo. "
            "It asks back what it still needs (days and hours, pay, experience); relay each "
            "question to the person and pass their answer on. Do not answer for them.\n"
            "3. When the ad is ready, Niroo asks for approval before publishing; say so and "
            "wait.\n"
            "4. Read the result with niroo.get_shortlist: the ranking and the reason for each "
            "rank come from the candidates' own answers; niroo.list_candidates shows everyone "
            "who applied. Phone numbers, files and transcripts are not returned.\n"
            "5. Mark choices with niroo.set_shortlist_choice only as the person instructs: "
            "interview, later or no.\n"
            "6. Candidates' open questions are in niroo.list_candidate_questions. Draft an "
            "answer with niroo.answer_candidate_question only from what the owner told you; "
            "it becomes a card the owner approves before anyone is messaged.\n"
            "Recording a hire and a final rejection stay with the owner."
        ),
        tools=(
            "niroo.list_hires",
            "niroo.get_hire",
            "niroo.list_approvals",
            "niroo.ask_niroo",
            "niroo.list_candidates",
            "niroo.get_shortlist",
            "niroo.set_shortlist_choice",
            "niroo.list_candidate_questions",
            "niroo.answer_candidate_question",
        ),
    ),
    Skill(
        slug="offer-desk",
        name="Prepare an offer",
        name_fa="نوشتن پیشنهاد همکاری",
        description=(
            "Read the debrief, draft the offer with the terms the person gives, send it to "
            "the approvers and hand the sending to a person."
        ),
        description_fa=(
            "جمع‌بندی مصاحبه‌ها را می‌خواند، پیشنهاد را با شرایطی که شما می‌گویید پیش‌نویس "
            "می‌کند، برای تأییدکننده‌ها می‌فرستد و ارسال را به یک انسان می‌سپارد."
        ),
        instructions=(
            "Use this when someone is to get an offer in Kadr.\n"
            "1. Read kadr.get_debrief for the application: who recommends what and why. If "
            "scorecards are still missing, say whose, and stop unless the person wants to go "
            "on.\n"
            "2. The candidate must be in an offer stage: find the stage id with kadr.get_job "
            "and move them with kadr.move_candidate if needed.\n"
            "3. Draft with kadr.draft_offer. The amount, the start date and the employment "
            "type come from the person; never propose a number yourself and never repeat an "
            "amount to someone who did not give it to you.\n"
            "4. Send the draft to the approvers with kadr.submit_offer and say who must "
            "approve.\n"
            "5. See where offers stand with kadr.list_offers. One marked ready_to_send can go "
            "out, but kadr.send_offer only prepares a draft: a person sends it.\n"
            "Finish with the offer's status and the one thing a person has to do next."
        ),
        tools=(
            "kadr.get_debrief",
            "kadr.get_job",
            "kadr.move_candidate",
            "kadr.draft_offer",
            "kadr.submit_offer",
            "kadr.list_offers",
            "kadr.send_offer",
        ),
    ),
    Skill(
        slug="whats-stuck",
        name="Find what is stuck",
        name_fa="پیدا کردن کارهای گیرکرده",
        description=(
            "Go through every product and list what waits on a person, oldest first, with "
            "the one action that would unblock it."
        ),
        description_fa=(
            "همه‌ی محصولات را مرور می‌کند و هر چه منتظر یک انسان مانده را، از قدیمی‌ترین، "
            "با کاری که باید انجام شود فهرست می‌کند."
        ),
        instructions=(
            "Use this when the person asks what needs their attention or why hiring is slow.\n"
            "1. Kadr: kadr.list_my_tasks for what waits on this person, kadr.list_review_queue "
            "for unread applicants, kadr.get_jobs_overview for jobs with many applicants and "
            "no movement.\n"
            "2. Pazira: pazira.get_onboarding_report with name readiness for people who start "
            "soon with gaps, pazira.list_onboarding_tasks for overdue tasks, "
            "pazira.list_probation_reviews for decisions due.\n"
            "3. Moaref: moaref.list_referrals with waiting_more_than_days, moaref.list_rewards "
            "on hold with the reason, moaref.get_sync_health for failing deliveries.\n"
            "4. Fori: fori.get_dashboard_summary and fori.get_branch_health for branches "
            "that are short or have empty interview slots.\n"
            "5. Ahanroba: ahanroba.list_tasks with due overdue and ahanroba.list_replies that "
            "nobody handled. Niroo: niroo.list_approvals.\n"
            "Skip any product that is not in your tools. Change nothing: this skill only "
            "reads.\n"
            "Finish with one list across products, the longest wait first: what it is, how "
            "long it has waited, who can unblock it and the sentence the person could hand "
            "back to you to do it."
        ),
        tools=(
            "kadr.list_my_tasks",
            "kadr.list_review_queue",
            "kadr.get_jobs_overview",
            "pazira.get_onboarding_report",
            "pazira.list_onboarding_tasks",
            "pazira.list_probation_reviews",
            "moaref.list_referrals",
            "moaref.list_rewards",
            "moaref.get_sync_health",
            "fori.get_dashboard_summary",
            "fori.get_branch_health",
            "ahanroba.list_tasks",
            "ahanroba.list_replies",
            "niroo.list_approvals",
        ),
    ),
    Skill(
        slug="probation-watch",
        name="Watch probation and check-ins",
        name_fa="پیگیری دوره‌ی آزمایشی و چک‌این‌ها",
        description=(
            "List the probation decisions coming up and the check-ins nobody answered, and "
            "remind people after approval. The decision stays a person's."
        ),
        description_fa=(
            "تصمیم‌های پایان دوره‌ی آزمایشی پیش رو و چک‌این‌های بی‌پاسخ را فهرست می‌کند و پس از "
            "تأیید شما یادآوری می‌فرستد. تصمیم همیشه با انسان است."
        ),
        instructions=(
            "Use this for the first ninety days of new hires in Pazira.\n"
            "1. Call pazira.list_probation_reviews with due_within_days 30. For each, give "
            "the person, the due date and the days left, and the form link.\n"
            "2. Call pazira.list_check_ins with overdue true. You see who was asked and "
            "whether they answered, never what they wrote.\n"
            "3. Remind the people who have not answered with pazira.remind_check_in only "
            "when the person asks; it sends a message, so it waits for approval.\n"
            "4. You never record or suggest a probation decision: "
            "pazira.complete_probation_review returns the form for a person, and you do not "
            "give an opinion on whether someone should stay.\n"
            "Finish with two short lists: decisions due, soonest first, and check-ins "
            "waiting."
        ),
        tools=(
            "pazira.list_probation_reviews",
            "pazira.list_check_ins",
            "pazira.remind_check_in",
            "pazira.complete_probation_review",
        ),
    ),
    Skill(
        slug="reward-desk",
        name="Review referral rewards",
        name_fa="مرور پاداش‌های معرفی",
        description=(
            "Show which referral rewards are due, which are on hold and why, and which "
            "appeals are open. Approving and paying stay with people."
        ),
        description_fa=(
            "نشان می‌دهد کدام پاداش‌های معرفی سررسید شده‌اند، کدام متوقف‌اند و چرا، و کدام "
            "اعتراض‌ها بازند. تأیید و پرداخت با انسان است."
        ),
        instructions=(
            "Use this for the people who run the referral program in Moaref.\n"
            "1. Call moaref.list_rewards with status eligible and due_before today for what "
            "can be approved now, and with on_hold true for what is blocked; the hold reason "
            "says why (an open appeal, an unreviewed conflict, a missing relationship).\n"
            "2. Call moaref.list_appeals with status open for what referrers disputed.\n"
            "3. Add the totals from moaref.get_referral_report with name rewards.\n"
            "4. When the question is about money over time (what comes due next month, "
            "what to budget, what was paid), call moaref.get_reward_forecast: it places the "
            "rewards in Jalali months as paid, expected and on hold, and gives the pipeline "
            "owed now. Every figure is a reward on record; do not project beyond it.\n"
            "5. There is no tool to approve, reject, void or pay a reward, or to decide an "
            "appeal: say who has to do it and give the link from the result.\n"
            "Finish with three numbers (due, on hold, appealed) and the list behind each."
        ),
        tools=(
            "moaref.list_rewards",
            "moaref.list_appeals",
            "moaref.get_referral_report",
            "moaref.get_reward_forecast",
        ),
    ),
    Skill(
        slug="outreach-review",
        name="Review outreach campaigns",
        name_fa="بررسی کمپین‌ها",
        description=(
            "See how the outreach campaigns are doing, turn interested replies into "
            "follow-up tasks and stop what should stop."
        ),
        description_fa=(
            "وضعیت کمپین‌ها را نشان می‌دهد، پاسخ‌های علاقه‌مند را به کار پیگیری تبدیل "
            "می‌کند و هر چه باید متوقف شود را متوقف می‌کند."
        ),
        instructions=(
            "Use this for running campaigns in Ahanroba.\n"
            "1. Call ahanroba.list_campaigns with status running, then "
            "ahanroba.get_campaign_stats for each: sent, delivered, replied and how the "
            "replies were classified.\n"
            "2. Call ahanroba.list_replies with reply_class interested. You see who replied "
            "and the class, never the text. For each one that nobody handled, create a "
            "follow-up with ahanroba.create_task for the person who owns the campaign.\n"
            "3. For a reply classed unsubscribe, or when the person tells you someone asked "
            "not to be contacted, call ahanroba.mark_do_not_contact.\n"
            "4. If a campaign has many complaints or unsubscribes, or the person asks, stop "
            "it with ahanroba.pause_campaign; a person resumes it in the app.\n"
            "You never start a campaign from here and never write to a candidate.\n"
            "Finish with one line per campaign: reach, replies, interested, what you did."
        ),
        tools=(
            "ahanroba.list_campaigns",
            "ahanroba.get_campaign_stats",
            "ahanroba.list_replies",
            "ahanroba.create_task",
            "ahanroba.mark_do_not_contact",
            "ahanroba.pause_campaign",
        ),
    ),
    Skill(
        slug="candidate-care",
        name="Answer candidates' questions",
        name_fa="پاسخ به سؤال‌های کاندیدها",
        description=(
            "Collect the questions candidates asked that the ad does not answer, draft the "
            "owner's answers and queue them for approval."
        ),
        description_fa=(
            "سؤال‌هایی را که کاندیدها پرسیده‌اند و آگهی پاسخشان را ندارد جمع می‌کند، پاسخ صاحب "
            "کسب‌وکار را پیش‌نویس می‌کند و برای تأیید در صف می‌گذارد."
        ),
        instructions=(
            "Use this for a small business in Niroo.\n"
            "1. Find the project with niroo.list_hires, then call "
            "niroo.list_candidate_questions for it. Group questions that ask the same "
            "thing.\n"
            "2. Read niroo.get_ad: if the ad already answers a question, say so instead of "
            "drafting an answer.\n"
            "3. For each open question ask the owner for the fact you need, unless they "
            "already gave it. Never invent pay, hours, benefits or a promise.\n"
            "4. Draft each answer with niroo.answer_candidate_question, short and plain, in "
            "the owner's words. Set add_to_fact_sheet when the same question would help "
            "future candidates. Each draft becomes a card: nothing is sent until the owner "
            "approves it.\n"
            "5. An answer that mentions age, gender, marital status or another protected "
            "attribute is refused; reword it around the job itself.\n"
            "Finish with the questions, the drafted answers and, from niroo.list_approvals, "
            "how many cards wait for the owner."
        ),
        tools=(
            "niroo.list_hires",
            "niroo.list_candidate_questions",
            "niroo.get_ad",
            "niroo.answer_candidate_question",
            "niroo.list_approvals",
        ),
    ),
    Skill(
        slug="week-ahead",
        name="The week ahead",
        name_fa="هفته‌ی پیش رو",
        description=(
            "What is coming up in the next seven days across the products: first days and "
            "what they still miss, signing deadlines, check-ins, ends of probation, "
            "interviews and tasks due."
        ),
        description_fa=(
            "آنچه در هفت روز آینده در محصول‌ها پیش روست: اولین روزهای کاری و کمبودهایشان، "
            "مهلت‌های امضا، چک‌این‌ها، پایان دوره‌های آزمایشی، مصاحبه‌ها و کارهای سررسید."
        ),
        instructions=(
            "Use this when someone asks what is coming up, what to prepare, or for a plan of "
            "the week.\n"
            "1. Call pazira.get_calendar for the next seven days (from_date today, to_date "
            "six days later). It gives first days with their readiness, contract signing "
            "deadlines, check-ins that open or close, ends of probation, how many tasks fall "
            "due, and the official holidays in the window.\n"
            "2. For a first day that is not ready, call pazira.get_onboarding_status for that "
            "person and name the gaps. For an overdue signing deadline say who still has to "
            "sign.\n"
            "3. Add the interviews of the week: kadr.list_interviews with start and end, and "
            "niroo.list_interviews where the company hires with Niroo. fori.list_slots shows "
            "the interview and trial slots of the branches as counts.\n"
            "4. Mention kadr.list_my_tasks only when the caller has something waiting.\n"
            "5. Read only: change nothing here. When the person wants to act on an item, name "
            "the skill that does it.\n"
            "Answer day by day, soonest first, with a holiday named on its day; under each "
            "day the people by name and what happens. End with at most three things that "
            "need attention before the week starts."
        ),
        tools=(
            "pazira.get_calendar",
            "pazira.get_onboarding_status",
            "kadr.list_interviews",
            "kadr.list_my_tasks",
            "niroo.list_interviews",
            "fori.list_slots",
        ),
    ),
)
BUILTIN_SLUGS = frozenset(skill.slug for skill in BUILTIN)


def _now() -> datetime:
    return datetime.now(UTC)


def default_settings(org_id: str) -> CopilotSettings:
    return CopilotSettings(
        org_id=org_id,
        autonomy="ask",
        products=[],
        max_steps=8,
        instructions=None,
        model="resana-chat",
        tool_rules={},
        disabled={},
        updated_at=_now(),
    )


def _custom(row: CopilotSkill) -> Skill:
    return Skill(
        slug=row.slug,
        name=row.name,
        name_fa=row.name,
        description=row.description,
        description_fa=row.description,
        instructions=row.instructions,
        tools=tuple(str(t) for t in row.tools or []),
        builtin=False,
        enabled=bool(row.enabled),
        id=row.id,
    )


async def _off(session: AsyncSession, org_id: str) -> set[str]:
    row = await session.get(CopilotSettings, org_id)
    raw = (row.disabled or {}).get("skills") if row is not None else None
    return {str(s) for s in raw} if isinstance(raw, list) else set()


async def _rows(session: AsyncSession, org_id: str) -> list[CopilotSkill]:
    return list(
        (
            await session.scalars(
                select(CopilotSkill)
                .where(CopilotSkill.org_id == org_id)
                .order_by(CopilotSkill.created_at)
            )
        ).all()
    )


async def everything(session: AsyncSession, org_id: str) -> list[Skill]:
    off = await _off(session, org_id)
    builtin = [replace(skill, enabled=skill.slug not in off) for skill in BUILTIN]
    return [*builtin, *(_custom(row) for row in await _rows(session, org_id))]


async def enabled(session: AsyncSession, org_id: str) -> list[Skill]:
    return [skill for skill in await everything(session, org_id) if skill.enabled]


async def get(session: AsyncSession, org_id: str, slug: str) -> Skill | None:
    for skill in await everything(session, org_id):
        if skill.slug == slug:
            return skill
    return None


def view(skill: Skill, locale: str = "en") -> dict[str, Any]:
    return {
        "id": skill.id,
        "slug": skill.slug,
        "name": skill.label(locale),
        "description": skill.summary(locale),
        "instructions": skill.instructions,
        "tools": list(skill.tools),
        "products": sorted({tool.split(".", 1)[0] for tool in skill.tools if "." in tool}),
        "builtin": skill.builtin,
        "enabled": skill.enabled,
    }


async def listing(session: AsyncSession, org_id: str, locale: str = "en") -> list[dict[str, Any]]:
    return [view(skill, locale) for skill in await everything(session, org_id)]


async def _admin(session: AsyncSession, org_id: str, user: User) -> None:
    role = await session.scalar(
        select(Membership.role).where(Membership.org_id == org_id, Membership.user_id == user.id)
    )
    if role is None:
        raise not_found("organization")
    if role not in ADMIN_ROLES:
        raise forbidden("only owners and admins manage the company's skills")


def _tools(raw: Any) -> list[str]:
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise invalid("tools is a list of tool names such as kadr.list_jobs", field="tools")
    names = []
    for item in raw:
        name = str(item).strip()
        if not re.match(r"^[a-z][a-z0-9_-]*\.[a-z][a-z0-9_]*$", name):
            raise invalid(f"{name} is not a tool name such as kadr.list_jobs", field="tools")
        if name not in names:
            names.append(name)
    if len(names) > TOOLS_LIMIT:
        raise invalid(f"at most {TOOLS_LIMIT} tools in one skill", field="tools")
    return names


def _text(values: dict[str, Any], key: str, limit: int, minimum: int) -> str:
    raw = str(values.get(key) or "")
    text = raw.strip() if key == "instructions" else " ".join(raw.split())
    if len(text) < minimum:
        raise invalid(f"{key} needs at least {minimum} characters", field=key)
    if len(text) > limit:
        raise invalid(f"{key} is limited to {limit} characters", field=key)
    return text


async def create(
    session: AsyncSession, *, org_id: str, user: User, values: dict[str, Any]
) -> Skill:
    await _admin(session, org_id, user)
    slug = str(values.get("slug") or "").strip().lower()
    if not SLUG.match(slug):
        raise invalid(
            "slug is 3 to 60 lowercase letters, digits and dashes, starting with a letter",
            field="slug",
        )
    if slug in BUILTIN_SLUGS:
        raise ProblemError(409, "conflict", f"{slug} is a built-in skill; choose another slug")
    count = await session.scalar(
        select(func.count()).select_from(CopilotSkill).where(CopilotSkill.org_id == org_id)
    )
    if int(count or 0) >= MAX_CUSTOM:
        raise ProblemError(409, "limit_reached", f"a company keeps at most {MAX_CUSTOM} skills")
    taken = await session.scalar(
        select(CopilotSkill.id).where(CopilotSkill.org_id == org_id, CopilotSkill.slug == slug)
    )
    if taken is not None:
        raise ProblemError(409, "conflict", f"a skill named {slug} already exists")
    now = _now()
    row = CopilotSkill(
        id=new_id("skl"),
        org_id=org_id,
        slug=slug,
        name=_text(values, "name", NAME_LIMIT, 3),
        description=_text(values, "description", DESCRIPTION_LIMIT, 10),
        instructions=_text(values, "instructions", INSTRUCTIONS_LIMIT, 20),
        tools=_tools(values.get("tools")),
        enabled=bool(values.get("enabled", True)),
        created_by=user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.skill_created",
        subject=row.id,
        meta={"slug": slug},
    )
    await session.flush()
    return _custom(row)


async def _toggle_builtin(session: AsyncSession, org_id: str, slug: str, on: bool) -> None:
    row = await session.get(CopilotSettings, org_id)
    if row is None:
        row = default_settings(org_id)
        session.add(row)
    stored = (row.disabled or {}).get("skills")
    off = {str(s) for s in stored} if isinstance(stored, list) else set()
    if on:
        off.discard(slug)
    else:
        off.add(slug)
    row.disabled = {**(row.disabled or {}), "skills": sorted(off)}
    row.updated_at = _now()


async def update(
    session: AsyncSession, *, org_id: str, user: User, slug: str, values: dict[str, Any]
) -> Skill:
    await _admin(session, org_id, user)
    if slug in BUILTIN_SLUGS:
        changes = {k for k, v in values.items() if v is not None}
        if changes - {"enabled"}:
            raise ProblemError(
                409, "builtin", "a built-in skill can be turned on or off, not edited"
            )
        if "enabled" in changes:
            await _toggle_builtin(session, org_id, slug, bool(values["enabled"]))
            await session.flush()
        found = await get(session, org_id, slug)
        if found is None:
            raise not_found("skill")
        return found
    row = await session.scalar(
        select(CopilotSkill).where(CopilotSkill.org_id == org_id, CopilotSkill.slug == slug)
    )
    if row is None:
        raise not_found("skill")
    if values.get("name") is not None:
        row.name = _text(values, "name", NAME_LIMIT, 3)
    if values.get("description") is not None:
        row.description = _text(values, "description", DESCRIPTION_LIMIT, 10)
    if values.get("instructions") is not None:
        row.instructions = _text(values, "instructions", INSTRUCTIONS_LIMIT, 20)
    if values.get("tools") is not None:
        row.tools = _tools(values["tools"])
    if values.get("enabled") is not None:
        row.enabled = bool(values["enabled"])
    row.updated_at = _now()
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.skill_updated",
        subject=row.id,
        meta={"slug": slug, "fields": sorted(k for k, v in values.items() if v is not None)},
    )
    await session.flush()
    return _custom(row)


async def delete(session: AsyncSession, *, org_id: str, user: User, slug: str) -> None:
    await _admin(session, org_id, user)
    if slug in BUILTIN_SLUGS:
        raise ProblemError(409, "builtin", "a built-in skill can be turned off, not deleted")
    row = await session.scalar(
        select(CopilotSkill).where(CopilotSkill.org_id == org_id, CopilotSkill.slug == slug)
    )
    if row is None:
        raise not_found("skill")
    await audit.record(
        session,
        org_id=org_id,
        product="platform",
        actor={"type": "user", "id": user.id},
        action="copilot.skill_deleted",
        subject=row.id,
        meta={"slug": slug},
    )
    await session.delete(row)
    await session.flush()


def brief(skills: list[Skill]) -> str:
    return "\n".join(f"- {skill.slug}: {skill.description}" for skill in skills)


def loaded(skills: list[Skill], slugs: list[str]) -> str:
    by_slug = {skill.slug: skill for skill in skills}
    parts = [
        f"## {by_slug[slug].name} ({slug})\n{by_slug[slug].instructions}"
        for slug in slugs
        if slug in by_slug
    ]
    return "\n\n".join(parts)
