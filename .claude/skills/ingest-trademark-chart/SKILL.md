---
name: ingest-trademark-chart
description: Ingest a new or updated Master Trademark Filing Chart from the user (typically from Damon, uploaded as an .xlsx usually named like 93000_Master_Trademark_Filing_Chart_N.xlsx), diff it against the chart currently in force, apply the changes to the trademark records and every affected case, log the ingestion, and have it take effect from the next scheduled run. Use this whenever the user uploads a trademark chart, or says they have a new/updated chart, updated statuses, newly registered trademarks, or "a new list from Damon" -- even if they do not say the word skill, name this skill, or spell out every step. Do NOT use it for the known-sites/infringements spreadsheet, which is a different source file, and do NOT use it for a read-only question about what the chart already says (that is check-rose-names).
---

# Ingest an Updated Master Trademark Filing Chart

The user receives a revised chart from Damon every week or two and wants the
same thing each time: **tell me what changed, then make it real from the next
run.** They said so on 2026-12-01 when asking for this skill: *"we need to see
what changed and have it reflect in the next scheduled run."*

Follow `CLAUDE.md` throughout -- it governs, and this skill never overrides it.

## The one rule that matters most

**Report what the chart actually changed, and never attribute anything else to
it.** On 2026-11-25 an ingestion moved 16 cases, and 7 of them had moved for a
completely different reason (a name-collision rule added weeks earlier finally
being re-applied). A first draft of those 7 history entries blamed the new
chart. That was false and was caught only because the numbers did not match the
prediction. **Compare your case-impact prediction against what actually
changed, and investigate every discrepancy before writing a single history
entry.**

## Steps

### 1. Put the upload somewhere safe and diff it first. Write nothing yet.

Copy the upload into its own empty scratchpad directory -- never run anything
from inside it -- and diff before touching `data/`:

    python3 .claude/skills/ingest-trademark-chart/scripts/diff_chart.py <new.xlsx>

It compares against the chart currently in force (whatever
`data/trademarks.json` names as its `source_file`) using **`import_sources.py`'s
own parser**, not a hand-rolled one, so the record counts match what ingestion
would actually store. Reading the raw sheet from row 2 instead gives a different
and wrong answer -- the importer starts at row 3 and skips breeder-header rows.

It reports: records in/out, names added, names removed, every field that moved
on every common name, status tallies, Needs Review changes keyed **by name**
(not by row -- inserting a row shifts every row number below it and makes
unchanged flags look new), malformed registration numbers, Registered rows with
no registration date, and duplicate names with how the collision resolves.

### 2. Work out the case impact BEFORE applying, and write the prediction down.

    python3 .claude/skills/ingest-trademark-chart/scripts/case_impact.py <new.xlsx>

Match on the **normalised** chart name through `crawl_sites.match_name` and
`normalize`, exactly as the crawler does, or you will miss cases. A case whose
`matched_trademark` still carries an old parenthetical (`Circle of Life (refile
new application)`) does **not** normalise to the plain name -- that is how the
2026-11-25 prediction missed one.

### 3. Tell the user what changed, before applying.

Lead with what moved to Registered and which cases that touches. Also surface,
every time: names added or removed, duplicates, malformed registration numbers,
Registered rows missing a registration date, and anything still uncorrected
from previous charts. The user forwards these to Damon.

If they asked only to see the diff, **stop here**. If they asked for it to take
effect (the usual ask), carry on.

### 4. File the chart under the INGESTION date, not a future one.

    data/sources/YYYY-MM-DD_MasterTrademarkFilingChart.xlsx

The date is today, in America/Phoenix -- the day it was ingested. A file dated
in the future misstates the record. If today's scheduled run has already gone
out, it takes effect from the next one, which is what "reflect in the next run"
means. Never delete or overwrite a prior dated chart. Then:

    python3 scripts/import_sources.py

### 5. Apply status changes to cases, and verify the count against your prediction.

    python3 .claude/skills/ingest-trademark-chart/scripts/apply_status_changes.py

Each changed case gets its new status, its registration/application numbers, and
a dated history entry naming the chart file, the registration number and date,
and the owner/breeder. **The match classification is never touched** -- a
registration does not make a title match stronger or weaker. Nothing else about
a case changes: not evidence, review status, screenshot, price, title or number.

**If the number of changed cases does not equal your prediction, stop and find
out why before writing anything.** A difference is information, and it has been
wrong in both directions: a case missed by the prediction, and cases changing
for reasons the chart had nothing to do with.

### 6. Log it in `dashboard/DATA_SOURCES.md`.

Append a row to the trademark-chart table recording: the original filename, the
record count, every status change with registration numbers and dates, names
added/removed, duplicates, the case impact by case number, the Registered-case
total before and after, and which known data problems are still outstanding.
This log is how a future session reconstructs what the chart said on a date.

### 7. Rebuild the dashboard; ask before publishing.

    python3 scripts/generate_dashboard.py
    python3 scripts/generate_dashboard_html.py

Then **grep `dashboard/index.html` for the new chart filename and a new
registration number** to confirm they are really in it -- a publish succeeding
does not mean the content is current.

Publishing the artifact outside the scheduled run needs the user's go-ahead
(`CLAUDE.md`, 2026-10-01). The next 6:00 AM run republishes it anyway, so
say that and offer; do not publish unasked.

### 8. Commit and push. Do not generate a PDF.

Commit `data/`, `cases/` and `dashboard/`. The ingestion is not a monitoring run
and gets no report of its own -- the changes show up in the next scheduled run's
report.

## Things that have actually gone wrong here

- **Attributing non-chart changes to the chart** (2026-11-25). See the rule above.
- **Predicting case impact on the raw name** and missing a case whose recorded
  chart name carries a parenthetical the chart has since dropped.
- **Diffing Needs Review by (name, row)** -- two inserted rows made 79 unchanged
  flags look new. Key by name.
- **Reading the sheet from row 2.** The importer starts at row 3.
- **Dating the file in the future** so it would "apply tomorrow." Date it today;
  the next run picks it up because it is the newest file by filename date.
- **A chart row renamed rather than removed.** `Circle of Life (refile new
  application)` became `Circle of Life` when the refile registered, which reads
  as one name removed and one added unless you look at the docket and serial.
  It also created a real duplicate: two rows, one Abandoned and one Registered.
  The matcher takes the more enforceable row; both stay flagged Needs Review.

## What this skill never does

- Never edits Damon's wording. His spelling, typos and malformed numbers are
  preserved exactly and flagged for a human. A registration number is what
  counsel quotes; tidying one silently is not Rose Watch's to do.
- Never changes a match classification, review status, case number, screenshot
  or any evidence field.
- Never creates or deletes cases. New matches come from the next crawl.
- Never touches the known-sites roster or the Routines.
- Never reports a status change as a finding of infringement. Status travels
  with every case so a To Be Filed match never reads as an enforceable one.
