"""Independent pair enumeration and exact checks. Run after run.py; no external data."""
import csv
from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations, permutations, product
from math import isclose
from pathlib import Path
from statistics import mean, pvariance
import sys

ROOT = Path(__file__).resolve().parents[2]


def rows(path):
    with path.open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src, delimiter="\t"))


def check(ok, *msg):
    if not ok:
        raise ValueError(msg)


def close(x, y):
    check(isclose(float(x), float(y), abs_tol=1e-8, rel_tol=1e-10), x, y)


def inputs():
    # Ignore places.names. Select from individual UD tokens.
    names = defaultdict(set)
    for t in rows(ROOT / "data/birchbark/tokens.tsv"):
        if "NameType=Giv" in t["features"].split("|"):
            names[t["id"]].add(t["lemma"])
    dates = {d["id"]: d["date"] for d in rows(ROOT / "data/documents.tsv")
             if d["city"] == "Новгород"}
    return [(p["id"], (p["site"], dates[p["id"]]), p["estate"], names[p["id"]])
            for p in rows(ROOT / "data/birchbark/places.tsv")
            if p["id"] in dates and p["estate"] and p["site"] and names[p["id"]]]


def recompute(data, record, detail):
    mode = record["case"].split("/")[0]
    name = record.get("lemma") or None
    exclude = record.get("site"), record.get("estate")
    ids = set(record.get("members", "").split("|"))
    by = defaultdict(list)
    for uid, (site, date), estate, original in data:
        if uid in ids or ((site, estate) == exclude and
                          (mode != "cell" or date == record["date"]) and mode != "component"):
            continue
        if mode == "whole" and name in original:
            continue
        remaining = original - {name} if name in original else original
        if remaining or mode == "fixed":
            by[site, date].append((uid, estate, remaining))
    den = 0
    count = hits = 0
    exp = Fraction(0)
    pairs, groups, cells = [], {}, {}
    for (site, date), docs in by.items():
        if len({r[1] for r in docs}) < 2:
            continue
        den += len(docs)
        total = same = named = observed = 0
        inside, internal = Counter(), Counter()
        for (i, a, ni), (j, b, nj) in combinations(docs, 2):
            total += 1
            same += a == b
            if detail and a == b:
                inside[a] += 1
            if ni.isdisjoint(nj):
                continue
            named += 1
            observed += a == b
            if detail:
                if a == b:
                    internal[a] += 1
                pairs.append((i, j, date, site, a, b, "|".join(sorted(ni & nj))))
        if detail:
            for label, n in Counter(x[1] for x in docs).items():
                cells[site, label, date] = n, internal[label], Fraction(inside[label]*named, total)
        exp += Fraction(same*named, total)
        count += named
        hits += observed
        groups[site, date] = (len(docs), total, same, named, observed)
    for key, value in (("docs", den), ("blocks", len(groups)), ("pairs", count), ("O", hits),
                       ("E", exp), ("excess", hits-exp), ("ratio", hits/exp),
                       ("pp", 100*(hits-exp)/count)):
        close(record[key], value)
    return pairs, groups, cells


def verify_contributions(record, cells, outputs):
    yards = defaultdict(lambda: [0, 0, Fraction(0)])
    for (s, y, d), values in cells.items():
        for i, v in enumerate(values):
            yards[s, y][i] += v
    for name, prefix, parts in (("cells", "largest_cell_", cells), ("by_yard", "largest_", yards)):
        lookup = outputs[name][record["case"]]
        check(parts.keys() == lookup.keys(), record["case"], name)
        for key, (n, o, e) in parts.items():
            row = lookup[key]
            close(n, row["docs"])
            close(o, row["O"])
            close(e, row["E"])
            close(o-e, row["excess"])
            close(o/int(record["O"]), row["O_share"])
            close(float(o-e)/float(record["excess"]), row["excess_share"])
        maximum = max(v[0] for v in parts.values())
        winners = sorted(k for k in parts if parts[k][0] == maximum)
        col = "largest_cell" if name == "cells" else "largest_yard"
        check(record[col] == "|".join("/".join(k) for k in winners), name, record["case"])
        for k in ("docs", "O", "E", "excess", "O_share", "excess_share"):
            for key, value in zip(winners, record[prefix+k].split("|"), strict=True):
                close(lookup[key][k], value)


def tiny_graphs():
    # Only import the implementation for these unit tests, after independent checks.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run
    for labels, edges in [
        ("AB", []), ("AB", [(0, 1)]), ("AAB", [(0, 1), (0, 2)]),
        ("AABC", [(0, 1), (2, 3)]), ("AAABB", [(0, 1), (1, 2), (3, 4)]),
        ("AABBCC", [(0, 1), (2, 3), (0, 2), (4, 5), (1, 3)]),
        ("AAABBCD", list(combinations(range(7), 2)))
    ]:
        b = run.Block(list(labels), Counter(labels), dict.fromkeys(edges))
        terms = run.null_terms(b)
        draws = [sum(z[i] == z[j] for i, j in edges) for z in permutations(labels)]
        close(terms["E"], mean(draws))
        close(terms["var0"], pvariance(draws))
    toy = [run.Doc(str(i), s, y, d, frozenset(ns), "") for i, (s, y, d, ns) in enumerate([
        ("S", "A", "1", "ab"), ("S", "A", "1", "ba"), ("S", "B", "1", "c"),
        ("X", "A", "1", "a"), ("X", "B", "1", "a"),
        ("S", "A", "2", "a"), ("S", "C", "2", "d")])]
    blocks = run.build(toy, lemma="a")
    check(list(blocks) == [("1", "S")] and blocks["1", "S"].edges == {(0, 1): "b"},
          "Last name removed, multi-name pair or strata")
    close(run.null_terms(blocks["1", "S"])["E"], 1/3)
    check(list(run.build(toy, yard=("S", "A"))) == [("1", "X")], "Estate across sites")
    check(run.ratio(0, 0) is None, "zero background")


def verify(out):
    data = inputs()
    counts = Counter()
    seen = defaultdict(set)
    for i, block, estate, names in data:
        seen[block].add(estate)
    active = [(i, b, e, n) for i, b, e, n in data if len(seen[b]) >= 2]
    for i, b, e, n in active:
        counts.update(n)
    frequent = {x for x in counts if counts[x] >= 5}
    estates = {(b[0], e) for i, b, e, n in active}
    expected = {"base"} | {"estate/" + "/".join(y) for y in estates}
    expected.update("lemma/" + x for x in frequent)
    pairs, blocks = defaultdict(list), defaultdict(dict)
    for r in rows(out / "pairs.tsv"):
        pairs[r["case"]].append(tuple(r[k] for k in
            "first second period site estate1 estate2 names".split()))
    for r in rows(out / "blocks.tsv"):
        blocks[r["case"]][r["site"], r["date"]] = tuple(
            int(r[k]) for k in "docs all_pairs all_same pairs O".split())
    outputs = {}
    for name in ("cells", "by_yard"):
        outputs[name] = defaultdict(dict)
        for r in rows(out / (name + ".tsv")):
            key = (r["site"], r["estate"]) + ((r["date"],) if name == "cells" else ())
            check(key not in outputs[name][r["case"]], name, key)
            outputs[name][r["case"]][key] = r
    for table in ("main", "all_lemmas", "whole_docs", "fixed_docs", "joint",
                  "leave_cell", "components"):
        records = rows(out / (table + ".tsv"))
        check(len({r["case"] for r in records}) == len(records), "duplicate case", table)
        if table == "main":
            check({r["case"] for r in records} == expected == set(pairs) == set(blocks),
                  "coverage")
        if table == "joint":
            check({((r["site"], r["estate"]), r["lemma"]) for r in records}
                  == set(product(estates, frequent)), "joint coverage")
        if table in ("all_lemmas", "whole_docs", "fixed_docs"):
            check({r["lemma"] for r in records} ==
                  (set(counts) if table == "all_lemmas" else frequent), table)
        for r in records:
            case = r["case"]
            if r.get("lemma"):
                close(r["df"], counts[r["lemma"]])
            p, b, c = recompute(data, r, table == "main")
            if table == "main":
                check(p == pairs[case] and b == blocks[case], "details", case)
                verify_contributions(r, c, outputs)
                if r.get("B"):
                    close(r["p_ge"], (int(r["hits"])+1)/(int(r["B"])+1))
        print(table, len(records), "OK")
    for row in rows(out / "periods.tsv"):
        case, period = row["case"], row["period"]
        keys = case.split("/")
        if keys[0] == "estate":
            row.update(site=keys[1], estate=keys[2])
        elif keys[0] == "lemma":
            row.update(lemma=keys[1])
        subset = [r for r in data if (r[1][1] == period if period != "other"
                  else r[1][1] not in ("1180-1200", "1360-1380"))]
        recompute(subset, row, False)
    print("Period splits and all contributions OK")
    check(("1009", "1045", "1140-1160", "Троицкий", "Ж", "Ж", "Сновидъ")
          in pairs["lemma/Лука"], "Double name")
    tiny_graphs()
    print("Pair details, block denominators, exact rational means and small permutations OK")


if __name__ == "__main__":
    verify(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("yard-results"))
