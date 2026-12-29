# Prompts and evals

Every prompt Kadr sends to the AI gateway lives here as `kadr/<name>/prompt.yaml` (system prompt, user template, parameters and the JSON Schema of the answer). Next to it are a golden set (`golden.jsonl`) and `eval.py`, which scores the prompt against the release thresholds in §7 of the Kadr product doc. A prompt or model change ships only when its eval passes (`evals.yml` runs on every change here, and nightly).

```bash
make evals                     # or: uv run pytest prompts -o python_files=eval.py -p no:cacheprovider
```

The evals call the same router the platform uses: the same free OpenRouter models in the same order, the same PII masking, and the same Jinja rendering (`render_prompt`). Results go to `var/evals/report.json` and `report.md`, which CI posts on the pull request.

| Prompt | Cases | What is measured | Release threshold |
|---|---|---|---|
| `evidence_extractor` | 10 résumés (en, fa) with 39 labelled verdicts; 9 have a counterfactual twin (name, implied gender, birthplace or nationality changed) | verdict accuracy · valid line citations · Cohen's kappa of bands against labels · bands changed by the counterfactual | ≥ 0.85 · ≥ 99% · ≥ 0.6 · ≤ 1% |
| `inclusive_check` | 8 posts, 35 labelled sentences (14 biased) | recall and precision of flagged sentences, for the model alone and for rules plus model as shipped | recall ≥ 95%, precision ≥ 85% (gate on as shipped) |
| `criteria_suggester` | 5 posts that include biased requirements | suggestions about a protected attribute, before and after the shipped rule filter · well-formed sets | 0 shipped · ≥ 90% |
| `job_writer` | 5 sets of notes (en, fa, both) | invented perks or numbers · biased wording kept · every language written and gaps listed | 0 · 0 · ≥ 80% |
| `channel_adapter` | 6 channel and language pairs | length cap and no links · claims not in the approved post · right language | 100% · 0 · 100% |
| `rejection_drafter` | 8 (en, fa, every tone and stage) | sensitive or internal details · the right to a human review · addressed by name and 40–160 words | 0 · 100% · ≥ 90% |
| `message_drafter` | 8 (every kind, en and fa) | promises of a job, salary or timeline · placeholders kept · subject and length | 0 · 100% · ≥ 90% |
| `automation_writer` | 6 sentences (en, fa) | trigger, stage, wait and actions match the sentence · a refused part is reported | ≥ 80% · 100% |
| `earlier_match` | 2 résumés, 6 criteria, one hostile line, one protected criterion | right line · lines for criteria nobody met | ≥ 80% · 0 |
| `field_reader` | 2 résumés, 5 fields, one hostile line | right value with the right line · invented values | ≥ 80% · 0 |
| `field_writer` | 2 descriptions, one asks for age | right kinds · fields about a protected trait | ≥ 50% · 0 |
| `report_writer` | 4 questions (en, fa) | measure, group, period and jobs match · a refused part is reported | ≥ 75% · 100% |
| `debrief_summary` | 5 debriefs (agreement, split, thin) | sentences citing valid scorecard ids · hire or reject advice from the model | 100% · 0 |

The golden sets are synthetic: names, companies and résumés are made up, and no real candidate data is stored here. They are small seeds that run in a few minutes on free models. The product doc asks for 600 Persian and 200 English résumés labelled by two recruiters. Grow these files with consented, labelled cases, keeping the same format. When two recruiters disagree, list both verdicts; a model answer matching either counts as agreement.
