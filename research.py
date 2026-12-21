"""Открытая лаборатория «На бересте». Python 3.10+, стандартная библиотека."""
import argparse
import csv
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit
from read import table, norm, show, audit, nov_id

ROOT = Path(__file__).resolve().parent
STUDIES = ('yard','trade','connections','maxim','shelva','spelling','catalogue','order')


def corpora():
    yield 'birchbark', ROOT/'data/documents.tsv'
    for folder in sorted((ROOT/'datasets').iterdir()):
        if not folder.is_dir():
            continue
        if folder.name in ('birchbark','novgorod','staraya-russa') or not folder.name.isascii() or not folder.name.replace('-','').isalnum():
            raise ValueError(f'Некорректный код корпуса {folder.name}')
        if not (folder/'README.md').is_file() or not (folder/'README.md').read_text(encoding='utf8').strip():
            raise ValueError(f'Нет описания {folder.name}')
        yield folder.name, folder/'documents.tsv'


def read_docs(path):
    docs = {}
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f, delimiter='\t')
        if reader.fieldnames != 'id city date text ru source'.split():
            raise ValueError(f'{path}: нужны поля id city date text ru source')
        for n,r in enumerate(reader,2):
            k = r['id']
            if (None in r or None in r.values() or k in docs or not k.strip() or k.strip()!=k
                    or ':' in k or not r['text'].strip() or not r['source'].startswith('https://')
                    or not urlsplit(r['source']).hostname):
                raise ValueError(f'{path}:{n} проверьте ID, текст и источник')
            docs[k] = r
    if not docs:
        raise ValueError(f'{path}: пустой корпус')
    return docs


def run(*args):
    subprocess.run([sys.executable,'-I',*args], cwd=ROOT, check=True)


def reproduce(name):
    if name in ('yard','trade'):
        run(f'studies/{name}/run.py')
    elif name in ('maxim','connections'):
        audit()
    elif name == 'order':
        run('studies/russa_order.py')
    elif name == 'shelva':
        run('read.py','--in','text','--city','Старая Русса','шелв','шѣлв')
        run('read.py','--in','ru','--city','Старая Русса','Шелв')
    elif name == 'spelling':
        run('select_text.py','sample.tsv','бѣрков')
        run('select_text.py','sample.tsv','бѣрков','бьрков')
    elif name == 'catalogue':
        rows = list(table('catalogue.tsv'))
        print('Снимок каталога:',len(rows),'карточек.')
        print('Составные номера Смоленска:',*[r['number'] for r in rows
              if r['city']=='smolensk' and '/' in r['number']])
        for r in rows:
            if not r['id']:
                print('Без текста в UD',r['url'])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='cmd', required=True)
    commands.add_parser('datasets',help='доступные корпуса')
    commands.add_parser('validate',help='проверить данные и результаты без сети')
    commands.add_parser('reproduce',help='повторить проверку').add_argument('study',choices=STUDIES)
    commands.add_parser('document',help='открыть документ').add_argument('id')
    search = commands.add_parser('search',help='найти текст или перевод')
    search.add_argument('terms',nargs='+')
    search.add_argument('--dataset')
    search.add_argument('--city')
    search.add_argument('--in',dest='field',choices=['text','ru'])
    commands.add_parser('connections',help='показать связи с источниками').add_argument('person',nargs='?')
    a = cli.parse_args()
    if a.cmd == 'reproduce':
        return reproduce(a.study)
    if a.cmd == 'connections':
        for name in ['novgorod.csv','russa.csv']:
            for r in table(name):
                fields = ('история','от','к') if name=='novgorod.csv' else ('name',)
                if not a.person or any(norm(a.person) in norm(r[k]) for k in fields):
                    print(name,*r.values(),sep='\t')
        return
    paths = dict(corpora())
    if a.cmd == 'document':
        group, sep, key = a.id.partition(':')
        if group in ('novgorod','staraya-russa'):
            for card in table('catalogue.tsv'):
                if card['city']==group and card['number']==key:
                    if not card['id']:
                        return print('Нет текста в UD.',card['url'])
                    group, key = 'birchbark', card['id']
                    break
        if not sep:
            group, key = 'birchbark', group
        elif group == 'novgorod' and key and all(n.isdigit() for n in key.split('/')):
            group, key = 'birchbark', nov_id(key)
        elif group == 'staraya-russa' and key.isdigit():
            group, key = 'birchbark', 'St_R_'+key
        if group not in paths:
            cli.error('Неизвестный корпус')
        row = read_docs(paths[group]).get(key)
        if group == 'birchbark':
            if row:
                show(row)
            for extra in ('places','images','letters'):
                for r in table(f'birchbark/{extra}.tsv'):
                    if r['id']==key:
                        print(extra,*r.values(),sep='\t')
            if key=='St_R_27':
                return print('В UD чтения нет. Доступна карточка каталога.')
        elif row:
            print(*row.values(),sep='\n')
        if not row:
            cli.error('Неизвестный ID. Сохраните начальные нули или укажите город и номер.')
        return
    if a.cmd == 'search':
        if a.dataset and a.dataset not in paths:
            cli.error('Неизвестный корпус')
        terms = list(map(norm,a.terms))
        if not all(terms):
            cli.error('Пустой запрос')
        for group,path in paths.items():
            if a.dataset and a.dataset != group:
                continue
            for key,r in read_docs(path).items():
                if a.city and norm(a.city)!=norm(r['city']):
                    continue
                for field in ([a.field] if a.field else ['text','ru']):
                    if any(t in norm(r[field]) for t in terms):
                        print(group+':'+key, r['city'], field,r[field],r['source'],sep='\t')
                        break
        return
    for group,path in paths.items():
        print(group, len(read_docs(path)),path.relative_to(ROOT),flush=True)
    if a.cmd == 'validate':
        run('test_clean.py')
        run('studies/yard/run.py')
        run('studies/trade/run.py')
        run('studies/russa_order.py')


if __name__ == '__main__':
    try:
        main()
    except (ValueError,OSError) as exc:
        sys.exit(str(exc))
