# کادر · رابط‌ها

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md) · [English](../en/interfaces.md)

معرفی‌های معرف و انتقال‌های مجاز از فوری را بررسی کنید. ثبت استخدام می‌تواند شروع کار در پذیرا را فعال کند. پیش از تکرار انتقال، موقعیت و فرد را در دو طرف تطبیق دهید.

<p align="center"><img src="../figures/connections.svg" alt="اتصال و تبادل رویداد" width="496"></p>

برای هر درخواست از نشانی سرویس همان محیط و توکن مختص مخاطب آن استفاده کنید. الگوی مسیر را با شناسهٔ پروندهٔ مجاز پر کنید. روش، پارامترها و پاسخ را در مرجع تعاملی بخوانید.

[مرجع تعاملی](../../../apps/web/public/reference/index.html) · [اتصال‌ها](../../explore.html?lang=fa#connections) · [فیلتر ابزارها](../../explore.html?lang=fa#tools)

## دامنه‌های دسترسی

خط تیره یعنی این ویژگی در شرح عمومی آن دامنه ثبت نشده است. مجوز مؤثر را در نشست جاری بررسی کنید.

| دامنه | کاربرد | دستیار | فقط کارکنان |
| --- | --- | --- | --- |
| `kadr.ops` | پشتیبانی کادر، فقط برای کارکنان رسانا | — | بله |
| `kadr.jobs:read` | دیدن آگهی‌ها و تیم استخدام | بله | — |
| `kadr.jobs:write` | ساختن و ویرایش آگهی‌ها | بله | — |
| `kadr.publications:write` | انتشار آگهی در کانال‌ها | بله | — |
| `kadr.applications:read` | دیدن درخواست‌ها و مراحل جذب | بله | — |
| `kadr.applications:write` | جابه‌جا کردن کاندیدها و نوشتن یادداشت | بله | — |
| `kadr.candidates:read` | دیدن پروفایل کاندیدها | بله | — |
| `kadr.candidates:write` | ویرایش کاندیدها و یکی کردن تکراری‌ها | — | — |
| `kadr.interviews:read` | دیدن مصاحبه‌ها و کارت‌های ارزیابی | بله | — |
| `kadr.interviews:write` | برنامه‌ریزی مصاحبه و ثبت کارت ارزیابی | بله | — |
| `kadr.offers:read` | دیدن پیشنهادهای همکاری | بله | — |
| `kadr.offers:write` | آماده کردن و ارسال پیشنهاد همکاری | بله | — |
| `kadr.reports:read` | دیدن گزارش‌ها | بله | — |
| `kadr.settings:read` | دیدن تنظیمات کادر | — | — |
| `kadr.settings:write` | تغییر تنظیمات کادر | — | — |
| `kadr.referrals:write` | ثبت معرفی | — | — |
| `kadr.projects:import` | ساختن پیش‌نویس کادر از پروژه‌ی نیرو | — | — |
| `kadr.transfers:write` | انتقال کاندید بین محصولات | — | — |
| `kadr.handoffs:read` | دیدن کارهای بعد از استخدام | — | — |
| `kadr.privacy:write` | رسیدگی به درخواست‌های حریم خصوصی | — | — |

## ابزارهای MCP

<p align="center"><img src="../figures/tools.svg" alt="گردش کار و ابزارها" width="496"></p>

ردیف‌ها کلاس هر ابزار را نشان می‌دهند. برای هر تغییر ابتدا سیاست همان ابزار و مراحل تأیید را بخوانید.

| ابزار | نوع | نیاز به فعال‌سازی در مرجع |
| --- | --- | --- |
| `kadr.cast_vote` | `critical` | خیر |
| `kadr.change_candidate_record` | `critical` | خیر |
| `kadr.change_settings` | `critical` | خیر |
| `kadr.decide_approval` | `critical` | خیر |
| `kadr.delete_item` | `critical` | خیر |
| `kadr.export_applications` | `critical` | خیر |
| `kadr.invite_earlier_applicant` | `critical` | خیر |
| `kadr.invite_teammate` | `critical` | خیر |
| `kadr.merge_candidates` | `critical` | خیر |
| `kadr.reassign_approval` | `critical` | خیر |
| `kadr.record_hire` | `critical` | خیر |
| `kadr.record_offer_answer` | `critical` | خیر |
| `kadr.reject_candidate` | `critical` | خیر |
| `kadr.resolve_review_request` | `critical` | خیر |
| `kadr.reveal_identity` | `critical` | خیر |
| `kadr.send_offer` | `critical` | خیر |
| `kadr.set_hiring_team` | `critical` | خیر |
| `kadr.submit_scorecard` | `critical` | خیر |
| `kadr.update_automation` | `critical` | خیر |
| `kadr.update_candidate` | `critical` | خیر |
| `kadr.withdraw_offer` | `critical` | خیر |
| `kadr.cancel_interview` | `outward` | خیر |
| `kadr.change_job_ad` | `outward` | خیر |
| `kadr.close_job` | `outward` | خیر |
| `kadr.decide_screening` | `outward` | خیر |
| `kadr.follow_up_interview` | `outward` | خیر |
| `kadr.publish_careers_site` | `outward` | خیر |
| `kadr.publish_job` | `outward` | خیر |
| `kadr.reopen_application` | `outward` | خیر |
| `kadr.reopen_job` | `outward` | خیر |
| `kadr.rerun_screening` | `outward` | خیر |
| `kadr.rescreen_job` | `outward` | خیر |
| `kadr.resume_job` | `outward` | خیر |
| `kadr.schedule_interview` | `outward` | خیر |
| `kadr.send_message` | `outward` | خیر |
| `kadr.submit_job` | `outward` | خیر |
| `kadr.update_interview` | `outward` | خیر |
| `kadr.update_job_ad` | `outward` | خیر |
| `kadr.update_many_applications` | `outward` | خیر |
| `kadr.check_offer_pay` | `read` | خیر |
| `kadr.compare_candidates` | `read` | خیر |
| `kadr.find_interview_slots` | `read` | خیر |
| `kadr.get_application` | `read` | خیر |
| `kadr.get_application_fields` | `read` | خیر |
| `kadr.get_application_part` | `read` | خیر |
| `kadr.get_candidate` | `read` | خیر |
| `kadr.get_careers_site` | `read` | خیر |
| `kadr.get_debrief` | `read` | خیر |
| `kadr.get_fairness_report` | `read` | خیر |
| `kadr.get_interview` | `read` | خیر |
| `kadr.get_job` | `read` | خیر |
| `kadr.get_job_part` | `read` | خیر |
| `kadr.get_jobs_overview` | `read` | خیر |
| `kadr.get_next_steps` | `read` | خیر |
| `kadr.get_offer` | `read` | خیر |
| `kadr.get_offer_report` | `read` | خیر |
| `kadr.get_org_structure` | `read` | خیر |
| `kadr.get_pipeline_report` | `read` | خیر |
| `kadr.get_source_report` | `read` | خیر |
| `kadr.get_team_activity` | `read` | خیر |
| `kadr.list_approvals` | `read` | خیر |
| `kadr.list_automations` | `read` | خیر |
| `kadr.list_candidates` | `read` | خیر |
| `kadr.list_company_records` | `read` | خیر |
| `kadr.list_duplicate_candidates` | `read` | خیر |
| `kadr.list_interviews` | `read` | خیر |
| `kadr.list_job_templates` | `read` | خیر |
| `kadr.list_jobs` | `read` | خیر |
| `kadr.list_members` | `read` | خیر |
| `kadr.list_my_tasks` | `read` | خیر |
| `kadr.list_offers` | `read` | خیر |
| `kadr.list_open_roles` | `read` | خیر |
| `kadr.list_rejection_reasons` | `read` | خیر |
| `kadr.list_review_queue` | `read` | خیر |
| `kadr.list_review_requests` | `read` | خیر |
| `kadr.preview_message` | `read` | خیر |
| `kadr.run_report` | `read` | خیر |
| `kadr.search_applications` | `read` | خیر |
| `kadr.search_candidates` | `read` | خیر |
| `kadr.search_records` | `read` | خیر |
| `kadr.try_automation` | `read` | خیر |
| `kadr.write_report` | `read` | خیر |
| `kadr.add_note` | `write` | خیر |
| `kadr.add_referral` | `write` | خیر |
| `kadr.archive_job` | `write` | خیر |
| `kadr.assign_review_request` | `write` | خیر |
| `kadr.cancel_message` | `write` | خیر |
| `kadr.check_job_wording` | `write` | خیر |
| `kadr.confirm_job_criteria` | `write` | خیر |
| `kadr.create_automation` | `write` | خیر |
| `kadr.create_job` | `write` | خیر |
| `kadr.create_referral_link` | `write` | خیر |
| `kadr.create_tag` | `write` | خیر |
| `kadr.dismiss_earlier_applicant` | `write` | خیر |
| `kadr.draft_message` | `write` | خیر |
| `kadr.draft_offer` | `write` | خیر |
| `kadr.duplicate_job` | `write` | خیر |
| `kadr.edit_note` | `write` | خیر |
| `kadr.find_earlier_applicants` | `write` | خیر |
| `kadr.follow_application` | `write` | خیر |
| `kadr.get_job_mail_address` | `write` | خیر |
| `kadr.hide_next_step` | `write` | خیر |
| `kadr.import_applicants` | `write` | خیر |
| `kadr.import_candidate` | `write` | خیر |
| `kadr.mark_job_ad_posted` | `write` | خیر |
| `kadr.move_candidate` | `write` | خیر |
| `kadr.pause_job` | `write` | خیر |
| `kadr.prepare_job_draft` | `write` | خیر |
| `kadr.propose_rejection` | `write` | خیر |
| `kadr.read_application_fields` | `write` | خیر |
| `kadr.save_custom_field` | `write` | خیر |
| `kadr.save_interview_kit` | `write` | خیر |
| `kadr.save_job_template` | `write` | خیر |
| `kadr.save_message_template` | `write` | خیر |
| `kadr.save_offer_template` | `write` | خیر |
| `kadr.save_report` | `write` | خیر |
| `kadr.save_view` | `write` | خیر |
| `kadr.set_application_field` | `write` | خیر |
| `kadr.set_application_form` | `write` | خیر |
| `kadr.set_my_preferences` | `write` | خیر |
| `kadr.submit_offer` | `write` | خیر |
| `kadr.transfer_application` | `write` | خیر |
| `kadr.undo_candidate_change` | `write` | خیر |
| `kadr.update_application` | `write` | خیر |
| `kadr.update_careers_site` | `write` | خیر |
| `kadr.update_job` | `write` | خیر |
| `kadr.update_offer` | `write` | خیر |
| `kadr.write_automation` | `write` | خیر |
| `kadr.write_custom_fields` | `write` | خیر |
| `kadr.write_job_ad` | `write` | خیر |

## رویدادها

| مسیر | نام‌های ثبت‌شده |
| --- | --- |
| انتشار | `kadr.job.published`, `kadr.job.closed`, `kadr.application.received`, `kadr.application.stage_changed`, `kadr.candidate.hired`, `kadr.candidate.merged`, `kadr.candidate.deleted`, `kadr.offer.sent`, `kadr.offer.answered`, `kadr.offer.expiring`, `kadr.offer.withdrawn`, `kadr.offer.approval_requested`, `kadr.job.approval_requested`, `kadr.application.silent`, `kadr.interview.scheduled` |
| مصرف | `core.*`, `vaght.booking.created`, `vaght.booking.rescheduled`, `vaght.booking.cancelled`, `vaght.booking.completed`, `vaght.booking.no_show`, `pazira.new_hire.rescheduled`, `sohbat.session.completed`, `sohbat.report.ready`, `tavan.attempt.completed`, `tavan.attempt.scored`, `sohbat.invitation.status_changed`, `tavan.invitation.status_changed` |
| وب‌هوک | — |

پیش از تکرار تحویل، شناسهٔ رویداد و وضعیت مقصد را با هم ببینید. مشخصات یک رویداد به معنای وجود اتصال فعال در محیط شما نیست.

## عملیات HTTP

| روش | مسیر | عنوان در قرارداد |
| --- | --- | --- |
| `GET` | `/v1/action-drafts/{draft_id}` | Get Draft |
| `POST` | `/v1/action-drafts/{draft_id}/confirm` | Confirm Request |
| `POST` | `/v1/action-drafts/{draft_id}/discard` | Discard Draft |
| `POST` | `/v1/action-drafts/{draft_id}/execute` | Execute Draft |
| `GET` | `/v1/applications` | All Applications |
| `POST` | `/v1/applications/bulk` | Bulk |
| `POST` | `/v1/applications/bulk/preview` | Preview Bulk Move |
| `GET` | `/v1/applications/{application_id}` | Get Application |
| `PATCH` | `/v1/applications/{application_id}` | Patch Application |
| `GET` | `/v1/applications/{application_id}/activity` | Activity |
| `GET` | `/v1/applications/{application_id}/debrief` | Debrief |
| `GET` | `/v1/applications/{application_id}/fields` | Application Fields |
| `POST` | `/v1/applications/{application_id}/fields/read` | Read Fields |
| `PUT` | `/v1/applications/{application_id}/fields/{field_id}` | Set Field |
| `DELETE` | `/v1/applications/{application_id}/follow` | Unfollow |
| `POST` | `/v1/applications/{application_id}/follow` | Follow |
| `POST` | `/v1/applications/{application_id}/hire` | Hire |
| `GET` | `/v1/applications/{application_id}/interviewers` | Interviewers |
| `GET` | `/v1/applications/{application_id}/messages` | List Messages |
| `POST` | `/v1/applications/{application_id}/messages` | Send |
| `POST` | `/v1/applications/{application_id}/messages/draft` | Draft |
| `POST` | `/v1/applications/{application_id}/move` | Move |
| `GET` | `/v1/applications/{application_id}/notes` | List Notes |
| `POST` | `/v1/applications/{application_id}/notes` | Add Note |
| `POST` | `/v1/applications/{application_id}/offers` | Create |
| `GET` | `/v1/applications/{application_id}/pay-check` | Pay Check |
| `POST` | `/v1/applications/{application_id}/reject` | Reject |
| `POST` | `/v1/applications/{application_id}/reject/cancel` | Cancel Reject |
| `POST` | `/v1/applications/{application_id}/reopen` | Reopen |
| `GET` | `/v1/applications/{application_id}/resume` | Resume |
| `POST` | `/v1/applications/{application_id}/reveal-identity` | Reveal |
| `GET` | `/v1/applications/{application_id}/screening` | Get Screening |
| `POST` | `/v1/applications/{application_id}/screening/rerun` | Rerun |
| `POST` | `/v1/applications/{application_id}/screening/review` | Review Screening |
| `GET` | `/v1/applications/{application_id}/shared/{activity_id}/review` | Shared Review |
| `POST` | `/v1/applications/{application_id}/transfer` | Transfer |
| `POST` | `/v1/applications/{application_id}/undo` | Undo |
| `GET` | `/v1/applications/{application_id}/votes` | Get Votes |
| `POST` | `/v1/applications/{application_id}/votes` | Vote |
| `GET` | `/v1/approvals` | Approvals |
| `POST` | `/v1/approvals/{approval_id}/reassign` | Reassign Approval |
| `GET` | `/v1/automation-rules` | List Rules |
| `POST` | `/v1/automation-rules` | Create Rule |
| `GET` | `/v1/automation-rules/options` | Rule Options |
| `POST` | `/v1/automation-rules/try` | Try Rule |
| `POST` | `/v1/automation-rules/write` | Write Rule |
| `DELETE` | `/v1/automation-rules/{rule_id}` | Delete Rule |
| `PATCH` | `/v1/automation-rules/{rule_id}` | Patch Rule |
| `POST` | `/v1/automation-rules/{rule_id}/test` | Test Rule |
| `GET` | `/v1/automation-runs` | Rule Runs |
| `GET` | `/v1/availability` | Availability |
| `GET` | `/v1/bulk-operations/{operation_id}` | Bulk Operation |
| `GET` | `/v1/candidates` | Search |
| `POST` | `/v1/candidates/lookup` | Lookup |
| `DELETE` | `/v1/candidates/{candidate_id}` | Delete |
| `GET` | `/v1/candidates/{candidate_id}` | Get Candidate |
| `PATCH` | `/v1/candidates/{candidate_id}` | Patch Candidate |
| `POST` | `/v1/candidates/{candidate_id}/data-export` | Data Export |
| `POST` | `/v1/candidates/{candidate_id}/files` | Add File |
| `POST` | `/v1/candidates/{candidate_id}/merge` | Merge |
| `POST` | `/v1/candidates/{candidate_id}/reparse` | Reparse |
| `POST` | `/v1/candidates/{candidate_id}/unmerge` | Unmerge |
| `GET` | `/v1/careers-site` | Get Site |
| `PUT` | `/v1/careers-site` | Put Site |
| `POST` | `/v1/careers-site/domains` | Add Domain |
| `DELETE` | `/v1/careers-site/domains/{domain}` | Delete Domain |
| `GET` | `/v1/careers-site/domains/{domain}` | Domain Status |
| `POST` | `/v1/careers-site/preview` | Preview Site |
| `POST` | `/v1/careers-site/publish` | Publish Site |
| `GET` | `/v1/careers-site/versions` | Site Versions |
| `POST` | `/v1/careers-site/versions/{version}/rollback` | Rollback Site |
| `GET` | `/v1/channels` | Channels |
| `GET` | `/v1/custom-fields` | List Fields |
| `POST` | `/v1/custom-fields` | Create Field |
| `GET` | `/v1/custom-fields/proposed` | Proposed Values |
| `POST` | `/v1/custom-fields/write` | Write Fields |
| `PATCH` | `/v1/custom-fields/{field_id}` | Patch Field |
| `GET` | `/v1/departments` | Departments |
| `POST` | `/v1/departments` | Create Department |
| `DELETE` | `/v1/departments/{dep_id}` | Delete Department |
| `PATCH` | `/v1/departments/{dep_id}` | Patch Department |
| `GET` | `/v1/duplicates` | Duplicates |
| `POST` | `/v1/duplicates/{suggestion_id}/dismiss` | Dismiss |
| `POST` | `/v1/exports` | Create Export |
| `GET` | `/v1/exports/{export_id}` | Get Export |
| `GET` | `/v1/exports/{export_id}/download` | Download Export |
| `GET` | `/v1/feeds` | Job Feeds |
| `GET` | `/v1/handoffs/hires/{application_id}` | Hire Handoff |
| `GET` | `/v1/holidays` | Holidays |
| `PUT` | `/v1/holidays` | Put Holidays |
| `GET` | `/v1/imports` | Imports |
| `POST` | `/v1/imports` | Create Import |
| `GET` | `/v1/imports/{batch_id}` | Get Import |
| `GET` | `/v1/interview-kits` | Kits |
| `POST` | `/v1/interview-kits` | Put Kit |
| `PATCH` | `/v1/interview-kits/{kit_id}` | Patch Kit |
| `GET` | `/v1/interviews` | List Interviews |
| `POST` | `/v1/interviews` | Create Interview |
| `GET` | `/v1/interviews/{interview_id}` | Get Interview |
| `PATCH` | `/v1/interviews/{interview_id}` | Patch Interview |
| `POST` | `/v1/interviews/{interview_id}/cancel` | Cancel |
| `POST` | `/v1/interviews/{interview_id}/no-show` | No Show |
| `POST` | `/v1/interviews/{interview_id}/remind` | Remind |
| `GET` | `/v1/interviews/{interview_id}/scorecards` | Scorecards |
| `POST` | `/v1/interviews/{interview_id}/scorecards` | Submit Scorecard |
| `GET` | `/v1/job-templates` | List Templates |
| `POST` | `/v1/job-templates` | Create Template |
| `DELETE` | `/v1/job-templates/{template_id}` | Delete Template |
| `GET` | `/v1/job-templates/{template_id}` | Get Template |
| `PATCH` | `/v1/job-templates/{template_id}` | Patch Template |
| `GET` | `/v1/jobs` | List Jobs |
| `POST` | `/v1/jobs` | Create Job |
| `DELETE` | `/v1/jobs/{job_id}` | Delete Job |
| `GET` | `/v1/jobs/{job_id}` | Get Job |
| `PATCH` | `/v1/jobs/{job_id}` | Patch Job |
| `GET` | `/v1/jobs/{job_id}/activity` | Job Activity |
| `POST` | `/v1/jobs/{job_id}/ai-draft` | Ai Draft |
| `GET` | `/v1/jobs/{job_id}/application-form` | Get Form |
| `PUT` | `/v1/jobs/{job_id}/application-form` | Put Form |
| `GET` | `/v1/jobs/{job_id}/applications` | Job Applications |
| `POST` | `/v1/jobs/{job_id}/applications` | Add Application |
| `POST` | `/v1/jobs/{job_id}/approve` | Approve |
| `POST` | `/v1/jobs/{job_id}/archive` | Archive |
| `POST` | `/v1/jobs/{job_id}/close` | Close |
| `GET` | `/v1/jobs/{job_id}/companion` | Job Companion |
| `GET` | `/v1/jobs/{job_id}/compare` | Compare Applications |
| `POST` | `/v1/jobs/{job_id}/criteria/confirm` | Confirm Criteria |
| `POST` | `/v1/jobs/{job_id}/duplicate` | Duplicate |
| `GET` | `/v1/jobs/{job_id}/earlier-applicants` | Earlier Applicants |
| `POST` | `/v1/jobs/{job_id}/earlier-applicants/find` | Find Earlier |
| `POST` | `/v1/jobs/{job_id}/earlier-applicants/{row_id}/dismiss` | Dismiss Earlier |
| `GET` | `/v1/jobs/{job_id}/earlier-applicants/{row_id}/draft` | Draft Invitation |
| `POST` | `/v1/jobs/{job_id}/earlier-applicants/{row_id}/invite` | Invite Earlier |
| `POST` | `/v1/jobs/{job_id}/inbound-address` | Inbound Address |
| `POST` | `/v1/jobs/{job_id}/inclusive-check` | Inclusive Check |
| `POST` | `/v1/jobs/{job_id}/pause` | Pause |
| `GET` | `/v1/jobs/{job_id}/pipeline` | Job Pipeline |
| `POST` | `/v1/jobs/{job_id}/prepare` | Prepare |
| `GET` | `/v1/jobs/{job_id}/publications` | List Publications |
| `POST` | `/v1/jobs/{job_id}/publications` | Publish |
| `POST` | `/v1/jobs/{job_id}/referral-links` | Referral Link |
| `POST` | `/v1/jobs/{job_id}/reopen` | Reopen |
| `POST` | `/v1/jobs/{job_id}/request-changes` | Request Changes |
| `POST` | `/v1/jobs/{job_id}/rescreen` | Rescreen |
| `POST` | `/v1/jobs/{job_id}/resume` | Resume |
| `POST` | `/v1/jobs/{job_id}/submit` | Submit |
| `GET` | `/v1/jobs/{job_id}/team` | Get Team |
| `PUT` | `/v1/jobs/{job_id}/team` | Put Team |
| `GET` | `/v1/locations` | Locations |
| `POST` | `/v1/locations` | Create Location |
| `DELETE` | `/v1/locations/{loc_id}` | Delete Location |
| `PATCH` | `/v1/locations/{loc_id}` | Patch Location |
| `GET` | `/v1/mailbox` | Mailbox |
| `PUT` | `/v1/mailbox` | Put Mailbox |
| `GET` | `/v1/me` | Me |
| `GET` | `/v1/me/next-steps` | Next Steps |
| `POST` | `/v1/me/next-steps/hide` | Hide Step |
| `GET` | `/v1/me/settings` | Get My Settings |
| `PATCH` | `/v1/me/settings` | Patch My Settings |
| `GET` | `/v1/me/tasks` | My Tasks |
| `GET` | `/v1/members` | Members |
| `POST` | `/v1/members/invitations` | Invite |
| `GET` | `/v1/members/{user_id}/job-access` | Preview a role change against existing hiring teams |
| `GET` | `/v1/message-templates` | Templates |
| `POST` | `/v1/message-templates` | Create Template |
| `DELETE` | `/v1/message-templates/{template_id}` | Delete Template |
| `PATCH` | `/v1/message-templates/{template_id}` | Update Template |
| `POST` | `/v1/messages/preview` | Preview |
| `DELETE` | `/v1/messages/{message_id}` | Cancel |
| `DELETE` | `/v1/notes/{note_id}` | Delete Note |
| `PATCH` | `/v1/notes/{note_id}` | Edit Note |
| `GET` | `/v1/offer-templates` | Templates |
| `POST` | `/v1/offer-templates` | Create Template |
| `PATCH` | `/v1/offer-templates/{template_id}` | Patch Template |
| `GET` | `/v1/offers` | List Offers |
| `GET` | `/v1/offers/{offer_id}` | Get Offer |
| `PATCH` | `/v1/offers/{offer_id}` | Patch Offer |
| `POST` | `/v1/offers/{offer_id}/approve` | Approve |
| `GET` | `/v1/offers/{offer_id}/preview` | Preview |
| `POST` | `/v1/offers/{offer_id}/record-response` | Record Response |
| `POST` | `/v1/offers/{offer_id}/request-changes` | Request Changes |
| `POST` | `/v1/offers/{offer_id}/send` | Send |
| `POST` | `/v1/offers/{offer_id}/submit` | Submit |
| `POST` | `/v1/offers/{offer_id}/withdraw` | Withdraw |
| `POST` | `/v1/ops/careers-sites/{slug}/restore` | Restore |
| `POST` | `/v1/ops/careers-sites/{slug}/suspend` | Suspend |
| `PUT` | `/v1/ops/holidays/{jalali_year}` | Publish Holidays |
| `POST` | `/v1/ops/publications/{publication_id}/replay` | Replay |
| `GET` | `/v1/ops/screening/metrics` | Screening Metrics |
| `GET` | `/v1/ops/tenants/{tenant_id}/health` | Tenant Health |
| `POST` | `/v1/ops/tenants/{tenant_id}/reindex` | Reindex |
| `GET` | `/v1/org` | Org |
| `GET` | `/v1/pipelines` | Pipelines |
| `POST` | `/v1/pipelines` | Create Pipeline |
| `GET` | `/v1/pipelines/{pipeline_id}` | Get Pipeline |
| `PUT` | `/v1/pipelines/{pipeline_id}` | Put Pipeline |
| `GET` | `/v1/privacy/dsr` | Dsr List |
| `POST` | `/v1/privacy/org-export` | Org Export |
| `GET` | `/v1/privacy/retention-policy` | Get Retention |
| `PUT` | `/v1/privacy/retention-policy` | Put Retention |
| `POST` | `/v1/project-imports/niroo` | Import a reviewed Niroo project as a private draft |
| `GET` | `/v1/project-imports/niroo/{hire_id}` | How the Kadr job of a Niroo project is doing |
| `GET` | `/v1/public/applications/{token}` | Portal Status |
| `PATCH` | `/v1/public/applications/{token}/contact` | Contact |
| `POST` | `/v1/public/applications/{token}/data-request` | Data Request |
| `POST` | `/v1/public/applications/{token}/human-review` | Human Review |
| `GET` | `/v1/public/applications/{token}/interviews/{interview_id}.ics` | Ics |
| `POST` | `/v1/public/applications/{token}/interviews/{interview_id}/cancel` | Cancel Interview |
| `POST` | `/v1/public/applications/{token}/interviews/{interview_id}/reschedule` | Reschedule |
| `GET` | `/v1/public/applications/{token}/offer` | Offer |
| `POST` | `/v1/public/applications/{token}/offer/accept` | Accept |
| `POST` | `/v1/public/applications/{token}/offer/decline` | Decline |
| `POST` | `/v1/public/applications/{token}/offer/otp` | Offer Otp |
| `POST` | `/v1/public/applications/{token}/self-id` | Self Id |
| `GET` | `/v1/public/applications/{token}/slots` | Slots |
| `POST` | `/v1/public/applications/{token}/slots/{slot_id}/book` | Book |
| `POST` | `/v1/public/applications/{token}/uploads` | Portal Upload |
| `POST` | `/v1/public/applications/{token}/withdraw` | Withdraw |
| `GET` | `/v1/public/captcha` | Captcha Challenge |
| `GET` | `/v1/public/hosts/{host}` | Site By Host |
| `GET` | `/v1/public/jobs/{job_id}` | Public Job |
| `POST` | `/v1/public/jobs/{job_id}/apply` | Apply |
| `POST` | `/v1/public/jobs/{job_id}/uploads` | Upload |
| `POST` | `/v1/public/portal-links` | Portal Links |
| `GET` | `/v1/public/sites` | Sites |
| `GET` | `/v1/public/sites/{slug}` | Site |
| `GET` | `/v1/public/sites/{slug}/feeds/{name}` | Site Feed |
| `GET` | `/v1/public/sites/{slug}/jobs` | Site Jobs |
| `GET` | `/v1/public/sites/{slug}/jobs/{job_ref}` | Site Job |
| `POST` | `/v1/public/tracking/{code}/click` | Click |
| `DELETE` | `/v1/publications/{publication_id}` | Remove |
| `GET` | `/v1/publications/{publication_id}` | Get Publication |
| `PATCH` | `/v1/publications/{publication_id}` | Patch Publication |
| `POST` | `/v1/publications/{publication_id}/mark-posted` | Mark Posted |
| `POST` | `/v1/publications/{publication_id}/retry` | Retry |
| `POST` | `/v1/publications/{publication_id}/sync` | Sync Applicants |
| `GET` | `/v1/referrals` | Referrals |
| `POST` | `/v1/referrals` | Create Referral |
| `GET` | `/v1/rejection-proposals` | Rejection Proposals |
| `GET` | `/v1/rejection-reasons` | Reasons |
| `PUT` | `/v1/rejection-reasons` | Put Reasons |
| `POST` | `/v1/report-builder/csv` | Report Csv |
| `GET` | `/v1/report-builder/options` | Report Options |
| `POST` | `/v1/report-builder/run` | Run Report |
| `POST` | `/v1/report-builder/write` | Write Report |
| `GET` | `/v1/reports/fairness` | Fairness |
| `GET` | `/v1/reports/funnel` | Funnel |
| `GET` | `/v1/reports/jobs` | Jobs Report |
| `GET` | `/v1/reports/offers` | Offers |
| `GET` | `/v1/reports/sources` | Sources |
| `GET` | `/v1/reports/stage-durations` | Stage Durations |
| `GET` | `/v1/reports/team-activity` | Team Activity |
| `GET` | `/v1/reports/time-to-hire` | Time To Hire |
| `GET` | `/v1/review-queue` | Review Queue |
| `GET` | `/v1/review-requests` | Review Requests |
| `POST` | `/v1/review-requests/{request_id}/assign` | Assign Review |
| `POST` | `/v1/review-requests/{request_id}/resolve` | Resolve |
| `GET` | `/v1/saved-reports` | Saved Reports |
| `POST` | `/v1/saved-reports` | Create Report |
| `DELETE` | `/v1/saved-reports/{report_id}` | Delete Report |
| `PUT` | `/v1/saved-reports/{report_id}` | Update Report |
| `GET` | `/v1/saved-views` | Saved Views |
| `POST` | `/v1/saved-views` | Create View |
| `DELETE` | `/v1/saved-views/{view_id}` | Delete View |
| `PATCH` | `/v1/saved-views/{view_id}` | Patch View |
| `PATCH` | `/v1/scorecards/{scorecard_id}` | Edit Scorecard |
| `GET` | `/v1/settings` | Get Settings |
| `PATCH` | `/v1/settings` | Patch Settings |
| `GET` | `/v1/settings/approvers` | Approver Check |
| `GET` | `/v1/stream` | Stream |
| `GET` | `/v1/tags` | Tags |
| `POST` | `/v1/tags` | Create Tag |
| `POST` | `/v1/transfers` | Receive Transfer |
| `GET` | `/v1/transfers/jobs` | Transfer Jobs |
| `GET` | `/v1/transfers/status` | Where the people a partner product sent stand now |
| `POST` | `/v1/uploads` | Staff Upload |
| `GET` | `/v1/webhooks` | Webhooks |
| `POST` | `/v1/webhooks` | Create Webhook |
| `DELETE` | `/v1/webhooks/{sub_id}` | Delete Webhook |
| `GET` | `/v1/webhooks/{sub_id}/deliveries` | Webhook Deliveries |
| `POST` | `/v1/webhooks/{sub_id}/test` | Test Webhook |

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md)
