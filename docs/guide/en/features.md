# Kadr · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

Hire two support engineers. Draft the opening, add one essential screening question and inspect the form as a candidate. After the first application arrives, compare the evidence with the same criteria used for the next person.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Review hiring with Copilot](features.md#topic-copilot-review) | Open Dashboard, then Hire Copilot. Sign in to a connected Resana organization. Role reviews also need an open job published on your careers site. |
| [Create a job draft](features.md#topic-job-drafts) | In Jobs, choose New job. Owners, admins, recruiters and hiring managers can start a draft. |
| [Design the application form](features.md#topic-application-form) | Open Jobs, select a role and choose Form. You need permission to edit that role. |
| [Approve and publish a job](features.md#topic-publish-jobs) | From Jobs, open a role and select Publish. You need publishing access and an available channel. |
| [Find applicants and plan follow-up](features.md#topic-applicant-inbox) | Open Applicant inbox with access to the relevant jobs. The list spans the applications you can see. |
| [Find one person across jobs](features.md#topic-candidate-directory) | Open Candidates to look up a person across the jobs you can see. The directory includes only people whose names you have permission to view. |
| [Try a rule on past applications](features.md#topic-automation-rules) | Open Settings → Automation to manage rules across the organization. For one role, open the job’s Automation page. Confirm which jobs the rule covers before you edit it. |
| [Move an application](features.md#topic-application-pipeline) | Open Jobs, select a role and choose Pipeline. A hiring team member needs permission to move applications. |
| [Review and compare evidence](features.md#topic-screening-review) | Open a job’s Review queue when screening results are available. Compare requires at least two active applications for that job. |
| [Import candidates and check duplicates](features.md#topic-import-candidates) | Open Imports with candidate import permission and a job to import into. Use records your organization is authorized to process. |
| [Capture a profile from a browser](features.md#topic-browser-profiles) | Use the Resana browser extension on an authorized LinkedIn or X profile. Saving requires a compatible companion service, a paired browser and Kadr import access. |
| [Submit an interview scorecard](features.md#topic-interview-scorecards) | Go to Interviews and open an interview assigned to you under the items waiting for feedback. |
| [Approve and send an offer](features.md#topic-offer-approval) | An offer manager starts from a candidate’s pipeline application. Open the saved proposal in Offers. Only assigned approvers can decide on it. |
| [Build the careers site](features.md#topic-careers-site) | Open Careers site. Recruiters can prepare a draft. An owner or admin publishes it on the configured careers service. |
| [Plan a screening batch](features.md#topic-screening-quota) | Select Kadr in the organization’s billing page in Core. Count the applications you want to screen. Free includes 100 screenings per calendar month, Team 1,000 and Growth 5,000. |

![Kadr](../../images/workspace.png)

Kadr links an application to a job and a person. Review contact corrections before merging two records. Stage history stays with the application.

<a id="topic-copilot-review"></a>

## Review hiring with Copilot

<p align="center"><img src="../figures/guide-copilot-review.svg" alt="Review hiring with Copilot" width="496"></p>

Open Dashboard, then Hire Copilot. Sign in to a connected Resana organization. Role reviews also need an open job published on your careers site.

### Steps

1. Choose AI hiring review and select 7, 30 or 90 days.
2. For one role, select its public title and choose Review Kadr only.
3. Check the preview in Resana before starting.

### Worked example

Mina wants a 30-day review of the open Product Designer role. She selects its public title and chooses Review Kadr only.

The preview should show Product Designer and 30 days. If it includes other roles, Mina corrects the selection before starting.

### Check the result

Hiring activity shows the numbers without a model. The broader role review also checks accessible referrals and talent pools. Opening the preview makes no hiring decision.

> **Field note**
>
> A role with a recent title change can be hard to find. Open the job and use its current public title. Compare the same dates in both views.

### Related API operations and tools

- [`GET /v1/jobs`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fjobs)
- [`GET /v1/reports/jobs`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Freports%2Fjobs)
- [`kadr.list_open_roles`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.list_open_roles)
- [`kadr.get_jobs_overview`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_jobs_overview)

[Interactive chapter](../../explore.html?lang=en#guide/copilot-review) · [All features](features.md)

<a id="topic-job-drafts"></a>

## Create a job draft

<p align="center"><img src="../figures/guide-job-drafts.svg" alt="Create a job draft" width="496"></p>

In Jobs, choose New job. Owners, admins, recruiters and hiring managers can start a draft.

### Steps

1. Start from rough text, a saved template or a blank editor.
2. Enter the title, workplace, city and headcount.
3. For rough text, paste the manager’s notes and choose Draft with AI.

### Worked example

A workshop needs two quality inspectors in Qazvin. Navid removes the manager’s internal budget note and drafts the role as on-site with a headcount of two.

Jobs should show one private draft for two openings. Navid checks that the budget note is absent from the description.

### Check the result

Review the wording, pay range and proposed criteria in Edit. If AI is unavailable, use the blank editor. The draft stays private until publication.

> **Field note**
>
> A manager’s note can contain a private budget ceiling. Remove internal comments before asking the assistant to write the public version.

### Related API operations and tools

- [`POST /v1/jobs`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fjobs)
- [`GET /v1/jobs/{job_id}`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fjobs%2F%7Bjob_id%7D)
- [`kadr.create_job`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.create_job)
- [`kadr.prepare_job_draft`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.prepare_job_draft)

[Interactive chapter](../../explore.html?lang=en#guide/job-drafts) · [All features](features.md)

<a id="topic-application-form"></a>

## Design the application form

<p align="center"><img src="../figures/guide-application-form.svg" alt="Design the application form" width="496"></p>

Open Jobs, select a role and choose Form. You need permission to edit that role.

### Steps

1. Turn on the fields you want to collect and mark required ones.
2. Add a question with an English or Persian label.
3. For a choice question, enter at least two options, then save.

### Worked example

The support form has 18 ordinary questions and one knock-out question. Laleh adds a required choice between morning and evening shifts.

Reopen the saved form. Both shifts should appear and the question count should be 20. Replace an existing question if one more is needed.

### Check the result

Locked fields stay on the form. The limit of 20 questions includes knock-out questions. If another editor saved first, reload and check their changes.

> **Field note**
>
> Count screening questions along with the visible form questions. At the limit, combine overlapping questions and check that each choice still has a clear meaning.

### Related API operations and tools

- [`GET /v1/jobs/{job_id}/application-form`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fjobs%2F%7Bjob_id%7D%2Fapplication-form)
- [`PUT /v1/jobs/{job_id}/application-form`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=put+%2Fv1%2Fjobs%2F%7Bjob_id%7D%2Fapplication-form)
- [`kadr.set_application_form`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.set_application_form)

[Interactive chapter](../../explore.html?lang=en#guide/application-form) · [All features](features.md)

<a id="topic-publish-jobs"></a>

## Approve and publish a job

<p align="center"><img src="../figures/guide-publish-jobs.svg" alt="Approve and publish a job" width="496"></p>

From Jobs, open a role and select Publish. You need publishing access and an available channel.

### Steps

1. Resolve flagged text in Edit and check the screening criteria.
2. Select the careers site or another available channel.
3. Publish now, set a time or submit for approval when prompted.

### Worked example

The Dispatch Lead ad is live on the company careers site. Its outside job board still shows a waiting status.

Open the careers listing to verify the title. Follow up only on the waiting board and leave the live publication in place.

### Check the result

Approval requests wait for a decision. Follow each channel’s status, clicks and applications in Publish. An external board can require a separate connection or manual step.

> **Field note**
>
> A job may be live on the careers site while another board is waiting. Read that channel’s status and complete its connection before retrying publication.

### Related API operations and tools

- [`GET /v1/jobs/{job_id}/publications`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fjobs%2F%7Bjob_id%7D%2Fpublications)
- [`GET /v1/public/sites/{slug}/jobs/{job_ref}`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fpublic%2Fsites%2F%7Bslug%7D%2Fjobs%2F%7Bjob_ref%7D)
- [`kadr.get_job`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_job)

[Interactive chapter](../../explore.html?lang=en#guide/publish-jobs) · [All features](features.md)

<a id="topic-applicant-inbox"></a>

## Find applicants and plan follow-up

<p align="center"><img src="../figures/guide-applicant-inbox.svg" alt="Find applicants and plan follow-up" width="496"></p>

Open Applicant inbox with access to the relevant jobs. The list spans the applications you can see.

### Steps

1. Search by name and choose Transfers, Needs review or Quiet for 7 days.
2. Open the work plan to find missed stage deadlines, then select a row to open its pipeline.

### Worked example

Roya expects a referral for Warehouse Assistant from Fori. In Applicant inbox she chooses Transfers and searches for Arman.

Check the job and source on Arman’s row before opening his pipeline. If two people share his name, compare their applications individually.

### Check the result

Transfers include referrals from connected products such as Fori. Review marks reset on reload. Copy counts only summarizes the loaded page without applicant names.

> **Field note**
>
> A copied count covers the current page. For a whole-role handoff, give the next recruiter the job and filter as well so they can review later pages.

### Related API operations and tools

- [`GET /v1/applications`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fapplications)
- [`GET /v1/applications/{application_id}`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fapplications%2F%7Bapplication_id%7D)
- [`kadr.search_applications`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.search_applications)
- [`kadr.get_application`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_application)

[Interactive chapter](../../explore.html?lang=en#guide/applicant-inbox) · [All features](features.md)

<a id="topic-candidate-directory"></a>

## Find one person across jobs

<p align="center"><img src="../figures/guide-candidate-directory.svg" alt="Find one person across jobs" width="496"></p>

Open Candidates to look up a person across the jobs you can see. The directory includes only people whose names you have permission to view.

### Steps

1. Enter a name or skill, narrow the results by tag or city and choose Search.
2. Open a profile and check the job title, stage and date under Applications.

### Worked example

Sara finds one profile for Neda in Shiraz. Neda’s Product Designer application is at Phone screen and her Design Systems Lead application is still New. Sara needs to review the second one.

Open the Design Systems Lead row. Check that the pipeline shows that job and Neda’s new application. Her Product Designer application should still be at Phone screen.

### Check the result

The profile brings the person’s skills and work history together. Each application has its own stage. Choose Open in pipeline beside the job you want to review.

> **Field note**
>
> During anonymous screening, a card can appear in the job’s pipeline while the name stays hidden in Candidates. Check the job before adding a new profile.

### Related API operations and tools

- [`GET /v1/candidates`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fcandidates)
- [`GET /v1/candidates/{candidate_id}`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fcandidates%2F%7Bcandidate_id%7D)
- [`kadr.search_candidates`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.search_candidates)
- [`kadr.get_candidate`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_candidate)

[Interactive chapter](../../explore.html?lang=en#guide/candidate-directory) · [All features](features.md)

<a id="topic-automation-rules"></a>

## Try a rule on past applications

<p align="center"><img src="../figures/guide-automation-rules.svg" alt="Try a rule on past applications" width="496"></p>

Open Settings → Automation to manage rules across the organization. For one role, open the job’s Automation page. Confirm which jobs the rule covers before you edit it.

### Steps

1. Choose An application arrives, add a team notification and select The owner of the application.
2. Write the reminder on two lines.
3. Choose Try on past applications to see which applications from the past 90 days would have matched.
4. Inspect a skipped case as well as a match.

### Worked example

The support team wants each owner to read a new application by the next shift. Mina previews the reminder for Support Analyst before applying it to any other job.

If eight of eight applications match, check that all eight belong to the intended role. Compare the number of matches with the separate message count. A match alone does not prove delivery.

### Check the result

The trial does not send anything. For outbound messages, choose Wait for a person to hold them in Approvals. Save only after checking the recipient, scope and trigger. Reopen the saved rule to check its state.

> **Field note**
>
> After changing any condition or recipient, run the trial again. Keep real applicant details out of example messages.

### Related API operations and tools

- [`GET /v1/automation-rules`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fautomation-rules)
- [`POST /v1/automation-rules/try`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fautomation-rules%2Ftry)
- [`POST /v1/automation-rules`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fautomation-rules)
- [`GET /v1/automation-runs`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fautomation-runs)
- [`kadr.list_automations`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.list_automations)
- [`kadr.try_automation`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.try_automation)
- [`kadr.create_automation`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.create_automation)

[Interactive chapter](../../explore.html?lang=en#guide/automation-rules) · [All features](features.md)

<a id="topic-application-pipeline"></a>

## Move an application

<p align="center"><img src="../figures/guide-application-pipeline.svg" alt="Move an application" width="496"></p>

Open Jobs, select a role and choose Pipeline. A hiring team member needs permission to move applications.

### Steps

1. Find a candidate by name, source or screening band.
2. Open the card to inspect the application.
3. Drag the card to its next stage or focus the card and use M to select a stage.

### Worked example

After a phone screen, Nima focuses Tara’s card for the Accountant role, presses M and selects the interview stage.

Tara should appear once in the interview column. If another recruiter moved her first, read the latest activity before trying again.

### Check the result

A successful move changes the shared stage. Check the column before moving again. If you cannot move the card, check your role and team assignment.

> **Field note**
>
> If two people are moving the same card, refresh the column before trying again. Open the application to verify its last recorded stage.

### Related API operations and tools

- [`GET /v1/jobs/{job_id}/pipeline`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fjobs%2F%7Bjob_id%7D%2Fpipeline)
- [`POST /v1/applications/{application_id}/move`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fapplications%2F%7Bapplication_id%7D%2Fmove)
- [`GET /v1/applications/{application_id}/activity`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fapplications%2F%7Bapplication_id%7D%2Factivity)
- [`kadr.move_candidate`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.move_candidate)
- [`kadr.get_application`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_application)

[Interactive chapter](../../explore.html?lang=en#guide/application-pipeline) · [All features](features.md)

<a id="topic-screening-review"></a>

## Review and compare evidence

<p align="center"><img src="../figures/guide-screening-review.svg" alt="Review and compare evidence" width="496"></p>

Open a job’s Review queue when screening results are available. Compare requires at least two active applications for that job.

### Steps

1. Sort by waiting time or band.
2. Check quoted evidence and knock-out answers, then confirm the band or correct it with a reason.
3. In Compare, select two to four applicants.

### Worked example

Two applicants mention inventory software. Hana’s résumé says she trained 12 operators. Amir’s says his department adopted it. Leadership is a confirmed requirement.

Hana gives evidence of training. Ask Amir what he led before changing his band. A correction should explain which quotation supports it.

### Check the result

A correction records your assessment. The comparison uses confirmed criteria and available interview feedback. Missing evidence means you need more information.

> **Field note**
>
> If the quotation describes a team achievement, ask what the applicant personally contributed. Keep the evidence gap visible until you have an answer.

### Related API operations and tools

- [`GET /v1/review-queue`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Freview-queue)
- [`GET /v1/jobs/{job_id}/compare`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fjobs%2F%7Bjob_id%7D%2Fcompare)
- [`POST /v1/applications/{application_id}/screening/review`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fapplications%2F%7Bapplication_id%7D%2Fscreening%2Freview)
- [`kadr.compare_candidates`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.compare_candidates)
- [`kadr.decide_screening`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=outward+kadr.decide_screening)

[Interactive chapter](../../explore.html?lang=en#guide/screening-review) · [All features](features.md)

<a id="topic-import-candidates"></a>

## Import candidates and check duplicates

<p align="center"><img src="../figures/guide-import-candidates.svg" alt="Import candidates and check duplicates" width="496"></p>

Open Imports with candidate import permission and a job to import into. Use records your organization is authorized to process.

### Steps

1. Choose a job and upload a CSV or a ZIP of résumés.
2. For CSV, map full name and at least one phone or email column.
3. Check the preview before starting.

### Worked example

A permitted CSV for the technician role has 24 rows. Preview shows the leading zero missing from three mobile numbers. Parisa restores those numbers from the source and exports the column as text.

Preview the three rows again, then reconcile the imported rows and errors against 24. Open any proposed match before deciding whether to merge.

### Check the result

Recent imports shows progress and row errors. In Candidates, inspect possible duplicates and their matching details before choosing which profile to keep or dismissing the match.

> **Field note**
>
> A spreadsheet can drop the initial zero of a phone number. Export the column as text and inspect two or three preview rows before importing the whole file.

### Related API operations and tools

- [`POST /v1/imports`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fimports)
- [`GET /v1/imports/{batch_id}`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fimports%2F%7Bbatch_id%7D)
- [`kadr.import_applicants`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.import_applicants)
- [`kadr.list_duplicate_candidates`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.list_duplicate_candidates)

[Interactive chapter](../../explore.html?lang=en#guide/import-candidates) · [All features](features.md)

<a id="topic-browser-profiles"></a>

## Capture a profile from a browser

<p align="center"><img src="../figures/guide-browser-profiles.svg" alt="Capture a profile from a browser" width="496"></p>

Use the Resana browser extension on an authorized LinkedIn or X profile. Saving requires a compatible companion service, a paired browser and Kadr import access.

### Steps

1. In Browser companion settings, pair this browser when available.
2. Open Resana on the profile, review the extracted details, then select Kadr, an open job and Add.

### Worked example

A sourcer has permission to save a designer’s public profile to the open UX Researcher job. She checks the profile in the paired browser and selects Kadr as the destination.

Look for the application under UX Researcher before adding it again. The saved profile alone gives no permission to send a message.

### Check the result

X capture excludes timeline posts. Capturing a profile grants no permission to contact its owner. If pairing is unavailable on your Resana, use an authorized file import instead.

> **Field note**
>
> A tab left open on another profile can send the wrong person to a job. Compare the name and source address in the preview before selecting Add.

### Related API operations and tools

- [`POST /v1/candidates/lookup`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fcandidates%2Flookup)
- [`POST /v1/jobs/{job_id}/applications`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fjobs%2F%7Bjob_id%7D%2Fapplications)
- [`kadr.list_open_roles`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.list_open_roles)
- [`kadr.import_candidate`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.import_candidate)

[Interactive chapter](../../explore.html?lang=en#guide/browser-profiles) · [All features](features.md)

<a id="topic-interview-scorecards"></a>

## Submit an interview scorecard

<p align="center"><img src="../figures/guide-interview-scorecards.svg" alt="Submit an interview scorecard" width="496"></p>

Go to Interviews and open an interview assigned to you under the items waiting for feedback.

### Steps

1. Open the scorecard and review the interview kit.
2. Rate each attribute from 1 to 4, citing concrete evidence for a 1 or 4.
3. Choose an overall recommendation and submit.

### Worked example

Sara rates troubleshooting 4 out of 4 after Leila isolates a failed relay and verifies the repair with a meter. She records those two observations and her recommendation.

After submitting, Sara can compare available panel feedback in the debrief. Her own scorecard should still show the evidence for the 4.

### Check the result

Other panelists’ scorecards remain hidden until you submit yours. Check the edit deadline on your scorecard and open the debrief to read the available feedback.

> **Field note**
>
> For an extreme rating, quote the action you observed and its outcome. A label such as “strong” gives the next reviewer little to evaluate.

### Related API operations and tools

- [`POST /v1/interviews/{interview_id}/scorecards`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Finterviews%2F%7Binterview_id%7D%2Fscorecards)
- [`GET /v1/applications/{application_id}/debrief`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fapplications%2F%7Bapplication_id%7D%2Fdebrief)
- [`kadr.submit_scorecard`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=critical+kadr.submit_scorecard)
- [`kadr.get_debrief`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_debrief)

[Interactive chapter](../../explore.html?lang=en#guide/interview-scorecards) · [All features](features.md)

<a id="topic-offer-approval"></a>

## Approve and send an offer

<p align="center"><img src="../figures/guide-offer-approval.svg" alt="Approve and send an offer" width="496"></p>

An offer manager starts from a candidate’s pipeline application. Open the saved proposal in Offers. Only assigned approvers can decide on it.

### Steps

1. Check monthly pay, start date, benefits and the letter.
2. Send the draft for approval.
3. Once approved, review the recipient and choose Send to the candidate.

### Worked example

The hiring manager agreed to a 1 May start for the logistics lead, but the draft letter says 15 May. Reza corrects the letter before requesting approval.

Compare the start date in the preview and the offer record. The assigned approver should see the corrected proposal. Sending it to the candidate is a separate decision.

### Check the result

Sending contacts the candidate through the configured service. For an answer received outside Kadr, record acceptance or decline with the source of the answer. Withdrawal can also notify the candidate.

> **Field note**
>
> When pay changes after review, compare the letter and approved figures again. Stop before sending if they describe different offers.

### Related API operations and tools

- [`GET /v1/offers/{offer_id}/preview`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Foffers%2F%7Boffer_id%7D%2Fpreview)
- [`POST /v1/offers/{offer_id}/submit`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Foffers%2F%7Boffer_id%7D%2Fsubmit)
- [`GET /v1/offers/{offer_id}`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Foffers%2F%7Boffer_id%7D)
- [`kadr.get_offer`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_offer)
- [`kadr.submit_offer`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.submit_offer)

[Interactive chapter](../../explore.html?lang=en#guide/offer-approval) · [All features](features.md)

<a id="topic-careers-site"></a>

## Build the careers site

<p align="center"><img src="../figures/guide-careers-site.svg" alt="Build the careers site" width="496"></p>

Open Careers site. Recruiters can prepare a draft. An owner or admin publishes it on the configured careers service.

### Steps

1. Choose the editing language and add a headline, introduction and benefits.
2. Arrange the open roles and questions sections.
3. Save the draft and inspect Private preview before publishing.

### Worked example

The design team replaces an old benefits paragraph with a mentoring program on the English careers page. Yas saves the draft and opens Private preview.

The mentoring paragraph should appear in preview. Until an owner or administrator publishes, the public page should keep its former wording.

### Check the result

Publishing creates a public version. Restore a previous version from the history if needed. A custom domain stays pending until its DNS records are verified.

> **Field note**
>
> Before making a draft public, open the preview in each language you maintain. Check that the role titles and benefits refer to the correct location.

### Related API operations and tools

- [`PUT /v1/careers-site`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=put+%2Fv1%2Fcareers-site)
- [`POST /v1/careers-site/preview`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=post+%2Fv1%2Fcareers-site%2Fpreview)
- [`GET /v1/careers-site/versions`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=api&item=get+%2Fv1%2Fcareers-site%2Fversions)
- [`kadr.get_careers_site`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=read+kadr.get_careers_site)
- [`kadr.update_careers_site`](../../../apps/web/public/reference/index.html?lang=en&product=kadr&section=tools&item=write+kadr.update_careers_site)

[Interactive chapter](../../explore.html?lang=en#guide/careers-site) · [All features](features.md)

<a id="topic-screening-quota"></a>

## Plan a screening batch

<p align="center"><img src="../figures/guide-screening-quota.svg" alt="Plan a screening batch" width="496"></p>

Select Kadr in the organization’s billing page in Core. Count the applications you want to screen. Free includes 100 screenings per calendar month, Team 1,000 and Growth 5,000.

### Steps

1. Compare the batch with both completed and reserved usage.
2. If 99 of 100 are accounted for, only one new screening fits.
3. With more work queued, wait for a release, reduce the batch or review an upgrade.

### Worked example

On the Free plan, 92 screenings have finished and five more are reserved this month. A recruiter wants to screen six additional applications.

Only three of the six fit within 100. If a reservation is released, check the new balance before starting any of the remaining three.

### Check the result

Check the remaining allowance after the job finishes. An upgrade keeps this month’s consumption. With 100 used, the Team plan leaves 900 for this month.

> **Field note**
>
> A second browser tab may already hold the last slot. Check the original screening request before retrying the batch.

[Interactive chapter](../../explore.html?lang=en#guide/screening-quota) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)
