"""Check quotations against the four Russian translation fields."""
from pathlib import Path
import csv

here = Path(__file__).resolve().parent
with (here.parents[1]/'data/documents.tsv').open(encoding='utf8') as f:
    docs = {r['id']:r for r in csv.DictReader(f, delimiter='\t')}
with (here/'evidence.tsv').open(encoding='utf8') as f:
    items = list(csv.DictReader(f, delimiter='\t'))
assert len(items) == 6 and {x['id'] for x in items} == {'St_R_2','St_R_20','St_R_39','St_R_52'}
for r in items:
    doc = docs[r['id']]
    assert r['phrase'] in doc['ru'], r
    print(doc['id'], doc['date'], r['phrase'], '—', r['observation'])
