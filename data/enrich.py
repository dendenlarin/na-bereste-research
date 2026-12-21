"""Optional refresh from local source snapshots. Run from repository root."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from build import REV

north, south, ud = map(Path, sys.argv[1:])
out = Path('data/birchbark')


def rows(name):
    with (north / (name+'.csv')).open(encoding='utf-8-sig', newline='') as source:
        yield from csv.DictReader(source)


def save(name, fields, records):
    with (out / (name+'.tsv')).open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f, delimiter='\t', lineterminator='\n')
        writer.writerow(fields.split())
        writer.writerows(records)


def key(num):
    return '_'.join(n.zfill(3) if n.isdigit() else n for n in num.split('_'))


def tokens():
    for part in ('train','dev','test'):
        raw = subprocess.check_output(['git','-C',ud,'show',f'{REV}:orv_birchbark-ud-{part}.conllu']).decode()
        for line in raw.splitlines():
            if line.startswith('# newdoc id = '):
                doc = line.split('/')[-1]
            elif line.startswith('# sent_id = '):
                sent = line.split(' = ')[1]
            elif line and line[0].isdigit():
                pos, form, lemma, tag, _, feats, *_ = line.split('\t')
                if pos.isdigit():
                    yield doc, sent, pos, form, lemma, tag, feats


def places():
    spots = {r['номер']: r['усадьба'] for r in rows('core/findspots')}
    for r in rows('documents'):
        n = r['номер']
        yield (key(n),r['раскоп'],spots[n],r['жанры'],r['сохранность'],r['имена'],r['каталог'])
    for n,r in json.loads((south/'records.json').read_text()).items():
        yield (f'St_R_{n}',r['place'],'',r['genre'],r['state'],'',f'https://gramoty.ru/birchbark/document/show/staraya-russa/{n}/')


def images():
    for r in rows('illustrations'):
        yield key(r['номер']),r['вид'],r['оригинал_OSF'],r['каталог']
    for n, names in json.loads((south/'image_links.json').read_text()).items():
        for name in names:
            yield 'St_R_'+n,name.split('_')[0],'','https://gramoty.ru/thumbs/'+name


save('tokens','id sentence position form lemma upos features',tokens())
save('places','id site estate genre condition names catalogue',places())
save('images','id kind osf url',images())
for source, dest, fields in [
    ('mentions','names','предложение позиция форма лемма повреждение_или_сомнение'),
    ('letters','letters','отправитель адресат'),
    ('economy/величины','goods','фрагмент модальность сомнение отрицание выражение число единица тип товар оговорка начало_вхождения конец_вхождения')]:
    save(dest, 'id '+fields, ([key(r['номер']),*(r[k] for k in fields.split())] for r in rows(source)))
