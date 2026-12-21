"""Поиск фрагментов без сетевых запросов, зависимостей и регулярных выражений."""
import argparse
import csv
import sys
import unicodedata


def norm(text):
    return ' '.join(unicodedata.normalize('NFC', text).casefold().split())


def select(rows, terms):
    seen = set()
    for doc, url, text in rows:
        if not doc.strip() or not text.strip() or not url.startswith('https://'):
            raise ValueError(f'Проверьте строку {doc}')
        if doc in seen:
            raise ValueError(f'Повтор ключа {doc}')
        seen.add(doc)
        if any(norm(term) in norm(text) for term in terms):
            yield doc, url, text


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('table')
    cli.add_argument('terms', nargs='+')
    args = cli.parse_args()
    if not all(map(norm, args.terms)):
        cli.error('Пустой запрос')
    with open(args.table, encoding='utf-8', newline='') as source:
        rows = csv.reader(source, delimiter='\t')
        if next(rows, []) != ['id', 'url', 'text']:
            cli.error('Ожидается TSV с полями id, url, text')
        hits = list(select(rows, args.terms))
    csv.writer(sys.stdout, delimiter='\t', lineterminator='\n').writerows(hits)
