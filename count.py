"""Count unique catalogue entries, rejecting partial or ambiguous lists."""
import collections
import csv
import pathlib
import re
import sys
import urllib.request

URL = "https://gramoty.ru/birchbark/document/list/"
html = (pathlib.Path(sys.argv[1]).read_text(encoding="utf8") if len(sys.argv)>1
        else urllib.request.urlopen(URL, timeout=60).read().decode())
links = re.findall(r'href="/birchbark/document/show/([^"]+)"', html)
total = re.search(r'Найдено грамот:\D*([0-9]+)', html)
if not total or len(set(links)) != len(links) or int(total[1]) != len(links) or not links:
    sys.exit("Проверьте полноту таблицы и уникальность адресов")
counts = collections.Counter(link.split('/')[0] for link in links)
writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(["city","entries"])
writer.writerows(sorted(counts.items()))
