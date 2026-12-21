"""Recompute the yard comparison from documents and named findspots."""
from collections import defaultdict, Counter
import csv
from itertools import combinations
from math import comb
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[2]


def rows(name):
    with (ROOT/name).open(encoding='utf8', newline='') as f:
        yield from csv.DictReader(f, delimiter='\t')


def groups():
    dates = {d['id']: d['date'] for d in rows('data/documents.tsv')}
    blocks = defaultdict(list)
    for r in rows('data/birchbark/places.tsv'):
        if r['estate'] and r['names'] and r['site']:
            blocks[dates[r['id']], r['site']].append(r)
    for (period, site), docs in blocks.items():
        labels = [r['estate'] for r in docs]
        if len(set(labels)) < 2:
            continue
        names = [set(r['names'].split('|')) for r in docs]
        edges = [(i,j) for i,j in combinations(range(len(docs)),2) if names[i] & names[j]]
        yield period, site, docs, labels, edges


def score(labels, edges):
    return sum(labels[i] == labels[j] for i,j in edges)


def estimate(blocks, rounds=0):
    observed = sum(score(labels, edges) for _,_,_,labels,edges in blocks)
    expected = sum(len(edges)*sum(comb(n,2) for n in Counter(labels).values()) / comb(len(labels),2)
                   for _,_,_,labels,edges in blocks)
    count = sum(len(b[-1]) for b in blocks)
    print(f'{observed}/{count}, ожидание {expected:.3f}', end='')
    if rounds:
        rng = Random(1701)
        draws = [(labels.copy(), edges) for _,_,_,labels,edges in blocks if edges]
        hits = 0
        for _ in range(rounds):
            total = 0
            for labels, edges in draws:
                rng.shuffle(labels)
                total += score(labels, edges)
            hits += total >= observed
        print(f', доля с поправкой +1 {(hits+1)/(rounds+1):.4f}', end='')
    print()


def pairs(blocks):
    for period, site, docs, labels, edges in blocks:
        for i,j in edges:
            a,b = docs[i],docs[j]
            yield [a['id'],b['id'],period,site,labels[i],labels[j],
                   '|'.join(sorted(set(a['names'].split('|')) & set(b['names'].split('|'))))]


if __name__ == '__main__':
    blocks = list(groups())
    with Path(__file__).with_name('pairs.tsv').open(encoding='utf8') as f:
        assert list(csv.reader(f, delimiter='\t'))[1:] == list(pairs(blocks)), 'Состав пар изменился'
    print('Все периоды', end=' · ')
    estimate(blocks)
    focus = ('1180-1200','1360-1380')
    for period in focus:
        print(period, end=' · ')
        estimate([b for b in blocks if b[0] == period], 9999)
    print('Остальные', end=' · ')
    estimate([b for b in blocks if b[0] not in focus])
