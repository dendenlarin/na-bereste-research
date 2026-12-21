"""Reconcile catalogue URL keys with pinned UD IDs. No network calls."""
import csv
from pathlib import Path
import re
import sys
from collections import Counter

DATA = Path(__file__).resolve().parent
PREFIX = dict(moscow='Mosk_', mstislavl='Mst_', smolensk='Smol_', pskov='Psk_',
              torzhok='Torzh_', tver='Tver_', vitebsk='Vit_', vologda='Vol_',
              zvenigorod='Zven_', **{'staraya-russa':'St_R_', 'staraya-ryazan':'St_Ryazan_',
              'pereyaslavl-ryazansky':'Pereyasl_Ryaz_'})


def reconcile(html):
    with (DATA/'documents.tsv').open(encoding='utf8') as f:
        ids = {r['id'] for r in csv.DictReader(f, delimiter='\t')}
    with (DATA/'birchbark/places.tsv').open(encoding='utf8') as f:
        north = {r['catalogue']:r['id'] for r in csv.DictReader(f, delimiter='\t') if '/novgorod/' in r['catalogue']}
    north.update({f'https://gramoty.ru/birchbark/document/show/novgorod/lead{i}/':f'lead_{i}' for i in (1,2)})
    paths = re.findall(r'href="/birchbark/document/show/([^"]+)"',html)
    total = re.search(r'Найдено грамот:\D*([0-9]+)',html)
    if not total or len(set(paths)) != len(paths) or len(paths)!=int(total[1]):
        raise ValueError('Неполная таблица каталога')
    result = []
    for path in paths:
        city, num = path.rstrip('/').split('/',1)
        url = 'https://gramoty.ru/birchbark/document/show/'+path
        key = north.get(url,'') if city=='novgorod' else PREFIX[city]+num.replace('/','_')
        result.append((city, num, key if key in ids else '', url))
    if Counter(r[2] for r in result if r[2]) != Counter(ids):
        raise ValueError('Изменилось соответствие UD и каталога. Нужна ручная сверка.')
    return result


if __name__ == '__main__':
    records = reconcile(Path(sys.argv[1]).read_text(encoding='utf8'))
    writer = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    writer.writerow(['city','number','id','url'])
    writer.writerows(records)
