#!/usr/bin/env python3
"""Diff a new Master Trademark Filing Chart against the one currently in force.

    python3 .claude/skills/ingest-trademark-chart/scripts/diff_chart.py <new.xlsx>

Writes nothing. Parses BOTH files with import_sources.parse_trademark_chart --
the importer's own parser -- so the record counts are the ones ingestion would
actually store. Reading the raw sheet from row 2 gives a different, wrong answer:
the importer starts at row 3 and skips breeder-section-header rows.
"""
import argparse, collections, pathlib, sys

REPO = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "scripts"))
import import_sources as I          # noqa: E402
import crawl_sites as C             # noqa: E402

FIELDS = ["docket_no", "link", "status", "reg_no", "app_ser_no", "first_use_date", "goods",
          "eu_reg_no", "filing_date", "registration_date", "next_action", "owner_breeder",
          "party_selling"]


def current_chart():
    import json
    d = json.loads((REPO / "data" / "trademarks.json").read_text())
    return REPO / "data" / "sources" / d["source_file"]


def clean_reg(v):
    if v is None:
        return False
    t = str(v).replace(" ", " ").strip().replace(",", "")
    return t.isdigit() and len(t) >= 5


def by_name(recs):
    d = {}
    for r in recs:
        if r.get("trademark"):
            d.setdefault(r["trademark"].strip(), []).append(r)
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("new_chart")
    ap.add_argument("--against", help="chart to compare with (default: the one in force)")
    a = ap.parse_args()

    new_path = pathlib.Path(a.new_chart)
    cur_path = pathlib.Path(a.against) if a.against else current_chart()
    print(f"new     : {new_path.name}")
    print(f"against : {cur_path.name}\n")

    n, c = I.parse_trademark_chart(new_path), I.parse_trademark_chart(cur_path)
    print(f"records: new={len(n)} current={len(c)}")
    N, C_ = by_name(n), by_name(c)
    added, removed = sorted(set(N) - set(C_)), sorted(set(C_) - set(N))
    print(f"ADDED   ({len(added)}): {added or 'none'}")
    print(f"REMOVED ({len(removed)}): {removed or 'none'}")
    if added and removed:
        print("  NOTE: a RENAMED row reads as one added and one removed. Compare docket and")
        print("        serial numbers before calling either one new.")

    print("\nstatus category  new:", dict(collections.Counter(r.get("status_category") or "(uncat)" for r in n)))
    print("status category  cur:", dict(collections.Counter(r.get("status_category") or "(uncat)" for r in c)))

    changed = {}
    for tm in sorted(set(N) & set(C_)):
        if len(N[tm]) != 1 or len(C_[tm]) != 1:
            for nn, cc in zip(N[tm], C_[tm]):
                for f in FIELDS:
                    if str(nn.get(f)) != str(cc.get(f)):
                        changed.setdefault(f"{tm} [row {nn['source_row']}]", []).append((f, cc.get(f), nn.get(f)))
            continue
        nn, cc = N[tm][0], C_[tm][0]
        for f in FIELDS:
            if str(nn.get(f)) != str(cc.get(f)):
                changed.setdefault(tm, []).append((f, cc.get(f), nn.get(f)))

    print(f"\nnames with any field changed: {len(changed)}")
    print("fields that moved:", dict(collections.Counter(f for v in changed.values() for f, _, _ in v)))
    for tm, ch in changed.items():
        print(f"\n== {tm}")
        for f, old, new in ch:
            print("     %-18s %r  ->  %r" % (f, old, new))

    # Needs Review keyed BY NAME. Keying by (name, row) makes every row below an
    # insertion look newly flagged -- 79 false positives on 2026-11-25.
    def flags(recs):
        d = {}
        for r in recs:
            if r["needs_review"]:
                d.setdefault(r.get("trademark"), []).extend(r["needs_review_reasons"])
        return d
    fn, fc = flags(n), flags(c)
    print(f"\nNeeds Review: new={len(fn)} current={len(fc)}")
    for k in sorted(set(fn) - set(fc), key=str):
        print(f"  NEWLY FLAGGED {k!r}")
        for r in fn[k]:
            print("      -", r)
    for k in sorted(set(fc) - set(fn), key=str):
        print(f"  NO LONGER FLAGGED {k!r}")

    print("\nRegistered rows whose registration number is not a plain number:")
    bad = [r for r in n if str(r.get("status")).strip() == "Registered" and not clean_reg(r.get("reg_no"))]
    for r in bad:
        print("  row %-4s %-28s reg=%r" % (r["source_row"], r["trademark"], r["reg_no"]))
    print(f"  ({len(bad)})")

    print("Registered rows with no registration date:")
    nd = [r for r in n if str(r.get("status")).strip() == "Registered"
          and str(r.get("registration_date")).upper() in ("NONE", "N/A", "NYA", "")]
    for r in nd:
        print("  row %-4s %-28s regdate=%r reg=%r" % (r["source_row"], r["trademark"],
                                                      r["registration_date"], r["reg_no"]))
    print(f"  ({len(nd)})")

    print("\nName collisions (several rows reducing to one matchable name):")
    keys = collections.Counter(C.normalize(C.match_name(r["trademark"])) for r in n if r.get("trademark"))
    any_dupe = False
    for k, v in keys.items():
        if v > 1:
            any_dupe = True
            rows = [r for r in n if r.get("trademark") and C.normalize(C.match_name(r["trademark"])) == k]
            win = min(rows, key=C._enforceability)
            print(f"  {k!r} x{v} -> matches resolve to {win['trademark']!r} ({win['status']})")
            for r in rows:
                print("        row %-4s %-44r %s" % (r["source_row"], r["trademark"], r["status"]))
    if not any_dupe:
        print("  none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
