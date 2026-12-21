from pathlib import Path
import tempfile
import shutil
import subprocess
import sys

with tempfile.TemporaryDirectory() as folder:
    for name in ['select_text.py','sample.tsv']:
        shutil.copy(Path(__file__).with_name(name),folder)
    def run(*words):
        return subprocess.run([sys.executable,'-I','select_text.py','sample.tsv',*words],
                              cwd=folder,env={},text=True,capture_output=True)
    for words, ids in [(('бѣрков',),['sr-52']), (('БѢРКОВ','бьрков'),['sr-20','sr-52']),
                       (('соли',),['sr-2']), (('бочек',),[])]:
        result=run(*words)
        result.check_returncode()
        assert [x.split('\t')[0] for x in result.stdout.splitlines()]==ids
    sample=Path(folder)/'sample.tsv'
    sample.write_text(sample.read_text()+sample.read_text().splitlines(True)[1])
    bad=run('соли')
    assert bad.returncode and 'Повтор ключа' in bad.stderr and not bad.stdout
print('Чистый старт, варианты написания, отрицательный результат и дубли — OK')

import csv
import re
root = Path(__file__).resolve().parent

def rows(file):
    with (root / 'data' / file).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t' if file.endswith('.tsv') else ','))

documents = rows('documents.tsv')
ids = {r['id'] for r in documents}
assert len(ids) == len(documents) == 1308
assert len({r['city'] for r in documents}) == 13
assert sum(bool(r['ru']) for r in documents) == 1239
assert all(r['date'] and r['text'] and re.search(r'#L[1-9][0-9]*$', r['source']) for r in documents)
assert len({r['source'] for r in documents}) == len(ids)
russa = [r for r in documents if r['city'] == 'Старая Русса']
assert len(russa) == 58 and sum(bool(r['ru']) for r in russa) == 53
assert 'St_R_27' not in ids
north = rows('novgorod.csv')
assert len(north) == 108 and len({r['история'] for r in north}) == 19
assert {r['статус'] for r in north} == {'факт', 'гипотеза'}
for r in north:
    assert '_'.join(n.zfill(3) for n in r['номер'].split('/')) in ids
    assert r['источник'].endswith('/novgorod/' + r['номер'] + '/')
south = rows('russa.csv')
assert len(south) == 4
for r in south:
    assert {'St_R_' + r[k] for k in ('first','second')} <= ids

def read(*args):
    return subprocess.check_output([sys.executable,'-I',str(root/'read.py'),*args],text=True)

assert '8/9, номеров 7/7' in read('--audit')
assert '103/108, номеров 47/49, исключены: 935, 1021' in read('--audit')
assert '[гипотеза]' in read('177','279')
assert 'Шелва' in read('St_R_52')
for field, terms, expected in [('text',['шелв','шѣлв'],['St_R_41','St_R_52']),('ru',['Шелв'],['St_R_41'])]:
    hits = read('--city','Старая Русса','--in',field,*terms).splitlines()
    assert [s.split('\t')[0] for s in hits[:-1]] == expected
for folder in [root,root/'datasets',root/'studies',root/'data',root/'studies'/'trade',root/'studies'/'yard']:
    for path in folder.glob('*.md'):
        for link in re.findall(r'\]\(([^)]+)\)', path.read_text()):
            if not link.startswith('https://'):
                assert (path.parent/link.split('#')[0]).is_file(), link
assert (root/'assets/scribe.webp').is_file()
print('Корпус, источники, связи, локальные ссылки и оба исследования — OK')

from collections import Counter
catalogue = rows('catalogue.tsv')
assert len(catalogue) == len({r['url'] for r in catalogue}) == 1319
assert Counter(r['id'] for r in catalogue if r['id']) == Counter(ids)
assert Counter(r['city'] for r in catalogue if not r['id']) == {'novgorod':9,'staraya-russa':1,'smolensk':1}
with (root/'counts.csv').open() as f:
    assert Counter(r['city'] for r in catalogue) == {r['city']:int(r['entries']) for r in csv.DictReader(f)}
for name,size in [('tokens',29676),('images',3991),('names',2315),('letters',140),('places',1251),('goods',1441)]:
    group = rows(f'birchbark/{name}.tsv')
    assert len(group) == size and all(None not in r and None not in r.values() for r in group), name
    keys = {r['id'] for r in group}
    assert keys - ids == ({'St_R_27'} if name=='places' else set()), name
    if name=='tokens':
        assert keys == ids
    if name=='images':
        assert all(r['url'].startswith('https://gramoty.ru/thumbs/') for r in group)
    if name=='places':
        assert {r['catalogue'] for r in group} <= {r['url'] for r in catalogue}

def cli(*args):
    return subprocess.check_output([sys.executable,str(root/'research.py'),*args],cwd=root,text=True)

assert 'Борисъ Твердѧта / 3 / Твердѧта Ѥванъ' in cli('reproduce','order')
assert '098_100' in cli('document','novgorod:98/100')
assert '/staraya-russa/27/' in cli('document','staraya-russa:27')
assert 'Максим-писец' in cli('connections','Максим')
assert 'St_R_52' in cli('search','--dataset','birchbark','--in','text','шѣлв')
with tempfile.TemporaryDirectory() as folder:
    tmp = Path(folder)
    for name in ['read.py','research.py']:
        shutil.copy(root/name,tmp)
    other = tmp/'datasets'/'trial'
    other.mkdir(parents=True)
    (other/'README.md').write_text('Тестовая копия строки UD')
    lines = (root/'data/documents.tsv').read_text().splitlines(True)
    (other/'documents.tsv').write_text(''.join(lines[:2]))
    cmd = [sys.executable,str(tmp/'research.py'),'document','trial:'+lines[1].split('\t')[0]]
    assert lines[1].split('\t')[3] in subprocess.check_output(cmd,text=True)
    with (other/'documents.tsv').open('a') as f:
        f.write(lines[1])
    bad = subprocess.run(cmd,text=True,capture_output=True)
    assert bad.returncode and 'проверьте ID' in bad.stderr
print('Дополнительные таблицы, каталог, присоединение корпуса и отклонение дубля — OK')
