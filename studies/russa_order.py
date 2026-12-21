import csv

with open("data/birchbark/tokens.tsv", encoding="utf-8", newline="") as f:
    rows = list(csv.DictReader(f, delimiter="\t"))
for key in ("St_R_50", "St_R_52"):
    words = [r for r in rows if r["id"] == key]
    names = [i for i, r in enumerate(words) if r["upos"] == "PROPN"]
    kept = [i for i in names if "Fragment=Yes" not in words[i]["features"].split("|")]
    def pair(indices):
        return " ".join(words[i]["lemma"] for i in indices[:2])
    print(key, pair(names), names[1] - names[0] - 1, pair(kept), sep=" / ")
