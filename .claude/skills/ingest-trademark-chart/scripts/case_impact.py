#!/usr/bin/env python3
"""Predict which cases a new chart would change. Writes nothing.

    python3 .claude/skills/ingest-trademark-chart/scripts/case_impact.py <new.xlsx>

Run this BEFORE applying, and keep the number. apply_status_changes.py prints
what it actually changed; if the two differ, something is going on that the
chart alone does not explain, and it must be understood before any history
entry is written. On 2026-11-25 the prediction said 8 and the apply said 16:
one case was missed because its recorded chart name still carried a
parenthetical the chart had dropped, and seven more moved for a reason that had
nothing to do with that chart at all.
"""
import argparse, collections, json, pathlib, sys

REPO = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "scripts"))
import import_sources as I          # noqa: E402
import crawl_sites as C             # noqa: E402


def resolve(recs):
    """chart name -> the record matching takes, more enforceable row winning."""
    out = {}
    for r in recs:
        if not r.get("trademark"):
            continue
        k = C.normalize(C.match_name(r["trademark"]))
        if k not in out or C._enforceability(r) < C._enforceability(out[k]):
            out[k] = r
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("new_chart")
    a = ap.parse_args()

    best = resolve(I.parse_trademark_chart(pathlib.Path(a.new_chart)))
    rows = json.loads((REPO / "cases" / "cases.json").read_text())["cases"]

    would, unmatched = [], []
    for row in rows:
        d = json.loads((REPO / "cases" / row["case_number"] / "case.json").read_text())
        # Normalise through match_name: a recorded name carrying a parenthetical
        # the chart has since dropped will NOT match the plain name otherwise.
        rec = best.get(C.normalize(C.match_name(d["matched_trademark"])))
        if rec is None:
            unmatched.append((row["case_number"], d["matched_trademark"]))
            continue
        new_cat = rec.get("status_category") or "(no status)"
        if new_cat != row["trademark_status"]:
            would.append((row["case_number"], d["matched_trademark"], row["trademark_status"],
                          new_cat, rec.get("reg_no"), rec["trademark"]))

    print(f"PREDICTION: {len(would)} case(s) would change status\n")
    for cn, tm, old, new, reg, chart_tm in sorted(would):
        note = "" if tm == chart_tm else f"   [case records it as {tm!r}; chart now says {chart_tm!r}]"
        print("  %-16s %-26s %-12s -> %-12s reg=%s%s" % (cn, tm[:26], old, new, reg, note))

    print("\nby new status:", dict(collections.Counter(w[3] for w in would)) or "none")
    if unmatched:
        print(f"\nWARNING: {len(unmatched)} case(s) whose recorded chart name matches NOTHING in the")
        print("new chart. Investigate before applying -- a name may have been renamed or dropped:")
        for cn, tm in unmatched[:20]:
            print("   ", cn, "->", repr(tm))
    return 0


if __name__ == "__main__":
    sys.exit(main())
