"""Чтения, переводы и связи. Работает без сети."""
import argparse
import csv
from pathlib import Path
from unicodedata import normalize

DATA = Path(__file__).resolve().parent / 'data'


def table(name):
    with (DATA / name).open(encoding='utf-8', newline='') as f:
        yield from csv.DictReader(f, delimiter='\t' if name.endswith('.tsv') else ',')


def nov_id(number):
    return '_'.join(n.zfill(3) for n in number.split('/'))


def norm(s):
    return ' '.join(normalize('NFC', s).casefold().replace('<lbr/>', '').replace('<lb/>', '').split())


def show(row):
    key = row['id']
    print(f"\n{key} · {row['city']} · {row['date']}")
    print(row['text'])
    print(row['ru'] or 'В корпусе нет русского перевода.')
    print(row['source'])
    for link in table('novgorod.csv'):
        if key == nov_id(link['номер']):
            print('[{статус}] {от} → {отношение} → {к} · {источник}'.format(**link))
    for link in table('russa.csv'):
        pair = ['St_R_' + link[k] for k in ('first','second')]
        if key in pair:
            print(' ↔ '.join(pair), '· {name} · {observation} · {assessment} · {source_page}'.format(**link))


def audit():
    rows = list(table('novgorod.csv'))
    for title, group in [('Максим', [r for r in rows if r['история'] == 'Максим']), ('Все истории', rows)]:
        facts = [r for r in group if r['статус'] == 'факт']
        before = {r['номер'] for r in group}
        after = {r['номер'] for r in facts}
        lost = ', '.join(sorted(before - after, key=int)) or 'нет'
        print(f'{title} · осталось связей {len(facts)}/{len(group)}, номеров {len(after)}/{len(before)}, исключены: {lost}')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('query', nargs='*', help='ID документа или варианты написания для поиска')
    cli.add_argument('--in', dest='field', choices=['text','ru'], help='искать подстроку в чтении или переводе')
    cli.add_argument('--city', help='город по-русски')
    cli.add_argument('--audit', action='store_true', help='пересчитать связи Новгорода без гипотез')
    args = cli.parse_args()
    if args.audit:
        if args.query or args.field or args.city:
            cli.error('Запустите --audit отдельно')
        audit()
        raise SystemExit
    if not args.query:
        cli.error('Укажите ID или запрос')
    words = [norm(s) for s in args.query]
    if not all(words):
        cli.error('Пустой запрос')
    docs = {r['id']: r for r in table('documents.tsv')}
    if args.city:
        docs = {k:r for k,r in docs.items() if norm(r['city']) == norm(args.city)}
        if not docs:
            cli.error('Проверьте название города')
    if args.field:
        hits = [r for r in docs.values() if any(w in norm(r[args.field]) for w in words)]
        for row in hits:
            print(row['id'], row['city'], row[args.field], sep='\t')
        print(f'Найдено документов: {len(hits)} из {len(docs)}')
    else:
        for key in args.query:
            if key not in docs:
                cli.error(f'Нет ID {key}. Сверьте написание с data/documents.tsv, например 002 или St_R_2')
            show(docs[key])
