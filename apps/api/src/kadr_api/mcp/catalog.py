from kadr_api.mcp.actions import Action, register

JOBS_R = "kadr.jobs:read"
JOBS_W = "kadr.jobs:write"
ADS_W = "kadr.publications:write"
APPS_R = "kadr.applications:read"
APPS_W = "kadr.applications:write"
PEOPLE_R = "kadr.candidates:read"
MEET_R = "kadr.interviews:read"
MEET_W = "kadr.interviews:write"
OFFERS_R = "kadr.offers:read"
OFFERS_W = "kadr.offers:write"
REPORTS_R = "kadr.reports:read"

JOB_PAGE = "/jobs/{job_id}"
APP_PAGE = "/applications/{application_id}"
OFFER_PAGE = "/offers/{offer_id}"
PERSON_PAGE = "/candidates/{candidate_id}"

READS = [
    Action(
        "get_job_part",
        {
            "ads": "GET /jobs/{job_id}/publications",
            "application_form": "GET /jobs/{job_id}/application-form",
            "history": "GET /jobs/{job_id}/activity",
            "team": "GET /jobs/{job_id}/team",
        },
        "read",
        JOBS_R,
        "Show one part of a job: the ads and where the job is advertised, the application form "
        "and its questions, the history of changes, or the hiring team.",
        page=JOB_PAGE,
    ),
    Action(
        "get_application_part",
        {
            "messages": "GET /applications/{application_id}/messages",
            "notes": "GET /applications/{application_id}/notes",
            "screening": "GET /applications/{application_id}/screening",
            "votes": "GET /applications/{application_id}/votes",
            "history": "GET /applications/{application_id}/activity",
        },
        "read",
        APPS_R,
        "Show one part of a candidate's application: the messages and replies, the team's notes, "
        "the AI screening with the quoted resume lines, the votes, or the history.",
        page=APP_PAGE,
    ),
    Action(
        "list_company_records",
        {
            "channels": "GET /channels",
            "tags": "GET /tags",
            "message_templates": "GET /message-templates",
            "offer_templates": "GET /offer-templates",
            "interview_kits": "GET /interview-kits",
            "custom_fields": "GET /custom-fields",
            "saved_reports": "GET /saved-reports",
            "saved_views": "GET /saved-views",
            "pipelines": "GET /pipelines",
            "referrals": "GET /referrals",
            "imports": "GET /imports",
            "settings": "GET /settings",
            "holidays": "GET /holidays",
        },
        "read",
        JOBS_R,
        "List what the company keeps in Kadr: publishing channels, tags, message templates, offer "
        "templates, interview kits, custom fields, saved reports and views, pipelines with their "
        "stages, referrals, resume imports, hiring settings and holidays. Gives the ids that the "
        "tools for saving, changing and deleting need. For imports only, q filters job titles, "
        "file_type selects csv or zip, and status selects active, complete or attention. "
        "Use next_cursor to request the next page. Import file names stay in the recruiter app.",
        choice="kind",
        query=("q", "file_type", "status"),
        page_choice="imports",
    ),
    Action(
        "list_approvals",
        "GET /approvals",
        "read",
        APPS_R,
        "List what waits for this person's approval or decision: jobs, offers, and drafts that an "
        "assistant prepared.",
        page="/approvals",
    ),
    Action(
        "list_review_requests",
        "GET /review-requests",
        "read",
        APPS_R,
        "List rejected candidates who asked for a review by a person, with the due date.",
        page="/approvals",
        query=("status",),
    ),
    Action(
        "compare_candidates",
        "GET /jobs/{job_id}/compare",
        "read",
        APPS_R,
        "Compare candidates of one job side by side on the job's criteria. ids is a list of "
        "application ids separated by commas.",
        page="/jobs/{job_id}/compare",
        query=("ids",),
    ),
    Action(
        "search_applications",
        "GET /applications",
        "read",
        APPS_R,
        "Search applications in every job by name, stage, band, source, tag or owner, or find the "
        "ones that wait for review or had no activity for some days.",
        page="/applications",
        query=(
            "q",
            "stage_category",
            "band",
            "source",
            "tag",
            "owner_id",
            "needs_review",
            "stale_days",
            "status",
        ),
    ),
    Action(
        "search_candidates",
        "GET /candidates",
        "read",
        PEOPLE_R,
        "Search the company's candidates and talent pool by name, skill, tag or city.",
        page="/candidates",
        query=("q", "tag", "city"),
    ),
    Action(
        "get_candidate",
        "GET /candidates/{candidate_id}",
        "read",
        PEOPLE_R,
        "Show one candidate: profile, tags and every application to this company. Contact details "
        "are left out.",
        page=PERSON_PAGE,
    ),
    Action(
        "list_duplicate_candidates",
        "GET /duplicates",
        "read",
        PEOPLE_R,
        "List candidates that look like the same person twice, with what matches.",
        page="/duplicates",
    ),
    Action(
        "get_offer",
        "GET /offers/{offer_id}",
        "read",
        OFFERS_R,
        "Show one job offer: salary, start date, approval steps, status and the answer.",
        page=OFFER_PAGE,
    ),
    Action(
        "check_offer_pay",
        "GET /applications/{application_id}/pay-check",
        "read",
        OFFERS_R,
        "Compare a monthly salary with what the company offered before for similar jobs. "
        "amount_toman is in whole toman (25 million toman is 25000000).",
        page=APP_PAGE,
        query=("amount",),
        pay={"amount": "amount_toman"},
    ),
    Action(
        "get_interview",
        "GET /interviews/{interview_id}",
        "read",
        MEET_R,
        "Show one interview: time, interviewers, meeting link, status and the scorecard questions.",
        page="/interviews/{interview_id}",
    ),
    Action(
        "get_fairness_report",
        "GET /reports/fairness",
        "read",
        REPORTS_R,
        "Show the fairness report: how groups that chose to identify themselves move through the "
        "stages. Small groups are left out.",
        page="/reports",
        query=("job_id", "start", "end"),
    ),
    Action(
        "get_careers_site",
        {
            "draft": "GET /careers-site",
            "versions": "GET /careers-site/versions",
        },
        "read",
        JOBS_R,
        "Show the company's careers site: its draft texts, or the versions published before.",
        page="/careers-builder",
    ),
    Action(
        "preview_message",
        "POST /messages/preview",
        "read",
        APPS_R,
        "Show how an email or SMS to a candidate will read, with the names filled in. Nothing is "
        "sent.",
    ),
]

WRITES = [
    Action(
        "write_job_ad",
        "POST /jobs/{job_id}/ai-draft",
        "write",
        JOBS_W,
        "Write or rewrite the ad text of a draft job with AI from a few notes, and suggest "
        "criteria and knockout questions. Nothing is saved: save the text and the criteria with "
        "update_job; the questions are added on the page.",
        page="/jobs/{job_id}/edit",
    ),
    Action(
        "prepare_job_draft",
        "POST /jobs/{job_id}/prepare",
        "write",
        JOBS_W,
        "Start writing the ad text and the suggested criteria of a draft job again in the "
        "background, from the first notes or from raw_text. Use it when get_job says that the "
        "draft failed. Text and criteria that a person has changed stay as they are.",
        page="/jobs/{job_id}/edit",
        undo="change the text and the criteria with update_job",
    ),
    Action(
        "check_job_wording",
        "POST /jobs/{job_id}/inclusive-check",
        "write",
        JOBS_W,
        "Check a job ad for words that exclude people, such as age or gender, with a better "
        "wording for each.",
        page="/jobs/{job_id}/edit",
    ),
    Action(
        "confirm_job_criteria",
        "POST /jobs/{job_id}/criteria/confirm",
        "write",
        JOBS_W,
        "Confirm the criteria of a job, so that screening uses them. Do this only when the person "
        "has read the criteria and agrees.",
        page="/jobs/{job_id}/edit",
        undo="change the criteria with update_job; they then need a new confirmation",
    ),
    Action(
        "submit_job",
        "POST /jobs/{job_id}/submit",
        "outward",
        JOBS_W,
        "Send a draft job for approval, or open it when the company needs no approval. The "
        "approvers get a notice.",
        page=JOB_PAGE,
        undo="pause_job or close_job",
    ),
    Action(
        "reopen_job",
        "POST /jobs/{job_id}/reopen",
        "outward",
        JOBS_W,
        "Reopen a closed or filled job, with a new number of people to hire if needed.",
        page=JOB_PAGE,
        undo="close_job",
    ),
    Action(
        "archive_job",
        "POST /jobs/{job_id}/archive",
        "write",
        JOBS_W,
        "Archive a closed job, so that it leaves the lists. Its applications stay.",
        page=JOB_PAGE,
        undo="reopen_job",
    ),
    Action(
        "set_application_form",
        "PUT /jobs/{job_id}/application-form",
        "write",
        JOBS_W,
        "Change the application form of a job: which fields are asked or required, and the "
        "questions. Send the whole form; read it first with get_job_part.",
        page="/jobs/{job_id}/form",
        undo="send the form that get_job_part returned before",
    ),
    Action(
        "rescreen_job",
        "POST /jobs/{job_id}/rescreen",
        "outward",
        JOBS_W,
        "Screen the applications of a job again after its criteria changed. With dry_run=true it "
        "only counts them; with dry_run=false it uses the month's AI screenings.",
        page="/jobs/{job_id}/review",
    ),
    Action(
        "get_job_mail_address",
        "POST /jobs/{job_id}/inbound-address",
        "write",
        JOBS_W,
        "Give the job's own email address. A resume that is sent or forwarded to it becomes an "
        "application.",
        page=JOB_PAGE,
        reveals=("address",),
    ),
    Action(
        "save_job_template",
        "POST /job-templates",
        "write",
        JOBS_W,
        "Save a job template, or change one by giving template_id: ad text, criteria, questions, "
        "pipeline and team.",
        page="/settings/templates",
        update="PATCH /job-templates/{template_id}",
        current="/job-templates",
    ),
    Action(
        "change_job_ad",
        {
            "retry": "POST /publications/{publication_id}/retry",
            "sync": "POST /publications/{publication_id}/sync",
            "remove": "DELETE /publications/{publication_id}",
        },
        "outward",
        ADS_W,
        "Do something with one published job ad: try a failed one again, fetch its new "
        "applicants, or take the ad down from its channel.",
        choice="do",
        undo="publish_job puts a removed ad back",
    ),
    Action(
        "update_job_ad",
        "PATCH /publications/{publication_id}",
        "outward",
        ADS_W,
        "Change the text, the time, the end date or the cost of one job ad in a channel.",
        undo="send the old text again",
        pay={"cost_amount": "cost_toman"},
        pay_kind="ad",
    ),
    Action(
        "mark_job_ad_posted",
        "POST /publications/{publication_id}/mark-posted",
        "write",
        ADS_W,
        "Record that a person posted a job ad by hand on a site, with its address.",
    ),
    Action(
        "update_application",
        "PATCH /applications/{application_id}",
        "write",
        APPS_W,
        "Change the tags, the responsible person or the source of an application.",
        page=APP_PAGE,
        undo="send the old values again",
    ),
    Action(
        "undo_candidate_change",
        {
            "move": "POST /applications/{application_id}/undo",
            "rejection": "POST /applications/{application_id}/reject/cancel",
        },
        "write",
        APPS_W,
        "Undo the last stage move of a candidate, or cancel a rejection whose message was not "
        "sent yet.",
        choice="what",
        page=APP_PAGE,
    ),
    Action(
        "reopen_application",
        "POST /applications/{application_id}/reopen",
        "outward",
        APPS_W,
        "Bring a rejected or withdrawn candidate back into the pipeline, with a message if one is "
        "given.",
        page=APP_PAGE,
        undo="reject_candidate",
        tells=True,
    ),
    Action(
        "follow_application",
        {
            "follow": "POST /applications/{application_id}/follow",
            "stop": "DELETE /applications/{application_id}/follow",
        },
        "write",
        APPS_R,
        "Follow an application to get its notices, or stop following it.",
        choice="do",
        page=APP_PAGE,
        undo="call it again with the other choice",
    ),
    Action(
        "update_many_applications",
        "POST /applications/bulk",
        "outward",
        APPS_W,
        "Do one thing to many applications at once: move them (params {to_stage_id}), tag them "
        "({add, remove}), assign them ({owner_id}) or write to them ({body, subject, channels}). "
        "Rejecting many people is done by a person in Kadr.",
        page="/applications",
        tells=True,
    ),
    Action(
        "decide_screening",
        "POST /applications/{application_id}/screening/review",
        "outward",
        APPS_W,
        "Accept or override the AI screening of a candidate. An override needs the new band and a "
        "reason.",
        page=APP_PAGE,
        undo="call it again with the other decision",
    ),
    Action(
        "rerun_screening",
        "POST /applications/{application_id}/screening/rerun",
        "outward",
        APPS_W,
        "Run the AI screening of one candidate again. It uses one of the month's screenings.",
        page=APP_PAGE,
    ),
    Action(
        "assign_review_request",
        "POST /review-requests/{request_id}/assign",
        "write",
        APPS_W,
        "Give a candidate's request for a human review to a teammate who did not decide before.",
        page="/approvals",
        undo="assign it to someone else",
    ),
    Action(
        "edit_note",
        "PATCH /notes/{note_id}",
        "write",
        APPS_W,
        "Change the text of a note that this person wrote.",
        undo="send the old text again",
    ),
    Action(
        "create_tag",
        "POST /tags",
        "write",
        APPS_W,
        "Create a tag that can be put on the company's applications.",
    ),
    Action(
        "draft_message",
        "POST /applications/{application_id}/messages/draft",
        "write",
        APPS_W,
        "Write a message or a reply to a candidate with AI. Nothing is sent; send it with "
        "send_message.",
        page=APP_PAGE,
    ),
    Action(
        "send_message",
        "POST /applications/{application_id}/messages",
        "outward",
        APPS_W,
        "Send an email or SMS to a candidate about their application.",
        page=APP_PAGE,
        undo="cancel_message, while it is still waiting to be sent",
        tells=True,
    ),
    Action(
        "cancel_message",
        "DELETE /messages/{message_id}",
        "write",
        APPS_W,
        "Cancel a message to a candidate that is still waiting to be sent.",
        undo="send_message",
    ),
    Action(
        "save_message_template",
        "POST /message-templates",
        "write",
        APPS_W,
        "Save an email or SMS template for candidates, or change one by giving template_id.",
        page="/settings/templates",
        update="PATCH /message-templates/{template_id}",
        current="/message-templates",
    ),
    Action(
        "update_interview",
        "PATCH /interviews/{interview_id}",
        "outward",
        MEET_W,
        "Change the interviewers, the place or the meeting link of an interview. The people "
        "concerned get a notice.",
        page="/interviews",
        undo="send the old values again",
        tells=True,
    ),
    Action(
        "follow_up_interview",
        {
            "remind": "POST /interviews/{interview_id}/remind",
            "no_show": "POST /interviews/{interview_id}/no-show",
        },
        "outward",
        MEET_W,
        "Send the candidate a reminder about an interview, or record that the candidate did not "
        "come (no_show).",
        choice="do",
        page="/interviews",
        tells=True,
    ),
    Action(
        "save_interview_kit",
        "POST /interview-kits",
        "write",
        MEET_W,
        "Save the interview kit of a stage: length, questions and what to score. Give kit_id to "
        "change one.",
        update="PATCH /interview-kits/{kit_id}",
        current="/interview-kits",
    ),
    Action(
        "update_offer",
        "PATCH /offers/{offer_id}",
        "write",
        OFFERS_W,
        "Change the salary, start date, benefits or other terms of an offer that was not sent. An "
        "approved offer then needs approval again. salary_toman is per month in whole toman "
        "(25 million toman is 25000000); the answer repeats it in words.",
        page=OFFER_PAGE,
        undo="send the old values again",
        pay={"salary": "salary_toman"},
    ),
    Action(
        "save_offer_template",
        "POST /offer-templates",
        "write",
        OFFERS_W,
        "Save a letter template for job offers, or change one by giving template_id.",
        page="/settings/templates",
        update="PATCH /offer-templates/{template_id}",
        current="/offer-templates",
    ),
    Action(
        "write_automation",
        "POST /automation-rules/write",
        "write",
        JOBS_W,
        "Turn one sentence into an automation rule. Returns the rule without saving it; save it "
        "with create_automation.",
        page="/settings/automation",
    ),
    Action(
        "write_custom_fields",
        "POST /custom-fields/write",
        "write",
        JOBS_W,
        "Turn one sentence into custom fields for applications. Returns them without saving; save "
        "each with save_custom_field.",
        page="/settings/fields",
    ),
    Action(
        "save_custom_field",
        "POST /custom-fields",
        "write",
        JOBS_W,
        "Add a custom field to applications, or change one by giving field_id. active=false hides "
        "it.",
        page="/settings/fields",
        update="PATCH /custom-fields/{field_id}",
        current="/custom-fields",
        undo="save it again with active=false",
    ),
    Action(
        "set_application_field",
        "PUT /applications/{application_id}/fields/{field_id}",
        "write",
        APPS_W,
        "Write the value of one custom field of an application.",
        page=APP_PAGE,
        undo="write the old value again",
    ),
    Action(
        "read_application_fields",
        "POST /applications/{application_id}/fields/read",
        "write",
        APPS_W,
        "Read the custom fields of an application from the resume with AI. Each value waits for a "
        "person's yes.",
        page=APP_PAGE,
    ),
    Action(
        "write_report",
        "POST /report-builder/write",
        "read",
        REPORTS_R,
        "Turn a question about hiring into a report. Returns the report settings; run them with "
        "run_report or keep them with save_report.",
        page="/reports/builder",
    ),
    Action(
        "save_report",
        "POST /saved-reports",
        "write",
        REPORTS_R,
        "Save a hiring report, or change one by giving report_id. shared=true shows it to the "
        "team.",
        page="/reports/builder",
        update="PUT /saved-reports/{report_id}",
        current="/saved-reports",
    ),
    Action(
        "hide_next_step",
        "POST /me/next-steps/hide",
        "write",
        APPS_R,
        "Hide one suggestion of get_next_steps from this person's list.",
    ),
    Action(
        "dismiss_earlier_applicant",
        "POST /jobs/{job_id}/earlier-applicants/{row_id}/dismiss",
        "write",
        APPS_W,
        "Take an earlier applicant off the suggestions for a job.",
        page="/jobs/{job_id}/earlier",
    ),
    Action(
        "update_careers_site",
        "PUT /careers-site",
        "write",
        JOBS_W,
        "Change the draft of the careers site: headline, introduction, benefits, team, questions "
        "and colors. Visitors see it after publish_careers_site.",
        page="/careers-builder",
    ),
    Action(
        "publish_careers_site",
        {
            "publish": "POST /careers-site/publish",
            "restore": "POST /careers-site/versions/{version}/rollback",
        },
        "outward",
        JOBS_W,
        "Publish the draft of the careers site, or restore a version published before.",
        choice="do",
        page="/careers-builder",
        undo="restore the version before",
    ),
    Action(
        "create_referral_link",
        "POST /jobs/{job_id}/referral-links",
        "write",
        JOBS_W,
        "Create a referral link of a job for a teammate, so that people they send are counted for "
        "them.",
        page=JOB_PAGE,
        reveals=("url",),
    ),
    Action(
        "add_referral",
        "POST /referrals",
        "write",
        JOBS_W,
        "Add a person whom a teammate recommends for a job, with a phone or an email.",
        page=JOB_PAGE,
    ),
    Action(
        "save_view",
        "POST /saved-views",
        "write",
        APPS_R,
        "Save a set of filters as a view, or change one by giving view_id.",
        update="PATCH /saved-views/{view_id}",
        current="/saved-views",
    ),
    Action(
        "set_my_preferences",
        "PATCH /me/settings",
        "write",
        APPS_R,
        "Change this person's own Kadr preferences: language, calendar, theme, first view and "
        "signature.",
        page="/settings/preferences",
    ),
]

CRITICAL = [
    Action(
        "record_hire",
        "POST /applications/{application_id}/hire",
        "critical",
        APPS_W,
        "Prepare the hire of a candidate who accepted: start date and note.",
        page=APP_PAGE,
        check=APP_PAGE,
    ),
    Action(
        "decide_approval",
        {
            "approve_job": "POST /jobs/{item_id}/approve",
            "return_job": "POST /jobs/{item_id}/request-changes",
            "approve_offer": "POST /offers/{item_id}/approve",
            "return_offer": "POST /offers/{item_id}/request-changes",
        },
        "critical",
        JOBS_R,
        "Prepare the approval of a job or an offer, or its return for changes. item_id is the job "
        "or offer id; values is {comment}.",
        choice="decision",
        page="/approvals",
    ),
    Action(
        "reassign_approval",
        "POST /approvals/{approval_id}/reassign",
        "critical",
        JOBS_R,
        "Prepare the change of an approver who left the company or is away.",
        page="/approvals",
    ),
    Action(
        "withdraw_offer",
        "POST /offers/{offer_id}/withdraw",
        "critical",
        OFFERS_W,
        "Prepare to take back a job offer that was sent to a candidate.",
        page=OFFER_PAGE,
        check=OFFER_PAGE,
    ),
    Action(
        "record_offer_answer",
        "POST /offers/{offer_id}/record-response",
        "critical",
        OFFERS_W,
        "Prepare the record of a candidate's answer to an offer that came by phone or email: "
        "accepted or declined, with the evidence.",
        page=OFFER_PAGE,
        check=OFFER_PAGE,
    ),
    Action(
        "invite_earlier_applicant",
        "POST /jobs/{job_id}/earlier-applicants/{row_id}/invite",
        "critical",
        APPS_W,
        "Prepare an invitation to an earlier applicant to apply for a new job.",
        page="/jobs/{job_id}/earlier",
        check=JOB_PAGE,
    ),
    Action(
        "resolve_review_request",
        "POST /review-requests/{request_id}/resolve",
        "critical",
        APPS_W,
        "Prepare the answer to a candidate's request for a human review: upheld or reopened, with "
        "the explanation.",
        page="/approvals",
    ),
    Action(
        "submit_scorecard",
        "POST /interviews/{interview_id}/scorecards",
        "critical",
        MEET_W,
        "Prepare this interviewer's scorecard: attributes [{name, score, comment}], "
        "recommendation strong_yes, yes, no or strong_no, and notes. Use only what the "
        "interviewer said.",
        page="/interviews/{interview_id}/scorecard",
        check="/interviews/{interview_id}",
        update="PATCH /scorecards/{scorecard_id}",
    ),
    Action(
        "cast_vote",
        "POST /applications/{application_id}/votes",
        "critical",
        APPS_W,
        "Prepare this person's vote on a candidate.",
        page=APP_PAGE,
        check=APP_PAGE,
    ),
    Action(
        "reveal_identity",
        "POST /applications/{application_id}/reveal-identity",
        "critical",
        APPS_W,
        "Prepare the reveal of a candidate's name during anonymous review, with the reason. It is "
        "recorded.",
        page=APP_PAGE,
        check=APP_PAGE,
    ),
    Action(
        "set_hiring_team",
        "PUT /jobs/{job_id}/team",
        "critical",
        JOBS_W,
        "Prepare a new hiring team of a job: members [{user_id, role_in_job}]. It decides who sees "
        "the applicants.",
        page="/jobs/{job_id}/team",
        check=JOB_PAGE,
    ),
    Action(
        "update_candidate",
        "PATCH /candidates/{candidate_id}",
        "critical",
        PEOPLE_R,
        "Prepare a correction of a candidate's record: name, headline, city, tags, links, or one "
        "more phone or email.",
        page=PERSON_PAGE,
        check=PERSON_PAGE,
    ),
    Action(
        "merge_candidates",
        "POST /candidates/{candidate_id}/merge",
        "critical",
        PEOPLE_R,
        "Prepare the merge of two records of the same person into candidate_id.",
        page=PERSON_PAGE,
        check=PERSON_PAGE,
    ),
    Action(
        "change_candidate_record",
        {
            "split_merged": "POST /candidates/{item_id}/unmerge",
            "read_resume_again": "POST /candidates/{item_id}/reparse",
            "export_data": "POST /candidates/{item_id}/data-export",
            "not_a_duplicate": "POST /duplicates/{item_id}/dismiss",
        },
        "critical",
        PEOPLE_R,
        "Prepare another change of a candidate's record: split a merge, read the resume again, "
        "export the person's data, or mark a duplicate suggestion as wrong. item_id is the "
        "candidate id, or the id from list_duplicate_candidates.",
        choice="do",
    ),
    Action(
        "delete_item",
        {
            "job": "DELETE /jobs/{item_id}",
            "candidate": "DELETE /candidates/{item_id}",
            "note": "DELETE /notes/{item_id}",
            "job_template": "DELETE /job-templates/{item_id}",
            "message_template": "DELETE /message-templates/{item_id}",
            "automation": "DELETE /automation-rules/{item_id}",
            "saved_report": "DELETE /saved-reports/{item_id}",
            "saved_view": "DELETE /saved-views/{item_id}",
            "department": "DELETE /departments/{item_id}",
            "location": "DELETE /locations/{item_id}",
            "careers_domain": "DELETE /careers-site/domains/{item_id}",
        },
        "critical",
        JOBS_R,
        "Prepare the deletion of one thing for good: a draft job, a candidate with their data, a "
        "note, a template, an automation, a saved report or view, a department, a location or the "
        "careers domain.",
        choice="kind",
    ),
    Action(
        "update_automation",
        "PATCH /automation-rules/{rule_id}",
        "critical",
        JOBS_W,
        "Prepare a change of an automation rule, or turn it on or off with enabled. Send the whole "
        "rule; list_automations gives it.",
        page="/settings/automation",
    ),
    Action(
        "invite_teammate",
        "POST /members/invitations",
        "critical",
        JOBS_R,
        "Prepare the invitation of a teammate to the company with a role.",
        page="/settings/members",
    ),
    Action(
        "change_settings",
        {
            "hiring": "PATCH /settings",
            "rejection_reasons": "PUT /rejection-reasons",
            "holidays": "PUT /holidays",
            "retention": "PUT /privacy/retention-policy",
            "careers_domain": "POST /careers-site/domains",
            "add_department": "POST /departments",
            "add_location": "POST /locations",
            "add_pipeline": "POST /pipelines",
            "department": "PATCH /departments/{item_id}",
            "location": "PATCH /locations/{item_id}",
            "pipeline": "PUT /pipelines/{item_id}",
        },
        "critical",
        JOBS_R,
        "Prepare a change of the company's settings: hiring rules, approvers, rejection reasons, "
        "holidays, data retention, careers domain, departments, locations or the pipeline and its "
        "stages. values holds the new values, as list_company_records or get_org_structure shows "
        "them.",
        choice="section",
    ),
    Action(
        "export_applications",
        "POST /exports",
        "critical",
        APPS_R,
        "Prepare a CSV file of applications for download.",
        page="/reports",
    ),
]

ACTIONS = {a.name: a for a in (*READS, *WRITES, *CRITICAL)}

for _action in ACTIONS.values():
    register(_action)
