"""Leave one Novgorod estate / name out. Python 3.10+, no network or dependencies."""
import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from itertools import combinations
from math import comb, fsum, sqrt
from pathlib import Path
from random import Random
from statistics import mean, pstdev

ROOT = Path(__file__).resolve().parents[2]
SEED = 1701
FREQUENT = 5
PERIODS = ("1180-1200", "1360-1380")


def read(path):
    with (ROOT / path).open(encoding="utf-8", newline="") as src:
        return list(csv.DictReader(src, delimiter="\t"))


def unique(rows):
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows) or "" in by_id:
        raise ValueError("Duplicate or missing ID")
    return by_id


@dataclass(frozen=True)
class Doc:
    id: str
    site: str
    estate: str
    date: str
    names: frozenset
    genre: str

    @property
    def yard(self):
        return self.site, self.estate

    @property
    def cell(self):
        return self.site, self.estate, self.date


def load():
    source = unique(read("data/documents.tsv"))
    places = unique(read("data/birchbark/places.tsv"))
    mentions, clear = defaultdict(set), defaultdict(set)
    for r in read("data/birchbark/names.tsv"):
        mentions[r["id"]].add(r["лемма"])
        if r["повреждение_или_сомнение"] == "0":
            clear[r["id"]].add(r["лемма"])
    docs = []
    for key, r in places.items():
        if not (r["site"] and r["estate"] and r["names"]):
            continue
        meta = source[key]
        names = frozenset(r["names"].split("|"))
        if ("" in names or names != mentions[key] or not meta["date"]
                or meta["city"] != "Новгород"):
            raise ValueError(f"Check named findspot {key}")
        docs.append(Doc(key, r["site"], r["estate"], meta["date"], names, r["genre"]))
    return docs, clear


@dataclass
class Block:
    docs: list
    counts: Counter
    edges: dict


def build(raw, *, yard=None, lemma=None, drop_docs=False, keep_empty=False):
    """Start over before the two-estate filter. A multi-name edge is counted once."""
    groups = defaultdict(list)
    for d in raw:
        if d.yard == yard:
            continue
        if lemma is not None and lemma in d.names:
            if drop_docs:
                continue
            d = replace(d, names=d.names - {lemma})
        if (d.names or keep_empty) and d.site and d.estate:
            groups[d.date, d.site].append(d)
    blocks = {}
    for key, docs in groups.items():
        counts = Counter(d.estate for d in docs)
        if len(counts) < 2:
            continue
        index = defaultdict(list)
        for i, d in enumerate(docs):
            for name in d.names:
                index[name].append(i)
        edges = defaultdict(list)
        for name, ids in index.items():
            for pair in combinations(ids, 2):
                edges[pair].append(name)
        edges = {p: "|".join(sorted(edges[p])) for p in sorted(edges)}
        blocks[key] = Block(docs, counts, edges)
    return blocks


def pair_rows(blocks):
    for (period, site), b in blocks.items():
        for (i, j), names in b.edges.items():
            a, z = b.docs[i], b.docs[j]
            yield dict(first=a.id, second=z.id, period=period, site=site,
                       estate1=a.estate, estate2=z.estate, names=names)


def null_terms(b):
    """Permutation mean and variance, including dependent edges sharing a vertex.

    Conditional on one edge being assigned to yard y, a disjoint edge has
    S - (2*n_y - 3) same-yard choices left out of C(n-2,2).
    """
    n, m = len(b.docs), len(b.edges)
    sizes = list(b.counts.values())
    total = comb(n, 2)
    same = sum(comb(a, 2) for a in sizes)
    q = same / total
    degrees = Counter(i for edge in b.edges for i in edge)
    adjacent = sum(comb(k, 2) for k in degrees.values())
    disjoint = comb(m, 2) - adjacent
    q3 = sum(comb(a, 3) for a in sizes) / comb(n, 3) if adjacent else 0
    q22 = (sum(comb(a, 2) * (same - 2*a + 3) for a in sizes)
           / (total * comb(n-2, 2))) if disjoint else 0
    variance = (m*q*(1-q) + 2*adjacent*(q3-q*q) + 2*disjoint*(q22-q*q))
    if variance < -1e-8:
        raise ArithmeticError("Negative variance")
    return dict(all_pairs=total, all_same=same, q=q, adjacent=adjacent,
                E=m*q, var0=max(0.0, variance))


def ratio(a, b):
    return a / b if b else None


def metrics(m, o, e):
    return dict(pairs=m, O=o, E=e, excess=o-e, ratio=ratio(o, e),
                pp=ratio(100*(o-e), m), observed_pct=ratio(100*o, m),
                expected_pct=ratio(100*e, m))


def decompose(blocks):
    """Keep groups with zero edges. Include every document in the denominator."""
    groups, cells = [], []
    for (date, site), b in blocks.items():
        m = len(b.edges)
        same = Counter(b.docs[i].estate for i, j in b.edges
                       if b.docs[i].estate == b.docs[j].estate)
        touched = Counter(y for i, j in b.edges
                          for y in {b.docs[i].estate, b.docs[j].estate})
        terms = null_terms(b)
        groups.append(dict(site=site, date=date, docs=len(b.docs), yards=len(b.counts),
                           **terms, pairs=m, O=sum(same.values()),
                           excess=sum(same.values()) - terms["E"]))
        for y, k in sorted(b.counts.items()):
            e = m * comb(k, 2) / terms["all_pairs"]
            cells.append(dict(site=site, estate=y, date=date, docs=k,
                              incident=touched[y], O=same[y], E=e, excess=same[y]-e))
    grouped = defaultdict(list)
    for c in cells:
        grouped[c["site"], c["estate"]].append(c)
    yards = []
    for (site, y), parts in sorted(grouped.items()):
        yards.append(dict(site=site, estate=y,
                          docs=sum(c["docs"] for c in parts),
                          incident=sum(c["incident"] for c in parts),
                          O=sum(c["O"] for c in parts), E=fsum(c["E"] for c in parts),
                          excess=fsum(c["excess"] for c in parts)))
    return groups, cells, yards


def leaders(rows, key, *, cell=False):
    if not rows:
        return ""
    best = max(x[key] for x in rows)
    winners = [a for a in rows if a[key] == best]
    return "|".join(sorted(a["site"] + "/" + a["estate"] +
                           ("/"+a["date"] if cell else "") for a in winners))


def overview(blocks, groups, cells, yards):
    degrees = Counter(b.docs[i].id for b in blocks.values() for edge in b.edges for i in edge)
    m = sum(r["pairs"] for r in groups)
    o = sum(r["O"] for r in groups)
    e = fsum(r["E"] for r in groups)
    if abs(fsum(y["E"] for y in yards) - e) > 1e-9 or sum(y["O"] for y in yards) != o:
        raise ValueError("Yard contributions do not sum to totals")
    return dict(docs=sum(r["docs"] for r in groups), blocks=len(groups),
                edge_blocks=sum(r["pairs"] > 0 for r in groups), vertices=len(degrees),
                max_degree=max(degrees.values(), default=0), **metrics(m, o, e),
                sd0=sqrt(fsum(r["var0"] for r in groups)),
                largest_yard=leaders(yards, "docs"),
                largest_cell=leaders(cells, "docs", cell=True),
                top_O=leaders(yards, "O"), top_excess=leaders(yards, "excess"))


def permute(blocks, observed, rounds):
    """Same block and document order, generator and in-place shuffles as yard."""
    rng = Random(SEED)
    parts = [([d.estate for d in b.docs], tuple(b.edges)) for b in blocks.values() if b.edges]
    values = []
    for _ in range(rounds):
        total = 0
        for labels, edges in parts:
            rng.shuffle(labels)
            total += sum(labels[i] == labels[j] for i, j in edges)
        values.append(total)
    values.sort()
    hits = sum(x >= observed for x in values)
    return dict(B=rounds, hits=hits, p_ge=(hits+1)/(rounds+1), mc_mean=mean(values),
                mc_sd=pstdev(values), null025=values[int(.025*rounds)],
                null975=values[int(.975*rounds)], null_max=values[-1])


def save(out, name, rows):
    fields = dict.fromkeys(k for row in rows for k in row)
    with (out / (name + ".tsv")).open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: format(x, ".12g") if isinstance(x, float) else x
                             for k, x in row.items()})


def split_periods(blocks):
    for period in (*PERIODS, "other"):
        yield period, {k: b for k, b in blocks.items()
                       if (k[0] == period if period != "other" else k[0] not in PERIODS)}


def connected_groups(blocks):
    """Same-yard connected components with at least two records, not identified families."""
    for (date, site), b in blocks.items():
        graph = defaultdict(set)
        for i, j in b.edges:
            if b.docs[i].estate == b.docs[j].estate:
                graph[i].add(j)
                graph[j].add(i)
        seen = set()
        for i in sorted(graph):
            if i in seen:
                continue
            todo, part = [i], set()
            while todo:
                u = todo.pop()
                if u not in part:
                    part.add(u)
                    todo.extend(graph[u] - part)
            seen.update(part)
            yield dict(site=site, estate=b.docs[i].estate, date=date, size=len(part),
                       internal=sum(len(graph[j]) for j in part)//2,
                       members="|".join(b.docs[j].id for j in sorted(part)))


def run(out, rounds=9999):
    if out.resolve() == (ROOT / "studies/yard").resolve():
        raise ValueError("Choose a separate output directory to preserve the original pairs.tsv")
    raw, clear = load()
    base = build(raw)
    if list(pair_rows(base)) != read("studies/yard/pairs.tsv"):
        raise ValueError("Rebuilt pair IDs, order, dates, sites, yards or names differ")
    active = [d for b in base.values() for d in b.docs]
    counts = Counter(d.yard for d in active)
    frequency = Counter(name for d in active for name in d.names)
    names = sorted(frequency, key=lambda x: (-frequency[x], x))
    frequent = [x for x in names if frequency[x] >= FREQUENT]
    yards = sorted(counts, key=lambda x: (-counts[x], x))
    base_cells = Counter(d.cell for d in active)
    g0, c0, y0 = decompose(base)
    ref = overview(base, g0, c0, y0)
    print("All 7 fields match. Documents:", len(active), "Yards:", len(yards),
          "Frequent / all names:", len(frequent), "/", len(names), flush=True)
    out.mkdir(parents=True, exist_ok=True)
    tables = defaultdict(list)

    def evaluate(blocks, case, *, yard=None, lemma=None, detailed=False, simulate=False):
        gs, cs, ys = decompose(blocks)
        stats = overview(blocks, gs, cs, ys)
        row = dict(case=case, site=yard[0] if yard else "", estate=yard[1] if yard else "",
                   lemma=lemma or "", df=frequency[lemma] if lemma else "", **stats)
        row["lost_docs"] = ref["docs"] - row["docs"]
        row["lost_pairs"] = ref["pairs"] - row["pairs"]
        row["loss"] = ref["excess"] - row["excess"]
        row["loss_pct"] = ratio(100 * row["loss"], ref["excess"])
        if detailed:
            for a in ys + cs:
                a["O_share"] = ratio(a["O"], row["O"])
                a["excess_share"] = ratio(a["excess"], row["excess"])
            for name, entries in [("blocks", gs), ("by_yard", ys), ("cells", cs),
                                  ("pairs", pair_rows(blocks))]:
                tables[name].extend(dict(case=case, **e) for e in entries)
            for period, subset in split_periods(blocks):
                subset_stats = overview(subset, *decompose(subset))
                r = dict(case=case, period=period, **subset_stats)
                if period in PERIODS and rounds:
                    r.update(permute(subset, r["O"], rounds))
                tables["periods"].append(r)
            # Match the order of the labels in largest_yard and largest_cell.
            for prefix, entries in [("largest_", ys), ("largest_cell_", cs)]:
                biggest = max(a["docs"] for a in entries)
                top = sorted((a for a in entries if a["docs"] == biggest),
                             key=lambda a: (a["site"], a["estate"], a.get("date", "")))
                for k in ("docs", "O", "E", "excess", "O_share", "excess_share"):
                    row[prefix+k] = "|".join(format(a[k], ".12g") if a[k] is not None
                                              else "" for a in top)
        if detailed and rounds:
            row["holm_loo"] = None
        if simulate and rounds:
            row.update(permute(blocks, row["O"], rounds))
        return row

    def main_case(blocks, case, **params):
        row = evaluate(blocks, case, **params, detailed=True, simulate=True)
        tables["main"].append(row)
        return row

    main_case(base, "base")
    common_fields = [k for k in tables["main"][0] if not k.startswith("largest_")
                     and k not in ("holm_loo", "B", "hits", "p_ge", "mc_mean", "mc_sd",
                                   "null025", "null975", "null_max")]
    common_fields += ["largest_yard", "largest_cell"]
    for y in yards:
        main_case(build(raw, yard=y), "estate/" + "/".join(y), yard=y)
    print("Single estates complete", flush=True)
    for x in names:
        key = "lemma/" + x
        blocks = build(raw, lemma=x)
        if x in frequent:
            row = main_case(blocks, key, lemma=x)
            whole = build(raw, lemma=x, drop_docs=True)
            tables["whole_docs"].append(evaluate(whole, "whole/" + x, lemma=x))
            fixed = build(raw, lemma=x, keep_empty=True)
            tables["fixed_docs"].append(evaluate(fixed, "fixed/" + x, lemma=x))
        else:
            row = evaluate(blocks, key, lemma=x)
        tables["all_lemmas"].append({k: row[k] for k in common_fields})
    print("Single lemmas complete", flush=True)
    for y in yards:
        for x in frequent:
            row = evaluate(build(raw, yard=y, lemma=x), "both/" + "/".join(y) + "/" + x,
                           yard=y, lemma=x)
            tables["joint"].append(row)

    for cell in sorted(base_cells, key=lambda k: (-base_cells[k], k)):
        blocks = build([d for d in raw if d.cell != cell])
        row = evaluate(blocks, "cell/" + "/".join(cell), yard=cell[:2])
        tables["leave_cell"].append(dict(date=cell[2], **row))

    for a in sorted(connected_groups(base), key=lambda x: -x["size"]):
        ids = set(a["members"].split("|"))
        row = evaluate(build([d for d in raw if d.id not in ids]),
                       "component/" + min(ids), yard=(a["site"], a["estate"]))
        tables["components"].append({**a, **row})

    # Additional diagnostics after inspecting the data. None replaces the main selection.
    def extra(case, docs, simulate=False):
        row = evaluate(build(docs), case, simulate=simulate)
        tables["extra"].append(row)

    for site in sorted({d.site for d in active}):
        extra("omit_site/" + site, [d for d in raw if d.site != site], True)
    for date, site in sorted(base):
        extra("omit_block/" + site + "/" + date,
              [d for d in raw if (d.date, d.site) != (date, site)])
    secure = [replace(d, names=d.names & clear[d.id]) for d in raw]
    extra("clear", secure, True)
    extra("letters", [d for d in raw if d.genre == "письма"], True)
    extra("clear_letters", [d for d in secure if d.genre == "письма"], True)
    extra("all_frequent_removed", [replace(d, names=d.names.difference(frequent)) for d in raw],
          True)
    extra("merge_spellings", [replace(d, names=frozenset(
        "Максимъ" if x == "Маскимъ" else x for x in d.names)) for d in raw])
    extra("exclude_both_spellings", [replace(d, names=d.names - {"Маскимъ", "Максимъ"})
                                    for d in raw])
    three = {("Неревский", "Е"), ("Троицкий", "Ж"), ("Троицкий", "А")}
    four = three | {("Троицкий", "Е")}
    extra("prior_four", [d for d in raw if d.yard not in four], True)
    extra("prior_focus_three", [d for d in raw if d.date in PERIODS and d.yard not in three],
          True)
    if rounds:
        # Descriptive multiplicity adjustment for the 88 primary omissions only.
        ordered = sorted(tables["main"][1:], key=lambda r: r["p_ge"])
        adj = 0.0
        for i, row in enumerate(ordered):
            adj = max(adj, (len(ordered) - i) * row["p_ge"])
            row["holm_loo"] = min(1.0, adj)
    for name, rows in tables.items():
        save(out, name, rows)
    for label, rows in [("Base", tables["main"][:1]),
                        ("Yards", [r for r in tables["main"] if r["estate"]]),
                        ("Frequent", [r for r in tables["main"] if r["lemma"]]),
                        ("Both", tables["joint"])]:
        print(label, len(rows), *(f"{k} {min(r[k] for r in rows):.4f}.."
                                f"{max(r[k] for r in rows):.4f}" for k in ("excess", "ratio")))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("yard-results"))
    cli.add_argument("--rounds", type=int, default=9999, help="0 skips randomization")
    args = cli.parse_args()
    if args.rounds < 0:
        cli.error("--rounds must be nonnegative")
    run(args.out, args.rounds)
