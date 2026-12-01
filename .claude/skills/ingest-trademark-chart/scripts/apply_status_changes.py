#!/usr/bin/env python3
"""Apply the in-force chart's statuses to every case, appending a dated history entry.

    python3 .claude/skills/ingest-trademark-chart/scripts/apply_status_changes.py [--dry-run]

Run AFTER import_sources.py, so data/trademarks.json already holds the new
chart. Compare the number it reports against case_impact.py's prediction and
investigate any difference before accepting the result.

Changes ONLY the trademark status and the application/registration numbers, and
appends a history entry. Never touches the match classification -- a
registration does not make a title match stronger or weaker -- nor evidence,
review status, screenshot, price, title or case number.

A case can also change here for a reason that is NOT in the chart: re-resolving
every case against the current collision rule can correct a stale value a case
has carried since before that rule existed. That happened to seven Ashley cases
on 2026-11-25. Such a change is legitimate, but it is NOT a chart change and its
history entry must not say it was. This script flags any case whose chart row is
unchanged from what the case already recorded, so those can be written up
separately and honestly.
"""
import argparse, collections, datetime, json, pathlib, sys, zoneinfo

REPO = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "scripts"))
import crawl_sites as C             # noqa: E402

PHX = zoneinfo.ZoneInfo("America/Phoenix")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stamp")
    a = ap.parse_args()
    stamp = a.stamp or datetime.datetime.now(PHX).strftime("%Y-%m-%d %H:%M %Z (America/Phoenix)")

    tm = json.loads((REPO / "data" / "trademarks.json").read_text())
    source, recs = tm["source_file"], tm["records"]
    best = {}
    for r in recs:
        if not r.get("trademark"):
            continue
        k = C.normalize(C.match_name(r["trademark"]))
        if k not in best or C._enforceability(r) < C._enforceability(best[k]):
            best[k] = r

    db = json.loads((REPO / "cases" / "cases.json").read_text())
    by_no = {r["case_number"]: r for r in db["cases"]}
    changed, collision_only = [], []

    for row in db["cases"]:
        cn = row["case_number"]
        p = REPO / "cases" / cn / "case.json"
        d = json.loads(p.read_text())
        rec = best.get(C.normalize(C.match_name(d["matched_trademark"])))
        if rec is None:
            continue
        new_cat = rec.get("status_category") or "(no status)"
        old_cat = d["trademark_status"]
        if new_cat == old_cat:
            continue

        # Did the chart row itself move, or is this case merely resolving to a
        # DIFFERENT row than it used to? The latter is our correction, not the
        # chart's change, and must be written up as such.
        was_as_written = d.get("trademark_status_as_written")
        chart_row_moved = str(rec.get("status")) != str(was_as_written)
        if not chart_row_moved:
            collision_only.append((cn, d["matched_trademark"], old_cat, new_cat))

        regdate = rec.get("registration_date")
        regdate = str(regdate)[:10] if regdate and str(regdate).upper() not in ("N/A", "NONE", "NYA", "") else None
        d["trademark_status"] = new_cat
        d["trademark_status_as_written"] = rec.get("status")
        d["trademark_application_or_registration_no"] = (
            f"App. Ser. No. {rec.get('app_ser_no') or 'none on chart'} "
            f"(Reg. No.: {rec.get('reg_no') or 'none on chart'})")
        if chart_row_moved:
            action = f"Chart status changed: {old_cat} -> {new_cat}"
            details = (
                f"The Master Trademark Filing Chart ({source}) moves \"{rec['trademark']}\" from {old_cat} "
                f"to {new_cat}. Registration number {rec.get('reg_no')}"
                + (f", registered {regdate}" if regdate else ", with no registration date on the chart")
                + f". Owner/breeder as the chart records it: {rec.get('owner_breeder')}. "
                  "Only the chart status and the application/registration numbers changed. The match "
                  "classification is untouched -- a registration does not make a title match any stronger "
                  "or weaker -- and no evidence, review status, screenshot, price, title or case number "
                  "was altered. This remains a potential lead for Francis Roses or counsel to review, not "
                  "a finding of infringement.")
        else:
            action = f"Chart status corrected: {old_cat} -> {new_cat} (NOT a change in the chart)"
            details = (
                f"CORRECTION OF OUR OWN RECORD. The chart row for \"{rec['trademark']}\" reads "
                f"{rec.get('status')!r}, which is what this case already recorded as the status as "
                f"written -- the chart did not move it. What changed is which chart row this case "
                f"resolves to, after re-reading every case against the current name-collision rule "
                f"(more enforceable row wins). VERIFY against the previous chart before relying on this "
                f"wording, and rewrite this entry if the cause turns out to be different.")
        d.setdefault("history", []).append({"date": stamp, "action": action, "details": details})
        if not a.dry_run:
            p.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
        by_no[cn]["trademark_status"] = new_cat
        changed.append((cn, d["matched_trademark"], old_cat, new_cat, rec.get("reg_no")))

    if not a.dry_run:
        (REPO / "cases" / "cases.json").write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n")

    print(f"{'DRY RUN: ' if a.dry_run else ''}{len(changed)} case(s) changed  [chart: {source}]\n")
    for c_ in sorted(changed):
        print("  %-16s %-26s %-12s -> %-12s reg=%s" % c_)
    if collision_only:
        print(f"\n*** {len(collision_only)} of those changed WITHOUT the chart row moving. ***")
        print("These are corrections of our own record, not chart changes. Their history entries say so,")
        print("but VERIFY the cause against the previous chart and rewrite them if it differs:")
        for cn, t, o, nw in collision_only:
            print("   %-16s %-26s %-12s -> %s" % (cn, t[:26], o, nw))
    print("\ncases by status:", dict(collections.Counter(r["trademark_status"] for r in db["cases"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
