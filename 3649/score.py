"""Score the guess corpus TSV: per kind, how many typos the lookup already
resolved, and of the rest how many got the right guess, none, or a wrong one.
Main has no guess, so every unresolved row there is "none"."""
import collections
import csv
import sys

rows = list(csv.DictReader(open(sys.argv[1]), delimiter="\t"))
by = collections.defaultdict(collections.Counter)
wrong = []
for r in rows:
    k = r["kind"]
    if r["resolved"]:
        by[k]["resolved, right" if r["resolved"].lower() == r["meant"].lower() or k == "absent" else "resolved, other app"] += 1
        continue
    if not r["guess"]:
        by[k]["no guess"] += 1
    elif k != "absent" and r["guess"].lower() == r["meant"].lower():
        by[k]["right guess"] += 1
    else:
        by[k]["wrong guess"] += 1
        wrong.append(r)
cols = ["resolved, right", "resolved, other app", "right guess", "no guess", "wrong guess"]
print("kind".ljust(10), *(c.rjust(20) for c in cols), "total".rjust(7))
tot = collections.Counter()
for k in sorted(by):
    tot.update(by[k])
    print(k.ljust(10), *(str(by[k][c]).rjust(20) for c in cols), str(sum(by[k].values())).rjust(7))
print("all".ljust(10), *(str(tot[c]).rjust(20) for c in cols), str(sum(tot.values())).rjust(7))
print(f"\n{len(wrong)} wrong guesses:")
for r in wrong:
    print(f"  {r['kind']:9} {r['query']!r} meant {r['meant']!r} -> {r['guess']!r}")
