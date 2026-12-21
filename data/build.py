"""Rebuild documents.tsv on stdout from the pinned UD checkout."""
import csv
from pathlib import Path
import re
import subprocess
import sys

REV = '4a0032d6194bd9e7489df917868e87e14d94a9c2'
ROOT = 'https://github.com/UniversalDependencies/UD_Old_East_Slavic-Birchbark'
CITIES = {'': 'Новгород', 'St_R': 'Старая Русса', 'Mosk': 'Москва',
          'Mst': 'Мстиславль', 'Pereyasl_Ryaz': 'Переяславль Рязанский',
          'Psk': 'Псков', 'Smol': 'Смоленск', 'St_Ryazan': 'Старая Рязань',
          'Torzh': 'Торжок', 'Tver': 'Тверь', 'Vit': 'Витебск',
          'Vol': 'Вологда', 'Zven': 'Звенигород', 'lead': 'Новгород'}


def records(directory):
    for part in ('train', 'dev', 'test'):
        filename = f'orv_birchbark-ud-{part}.conllu'
        raw = subprocess.check_output(['git', '-C', directory, 'show', f'{REV}:{filename}']).decode()
        row = None
        for line_no, line in enumerate(raw.splitlines(), 1):
            if line.startswith('# newdoc id = '):
                if row:
                    yield row
                key = line.split('/')[-1]
                prefix = re.split(r'_?(?=\d)', key, maxsplit=1)[0]
                row = dict(id=key, city=CITIES[prefix], date='', text='', ru='',
                           source=f'{ROOT}/blob/{REV}/{filename}#L{line_no}')
            elif row and line.startswith('# '):
                field, _, value = line[2:].partition(' = ')
                value = value.strip()
                if not value:
                    continue
                if field == 'date_created':
                    row['date'] = value
                elif field == 'text':
                    row['text'] = (row['text'] + ' ' + value).strip()
                elif re.fullmatch(r'transl_ru(-\d+)*', field):
                    row['ru'] = ' | '.join(filter(None, (row['ru'], value)))
        if row:
            yield row


if __name__ == '__main__':
    rows = list(records(sys.argv[1]))
    if len(rows) != 1308 or len({r['id'] for r in rows}) != len(rows):
        sys.exit('Проверьте состав и дубли UD')
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], delimiter='\t', lineterminator='\n')
    writer.writeheader()
    writer.writerows(sorted(rows, key=lambda r: (r['city'], r['id'])))
