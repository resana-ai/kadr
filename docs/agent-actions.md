# What an assistant can do in Kadr

Written by `python scripts/agent_actions.py` from the registry in `apps/api/src/kadr_api/mcp`. A test compares it with the API's routes, so a new action needs a tool or a reason.

Classes: `read` looks. `write` changes something inside the company and can be undone. `outward` reaches another person, publishes, spends or advances a candidate, and Resana asks first. `critical` changes nothing: the assistant prepares it, and the person confirms it on the page it returns.

Tools: 130.

## Tools

| Tool | Class | What it does |
| --- | --- | --- |
| `add_note` | write | Add a note to an application (labelled as written by an agent). |
| `add_referral` | write | Add a person whom a teammate recommends for a job, with a phone or an email. |
| `archive_job` | write | Archive a closed job, so that it leaves the lists. |
| `assign_review_request` | write | Give a candidate's request for a human review to a teammate who did not decide before. |
| `cancel_interview` | outward | Cancel an interview that is proposed or scheduled (outward: the candidate gets an email and the interviewers a notice). |
| `cancel_message` | write | Cancel a message to a candidate that is still waiting to be sent. |
| `cast_vote` | critical | Prepare this person's vote on a candidate. |
| `change_candidate_record` | critical | Prepare another change of a candidate's record: split a merge, read the resume again, export the person's data, or mark a duplicate suggestion as wrong. |
| `change_job_ad` | outward | Do something with one published job ad: try a failed one again, fetch its new applicants, or take the ad down from its channel. |
| `change_settings` | critical | Prepare a change of the company's settings: hiring rules, approvers, rejection reasons, holidays, data retention, careers domain, departments, locations or the pipeline and its stages. |
| `check_job_wording` | write | Check a job ad for words that exclude people, such as age or gender, with a better wording for each. |
| `check_offer_pay` | read | Compare a monthly salary with what the company offered before for similar jobs. |
| `close_job` | outward | Close a job (outward): every ad comes down in every channel. |
| `compare_candidates` | read | Compare candidates of one job side by side on the job's criteria. |
| `confirm_job_criteria` | write | Confirm the criteria of a job, so that screening uses them. |
| `create_automation` | write | Save an automation rule, switched off. |
| `create_job` | write | Create a draft job (never publishes). |
| `create_referral_link` | write | Create a referral link of a job for a teammate, so that people they send are counted for them. |
| `create_tag` | write | Create a tag that can be put on the company's applications. |
| `decide_approval` | critical | Prepare the approval of a job or an offer, or its return for changes. |
| `decide_screening` | outward | Accept or override the AI screening of a candidate. |
| `delete_item` | critical | Prepare the deletion of one thing for good: a draft job, a candidate with their data, a note, a template, an automation, a saved report or view, a department, a location or the careers domain. |
| `dismiss_earlier_applicant` | write | Take an earlier applicant off the suggestions for a job. |
| `draft_message` | write | Write a message or a reply to a candidate with AI. |
| `draft_offer` | write | Draft an offer for an application that is in an offer stage. |
| `duplicate_job` | write | Copy a job into a new draft with the same ad text, criteria, pipeline and hiring team. |
| `edit_note` | write | Change the text of a note that this person wrote. |
| `export_applications` | critical | Prepare a CSV file of applications for download. |
| `find_earlier_applicants` | write | People who applied to the company before, agreed to hear about new openings, and whose resume has lines that speak to this job's confirmed criteria. |
| `find_interview_slots` | read | Times when every listed interviewer is free, from their calendars and the interviews already booked, inside working hours and outside holidays. |
| `follow_application` | write | Follow an application to get its notices, or stop following it. |
| `follow_up_interview` | outward | Send the candidate a reminder about an interview, or record that the candidate did not come (no_show). |
| `get_application` | read | One application: stage, screening with evidence, scorecard summary and a short timeline. |
| `get_application_fields` | read | The company's own fields for one application with their values, where each came from (a person or the resume, with the quoted line) and which still wait for a person. |
| `get_application_part` | read | Show one part of a candidate's application: the messages and replies, the team's notes, the AI screening with the quoted resume lines, the votes, or the history. |
| `get_candidate` | read | Show one candidate: profile, tags and every application to this company. |
| `get_careers_site` | read | Show the company's careers site: its draft texts, or the versions published before. |
| `get_debrief` | read | The debrief of one application after its interviews: each interviewer's recommendation, the ratings per attribute, the team's votes and a short summary that cites the scorecards it rests on. |
| `get_fairness_report` | read | Show the fairness report: how groups that chose to identify themselves move through the stages. |
| `get_interview` | read | Show one interview: time, interviewers, meeting link, status and the scorecard questions. |
| `get_job` | read | One job in full: the ad text, the screening criteria, the pipeline stages with their ids (move_candidate needs a stage id), the hiring team with user ids (schedule_interview needs interviewer ids) and where the ad is published. |
| `get_job_mail_address` | write | Give the job's own email address. |
| `get_job_part` | read | Show one part of a job: the ads and where the job is advertised, the application form and its questions, the history of changes, or the hiring team. |
| `get_jobs_overview` | read | A table of the caller's jobs over a period: applications, how many wait for review, how many reached interview, offer and hire, the median hours to a first review and the days each job has been open. |
| `get_next_steps` | read | Up to four things the person the agent works for could do next, found by fixed rules in their own jobs: each has its kind, the job, the person, the date or count behind it and the page that does it. |
| `get_offer` | read | Show one job offer: salary, start date, approval steps, status and the answer. |
| `get_offer_report` | read | How offers end: sent, accepted, the acceptance rate, the median hours to an answer and the reasons people gave for declining. |
| `get_org_structure` | read | The departments and office locations a job can belong to, with the ids create_job and list_jobs take. |
| `get_pipeline_report` | read | Funnel, stage durations and channel yield; aggregate only, no personal or fairness data. |
| `get_source_report` | read | Where applicants come from: per channel the clicks, views, applications, interviews, hires, declared cost and cost per hire. |
| `get_team_activity` | read | How the hiring team keeps up: interviews held, scorecards submitted against those expected, the share submitted within a day and the no-show rate. |
| `hide_next_step` | write | Hide one suggestion of get_next_steps from this person's list. |
| `import_applicants` | write | Bring the applicants a job board shows for one of the company's ads into that job (write). |
| `import_candidate` | write | Add a person found on a profile page (LinkedIn, GitHub, a portfolio) to Kadr (write). |
| `invite_earlier_applicant` | critical | Prepare an invitation to an earlier applicant to apply for a new job. |
| `invite_teammate` | critical | Prepare the invitation of a teammate to the company with a role. |
| `list_approvals` | read | List what waits for this person's approval or decision: jobs, offers, and drafts that an assistant prepared. |
| `list_automations` | read | The automation rules of the company, or of one job together with the company-wide ones: when each runs, on which conditions, what it does and how often it has run. |
| `list_candidates` | read | Applications of a job with stage and screening summary; no contact details. |
| `list_company_records` | read | List what the company keeps in Kadr: publishing channels, tags, message templates, offer templates, interview kits, custom fields, saved reports and views, pipelines with their stages, referrals, resume imports, hiring settings and holidays. |
| `list_duplicate_candidates` | read | List candidates that look like the same person twice, with what matches. |
| `list_interviews` | read | Interviews in the caller's jobs: kind, status (proposed, scheduled, completed, cancelled, no_show), time, interviewers and how many scorecards are in. |
| `list_job_templates` | read | The company's job templates: pass a template id to create_job to start from its ad text, criteria, pipeline and default hiring team. |
| `list_jobs` | read | List visible jobs and channel stats. |
| `list_members` | read | The people of the company in Kadr with their user ids and roles (owner, admin, recruiter, hiring_manager, interviewer, viewer). |
| `list_my_tasks` | read | What is waiting for the person the agent works for: applications to review, scorecards they still owe, their next interviews, approvals and agent drafts waiting for them, and applications nobody touched for a week. |
| `list_offers` | read | Offers in the caller's jobs with their status (draft, pending_approval, approved, sent, accepted, declined, withdrawn, expired), start date and deadline. |
| `list_open_roles` | read | Open jobs the caller can add people to, most recently changed first: id, title, city, department and headcount. |
| `list_rejection_reasons` | read | The company's rejection reasons. |
| `list_review_queue` | read | Applications waiting for a person's first read, across the caller's jobs or for one job: how long each has waited, the screening band with its evidence, and any rejection proposal an agent queued. |
| `list_review_requests` | read | List rejected candidates who asked for a review by a person, with the due date. |
| `mark_job_ad_posted` | write | Record that a person posted a job ad by hand on a site, with its address. |
| `merge_candidates` | critical | Prepare the merge of two records of the same person into candidate_id. |
| `move_candidate` | write | Move an application to another stage (not rejected/hired). |
| `pause_job` | write | Pause an open job: its ads stop taking applicants in every channel until it is resumed. |
| `prepare_job_draft` | write | Start writing the ad text and the suggested criteria of a draft job again in the background, from the first notes or from raw_text. |
| `preview_message` | read | Show how an email or SMS to a candidate will read, with the names filled in. |
| `propose_rejection` | write | Queue a rejection proposal with reason and evidence for human review. |
| `publish_careers_site` | outward | Publish the draft of the careers site, or restore a version published before. |
| `publish_job` | outward | Publish a job (outward: waits for a person's approval). |
| `read_application_fields` | write | Read the custom fields of an application from the resume with AI. |
| `reassign_approval` | critical | Prepare the change of an approver who left the company or is away. |
| `record_hire` | critical | Prepare the hire of a candidate who accepted: start date and note. |
| `record_offer_answer` | critical | Prepare the record of a candidate's answer to an offer that came by phone or email: accepted or declined, with the evidence. |
| `reject_candidate` | critical | Critical: never executes for an agent. |
| `reopen_application` | outward | Bring a rejected or withdrawn candidate back into the pipeline, with a message if one is given. |
| `reopen_job` | outward | Reopen a closed or filled job, with a new number of people to hire if needed. |
| `rerun_screening` | outward | Run the AI screening of one candidate again. |
| `rescreen_job` | outward | Screen the applications of a job again after its criteria changed. |
| `resolve_review_request` | critical | Prepare the answer to a candidate's request for a human review: upheld or reopened, with the explanation. |
| `resume_job` | outward | Resume a paused job (outward: its ads go live again in the channels a person already approved). |
| `reveal_identity` | critical | Prepare the reveal of a candidate's name during anonymous review, with the reason. |
| `run_report` | read | Count applications the way the caller asks. |
| `save_custom_field` | write | Add a custom field to applications, or change one by giving field_id. |
| `save_interview_kit` | write | Save the interview kit of a stage: length, questions and what to score. |
| `save_job_template` | write | Save a job template, or change one by giving template_id: ad text, criteria, questions, pipeline and team. |
| `save_message_template` | write | Save an email or SMS template for candidates, or change one by giving template_id. |
| `save_offer_template` | write | Save a letter template for job offers, or change one by giving template_id. |
| `save_report` | write | Save a hiring report, or change one by giving report_id. |
| `save_view` | write | Save a set of filters as a view, or change one by giving view_id. |
| `schedule_interview` | outward | Create an interview and send the candidate a link to pick a time (outward). |
| `search_applications` | read | Search applications in every job by name, stage, band, source, tag or owner, or find the ones that wait for review or had no activity for some days. |
| `search_candidates` | read | Search the company's candidates and talent pool by name, skill, tag or city. |
| `search_records` | read | Search jobs visible to this caller. |
| `send_message` | outward | Send an email or SMS to a candidate about their application. |
| `send_offer` | critical | Critical: never executes for an agent. |
| `set_application_field` | write | Write the value of one custom field of an application. |
| `set_application_form` | write | Change the application form of a job: which fields are asked or required, and the questions. |
| `set_hiring_team` | critical | Prepare a new hiring team of a job: members [{user_id, role_in_job}]. |
| `set_my_preferences` | write | Change this person's own Kadr preferences: language, calendar, theme, first view and signature. |
| `submit_job` | outward | Send a draft job for approval, or open it when the company needs no approval. |
| `submit_offer` | write | Send a drafted offer to the company's approvers. |
| `submit_scorecard` | critical | Prepare this interviewer's scorecard: attributes [{name, score, comment}], recommendation strong_yes, yes, no or strong_no, and notes. |
| `transfer_application` | write | Move an application to another job of the company, into that job's first stage. |
| `try_automation` | read | Try a rule on the applications of the past days without sending or changing anything: how many it would have caught, for whom, and why the others were left out. |
| `undo_candidate_change` | write | Undo the last stage move of a candidate, or cancel a rejection whose message was not sent yet. |
| `update_application` | write | Change the tags, the responsible person or the source of an application. |
| `update_automation` | critical | Prepare a change of an automation rule, or turn it on or off with enabled. |
| `update_candidate` | critical | Prepare a correction of a candidate's record: name, headline, city, tags, links, or one more phone or email. |
| `update_careers_site` | write | Change the draft of the careers site: headline, introduction, benefits, team, questions and colors. |
| `update_interview` | outward | Change the interviewers, the place or the meeting link of an interview. |
| `update_job` | write | Change a job's title, city, monthly salary, criteria, work mode, employment type or ad text (write). |
| `update_job_ad` | outward | Change the text, the time, the end date or the cost of one job ad in a channel. |
| `update_many_applications` | outward | Do one thing to many applications at once: move them (params {to_stage_id}), tag them ({add, remove}), assign them ({owner_id}) or write to them ({body, subject, channels}). |
| `update_offer` | write | Change the salary, start date, benefits or other terms of an offer that was not sent. |
| `withdraw_offer` | critical | Prepare to take back a job offer that was sent to a candidate. |
| `write_automation` | write | Turn one sentence into an automation rule. |
| `write_custom_fields` | write | Turn one sentence into custom fields for applications. |
| `write_job_ad` | write | Write or rewrite the ad text of a draft job with AI from a few notes, and suggest criteria and knockout questions. |
| `write_report` | read | Turn a question about hiring into a report. |

## Actions of the pages

| Address | Tool | Class |
| --- | --- | --- |
| `GET /applications` | `search_applications` | read |
| `POST /applications/bulk` | `update_many_applications` | outward |
| `GET /applications/{application_id}` | `get_application` | read |
| `PATCH /applications/{application_id}` | `update_application` | write |
| `GET /applications/{application_id}/activity` | `get_application_part` | read |
| `GET /applications/{application_id}/debrief` | `get_debrief` | read |
| `GET /applications/{application_id}/fields` | `get_application_fields` | read |
| `POST /applications/{application_id}/fields/read` | `read_application_fields` | write |
| `PUT /applications/{application_id}/fields/{field_id}` | `set_application_field` | write |
| `DELETE /applications/{application_id}/follow` | `follow_application` | write |
| `POST /applications/{application_id}/follow` | `follow_application` | write |
| `POST /applications/{application_id}/hire` | `record_hire` | critical |
| `GET /applications/{application_id}/interviewers` | `find_interview_slots` | read |
| `GET /applications/{application_id}/messages` | `get_application_part` | read |
| `POST /applications/{application_id}/messages` | `send_message` | outward |
| `POST /applications/{application_id}/messages/draft` | `draft_message` | write |
| `POST /applications/{application_id}/move` | `move_candidate` | write |
| `GET /applications/{application_id}/notes` | `get_application_part` | read |
| `POST /applications/{application_id}/notes` | `add_note` | write |
| `POST /applications/{application_id}/offers` | `draft_offer` | write |
| `GET /applications/{application_id}/pay-check` | `check_offer_pay` | read |
| `POST /applications/{application_id}/reject` | `reject_candidate` | critical |
| `POST /applications/{application_id}/reject/cancel` | `undo_candidate_change` | write |
| `POST /applications/{application_id}/reopen` | `reopen_application` | outward |
| `POST /applications/{application_id}/reveal-identity` | `reveal_identity` | critical |
| `GET /applications/{application_id}/screening` | `get_application_part` | read |
| `POST /applications/{application_id}/screening/rerun` | `rerun_screening` | outward |
| `POST /applications/{application_id}/screening/review` | `decide_screening` | outward |
| `POST /applications/{application_id}/transfer` | `transfer_application` | write |
| `POST /applications/{application_id}/undo` | `undo_candidate_change` | write |
| `GET /applications/{application_id}/votes` | `get_application_part` | read |
| `POST /applications/{application_id}/votes` | `cast_vote` | critical |
| `GET /approvals` | `list_approvals` | read |
| `POST /approvals/{approval_id}/reassign` | `reassign_approval` | critical |
| `GET /automation-rules` | `list_automations` | read |
| `POST /automation-rules` | `create_automation` | write |
| `POST /automation-rules/try` | `try_automation` | read |
| `POST /automation-rules/write` | `write_automation` | write |
| `DELETE /automation-rules/{rule_id}` | `delete_item` | critical |
| `PATCH /automation-rules/{rule_id}` | `update_automation` | critical |
| `GET /availability` | `find_interview_slots` | read |
| `GET /candidates` | `search_candidates` | read |
| `DELETE /candidates/{candidate_id}` | `delete_item` | critical |
| `GET /candidates/{candidate_id}` | `get_candidate` | read |
| `PATCH /candidates/{candidate_id}` | `update_candidate` | critical |
| `POST /candidates/{candidate_id}/data-export` | `change_candidate_record` | critical |
| `POST /candidates/{candidate_id}/merge` | `merge_candidates` | critical |
| `POST /candidates/{candidate_id}/reparse` | `change_candidate_record` | critical |
| `POST /candidates/{candidate_id}/unmerge` | `change_candidate_record` | critical |
| `GET /careers-site` | `get_careers_site` | read |
| `PUT /careers-site` | `update_careers_site` | write |
| `POST /careers-site/domains` | `change_settings` | critical |
| `DELETE /careers-site/domains/{domain}` | `delete_item` | critical |
| `POST /careers-site/publish` | `publish_careers_site` | outward |
| `GET /careers-site/versions` | `get_careers_site` | read |
| `POST /careers-site/versions/{version}/rollback` | `publish_careers_site` | outward |
| `GET /channels` | `list_company_records` | read |
| `GET /custom-fields` | `list_company_records` | read |
| `POST /custom-fields` | `save_custom_field` | write |
| `POST /custom-fields/write` | `write_custom_fields` | write |
| `PATCH /custom-fields/{field_id}` | `save_custom_field` | write |
| `GET /departments` | `get_org_structure` | read |
| `POST /departments` | `change_settings` | critical |
| `DELETE /departments/{dep_id}` | `delete_item` | critical |
| `PATCH /departments/{dep_id}` | `change_settings` | critical |
| `GET /duplicates` | `list_duplicate_candidates` | read |
| `POST /duplicates/{suggestion_id}/dismiss` | `change_candidate_record` | critical |
| `POST /exports` | `export_applications` | critical |
| `GET /holidays` | `list_company_records` | read |
| `PUT /holidays` | `change_settings` | critical |
| `GET /imports` | `list_company_records` | read |
| `GET /interview-kits` | `list_company_records` | read |
| `POST /interview-kits` | `save_interview_kit` | write |
| `PATCH /interview-kits/{kit_id}` | `save_interview_kit` | write |
| `GET /interviews` | `list_interviews` | read |
| `POST /interviews` | `schedule_interview` | outward |
| `GET /interviews/{interview_id}` | `get_interview` | read |
| `PATCH /interviews/{interview_id}` | `update_interview` | outward |
| `POST /interviews/{interview_id}/cancel` | `cancel_interview` | outward |
| `POST /interviews/{interview_id}/no-show` | `follow_up_interview` | outward |
| `POST /interviews/{interview_id}/remind` | `follow_up_interview` | outward |
| `GET /interviews/{interview_id}/scorecards` | `get_debrief` | read |
| `POST /interviews/{interview_id}/scorecards` | `submit_scorecard` | critical |
| `GET /job-templates` | `list_job_templates` | read |
| `POST /job-templates` | `save_job_template` | write |
| `DELETE /job-templates/{template_id}` | `delete_item` | critical |
| `GET /job-templates/{template_id}` | `list_job_templates` | read |
| `PATCH /job-templates/{template_id}` | `save_job_template` | write |
| `GET /jobs` | `list_jobs` | read |
| `POST /jobs` | `create_job` | write |
| `DELETE /jobs/{job_id}` | `delete_item` | critical |
| `GET /jobs/{job_id}` | `get_job` | read |
| `PATCH /jobs/{job_id}` | `update_job` | write |
| `GET /jobs/{job_id}/activity` | `get_job_part` | read |
| `POST /jobs/{job_id}/ai-draft` | `write_job_ad` | write |
| `GET /jobs/{job_id}/application-form` | `get_job_part` | read |
| `PUT /jobs/{job_id}/application-form` | `set_application_form` | write |
| `GET /jobs/{job_id}/applications` | `list_candidates` | read |
| `POST /jobs/{job_id}/applications` | `import_candidate` | write |
| `POST /jobs/{job_id}/approve` | `decide_approval` | critical |
| `POST /jobs/{job_id}/archive` | `archive_job` | write |
| `POST /jobs/{job_id}/close` | `close_job` | outward |
| `GET /jobs/{job_id}/compare` | `compare_candidates` | read |
| `POST /jobs/{job_id}/criteria/confirm` | `confirm_job_criteria` | write |
| `POST /jobs/{job_id}/duplicate` | `duplicate_job` | write |
| `GET /jobs/{job_id}/earlier-applicants` | `find_earlier_applicants` | write |
| `POST /jobs/{job_id}/earlier-applicants/find` | `find_earlier_applicants` | write |
| `POST /jobs/{job_id}/earlier-applicants/{row_id}/dismiss` | `dismiss_earlier_applicant` | write |
| `POST /jobs/{job_id}/earlier-applicants/{row_id}/invite` | `invite_earlier_applicant` | critical |
| `POST /jobs/{job_id}/inbound-address` | `get_job_mail_address` | write |
| `POST /jobs/{job_id}/inclusive-check` | `check_job_wording` | write |
| `POST /jobs/{job_id}/pause` | `pause_job` | write |
| `GET /jobs/{job_id}/pipeline` | `get_job` | read |
| `POST /jobs/{job_id}/prepare` | `prepare_job_draft` | write |
| `GET /jobs/{job_id}/publications` | `get_job_part` | read |
| `POST /jobs/{job_id}/publications` | `publish_job` | outward |
| `POST /jobs/{job_id}/referral-links` | `create_referral_link` | write |
| `POST /jobs/{job_id}/reopen` | `reopen_job` | outward |
| `POST /jobs/{job_id}/request-changes` | `decide_approval` | critical |
| `POST /jobs/{job_id}/rescreen` | `rescreen_job` | outward |
| `POST /jobs/{job_id}/resume` | `resume_job` | outward |
| `POST /jobs/{job_id}/submit` | `submit_job` | outward |
| `GET /jobs/{job_id}/team` | `get_job_part` | read |
| `PUT /jobs/{job_id}/team` | `set_hiring_team` | critical |
| `GET /locations` | `get_org_structure` | read |
| `POST /locations` | `change_settings` | critical |
| `DELETE /locations/{loc_id}` | `delete_item` | critical |
| `PATCH /locations/{loc_id}` | `change_settings` | critical |
| `GET /me/next-steps` | `get_next_steps` | read |
| `POST /me/next-steps/hide` | `hide_next_step` | write |
| `PATCH /me/settings` | `set_my_preferences` | write |
| `GET /me/tasks` | `list_my_tasks` | read |
| `GET /members` | `list_members` | read |
| `POST /members/invitations` | `invite_teammate` | critical |
| `GET /message-templates` | `list_company_records` | read |
| `POST /message-templates` | `save_message_template` | write |
| `DELETE /message-templates/{template_id}` | `delete_item` | critical |
| `PATCH /message-templates/{template_id}` | `save_message_template` | write |
| `POST /messages/preview` | `preview_message` | read |
| `DELETE /messages/{message_id}` | `cancel_message` | write |
| `DELETE /notes/{note_id}` | `delete_item` | critical |
| `PATCH /notes/{note_id}` | `edit_note` | write |
| `GET /offer-templates` | `list_company_records` | read |
| `POST /offer-templates` | `save_offer_template` | write |
| `PATCH /offer-templates/{template_id}` | `save_offer_template` | write |
| `GET /offers` | `list_offers` | read |
| `GET /offers/{offer_id}` | `get_offer` | read |
| `PATCH /offers/{offer_id}` | `update_offer` | write |
| `POST /offers/{offer_id}/approve` | `decide_approval` | critical |
| `POST /offers/{offer_id}/record-response` | `record_offer_answer` | critical |
| `POST /offers/{offer_id}/request-changes` | `decide_approval` | critical |
| `POST /offers/{offer_id}/send` | `send_offer` | critical |
| `POST /offers/{offer_id}/submit` | `submit_offer` | write |
| `POST /offers/{offer_id}/withdraw` | `withdraw_offer` | critical |
| `GET /org` | `get_org_structure` | read |
| `GET /pipelines` | `list_company_records` | read |
| `POST /pipelines` | `change_settings` | critical |
| `GET /pipelines/{pipeline_id}` | `list_company_records` | read |
| `PUT /pipelines/{pipeline_id}` | `change_settings` | critical |
| `PUT /privacy/retention-policy` | `change_settings` | critical |
| `DELETE /publications/{publication_id}` | `change_job_ad` | outward |
| `GET /publications/{publication_id}` | `get_job_part` | read |
| `PATCH /publications/{publication_id}` | `update_job_ad` | outward |
| `POST /publications/{publication_id}/mark-posted` | `mark_job_ad_posted` | write |
| `POST /publications/{publication_id}/retry` | `change_job_ad` | outward |
| `POST /publications/{publication_id}/sync` | `change_job_ad` | outward |
| `GET /referrals` | `list_company_records` | read |
| `POST /referrals` | `add_referral` | write |
| `GET /rejection-proposals` | `list_approvals` | read |
| `GET /rejection-reasons` | `list_rejection_reasons` | read |
| `PUT /rejection-reasons` | `change_settings` | critical |
| `POST /report-builder/run` | `run_report` | read |
| `POST /report-builder/write` | `write_report` | read |
| `GET /reports/fairness` | `get_fairness_report` | read |
| `GET /reports/funnel` | `get_pipeline_report` | read |
| `GET /reports/jobs` | `get_jobs_overview` | read |
| `GET /reports/offers` | `get_offer_report` | read |
| `GET /reports/sources` | `get_source_report` | read |
| `GET /reports/stage-durations` | `get_pipeline_report` | read |
| `GET /reports/team-activity` | `get_team_activity` | read |
| `GET /reports/time-to-hire` | `get_pipeline_report` | read |
| `GET /review-queue` | `list_review_queue` | read |
| `GET /review-requests` | `list_review_requests` | read |
| `POST /review-requests/{request_id}/assign` | `assign_review_request` | write |
| `POST /review-requests/{request_id}/resolve` | `resolve_review_request` | critical |
| `GET /saved-reports` | `list_company_records` | read |
| `POST /saved-reports` | `save_report` | write |
| `DELETE /saved-reports/{report_id}` | `delete_item` | critical |
| `PUT /saved-reports/{report_id}` | `save_report` | write |
| `GET /saved-views` | `list_company_records` | read |
| `POST /saved-views` | `save_view` | write |
| `DELETE /saved-views/{view_id}` | `delete_item` | critical |
| `PATCH /saved-views/{view_id}` | `save_view` | write |
| `PATCH /scorecards/{scorecard_id}` | `submit_scorecard` | critical |
| `GET /settings` | `list_company_records` | read |
| `PATCH /settings` | `change_settings` | critical |
| `GET /tags` | `list_company_records` | read |
| `POST /tags` | `create_tag` | write |

## Without a tool

| Address | Reason |
| --- | --- |
| `GET /action-drafts/{draft_id}` | The person's own yes to a prepared action. |
| `POST /action-drafts/{draft_id}/confirm` | The person's own yes to a prepared action. |
| `POST /action-drafts/{draft_id}/discard` | The person's own yes to a prepared action. |
| `POST /action-drafts/{draft_id}/execute` | The person's own yes to a prepared action. |
| `POST /applications/bulk/preview` | The pipeline review binds the recruiter's selected rows and versions to the confirmation on that page. An assistant proposes changes via update_many_applications. |
| `GET /applications/{application_id}/resume` | Raw file bytes: a tool never carries them. |
| `GET /applications/{application_id}/shared/{activity_id}/review` | The reviewer opens a consented report in its source product. Its private navigation link stays out of assistant replies. |
| `GET /automation-rules/options` | Part of a page that another tool already answers. |
| `POST /automation-rules/{rule_id}/test` | try_automation tries a rule on past applications. |
| `GET /automation-runs` | Part of a page that another tool already answers. |
| `GET /bulk-operations/{operation_id}` | update_many_applications returns the result itself. |
| `POST /candidates/lookup` | It finds a person by phone or email for the browser companion. |
| `POST /candidates/{candidate_id}/files` | Raw file bytes: a tool never carries them. |
| `GET /careers-site/domains/{domain}` | Part of a page that another tool already answers. |
| `POST /careers-site/preview` | It makes a secret preview link; the page opens it. |
| `GET /custom-fields/proposed` | Part of a page that another tool already answers. |
| `GET /exports/{export_id}` | Raw file bytes: a tool never carries them. |
| `GET /exports/{export_id}/download` | Raw file bytes: a tool never carries them. |
| `GET /feeds` | Feed addresses for job boards; a setting for the site owner. |
| `POST /imports` | It reads an uploaded file; import_applicants adds people from a list. |
| `GET /imports/{batch_id}` | Part of a page that another tool already answers. |
| `GET /jobs/{job_id}/companion` | Data for the browser companion. |
| `GET /jobs/{job_id}/earlier-applicants/{row_id}/draft` | Part of a page that another tool already answers. |
| `GET /mailbox` | The mailbox is an account connection with a sign-in. |
| `PUT /mailbox` | The mailbox is an account connection with a sign-in. |
| `GET /me` | The signed-in person; every call already knows it. |
| `GET /me/settings` | set_my_preferences returns the preferences. |
| `GET /members/{user_id}/job-access` | The organization manager reviews proposed access to specific jobs before deciding a member's role in Core. |
| `GET /offers/{offer_id}/preview` | The letter as a printed page; get_offer has its terms. |
| `GET /privacy/dsr` | Privacy requests of other people; the privacy page shows them. |
| `POST /privacy/org-export` | All data of the company in one file; an owner does it on the privacy page. |
| `GET /privacy/retention-policy` | list_company_records shows it with the settings. |
| `POST /report-builder/csv` | Raw file bytes: a tool never carries them. |
| `GET /report-builder/options` | Part of a page that another tool already answers. |
| `GET /settings/approvers` | Part of a page that another tool already answers. |
| `GET /stream` | Live updates of an open page. |
| `POST /uploads` | Raw file bytes: a tool never carries them. |
| `GET /webhooks` | Developer settings with a secret. |
| `POST /webhooks` | Developer settings with a secret. |
| `DELETE /webhooks/{sub_id}` | Developer settings with a secret. |
| `GET /webhooks/{sub_id}/deliveries` | Developer settings with a secret. |
| `POST /webhooks/{sub_id}/test` | Developer settings with a secret. |
