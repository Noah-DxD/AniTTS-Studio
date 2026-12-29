"""Locale metadata, exact instruction matching and reversible text selections."""
import json
from pathlib import Path
import re
from project import read_custom

ASSETS = Path(__file__).resolve().parent / "assets"


class LanguagePack:
    def __init__(self, path):
        data = self.meta = json.loads(path.read_text(encoding="utf-8"))
        self.code = data["locale"]
        self.title = data["name"]
        self.revision = data["revision"]
        self.items = (path.parent/data["instructions"]).read_text(encoding="utf-8-sig").splitlines()
        self.known = set(self.items)
        if data["schema"]!=1 or len(self.known)!=len(self.items) or len(self.items)!=data["sizes"]["Complete"]:
            raise ValueError("Invalid instruction pack")
        self.distances = {}
        distance = re.compile(data["distance"])
        for text in self.items:
            result = distance.search(text)
            self.distances[text] = round(float(result[1])*data["units"][result[2]]) if result else 0
        self.categories = {"All instructions":self.known, "Common directions":set(self.items[:data["wordingLimit"]]),
                           "Distance guidance":{s for s,d in self.distances.items() if d}}
        for name, expr in data["categories"].items():
            matches = set(filter(re.compile(expr).search,self.items))
            if matches:
                self.categories[name]=matches

    def filter(self, category, meters, search, selected):
        query = search.casefold().strip()
        source = selected if category=="Selected" else self.items
        group = self.categories.get(category)
        for s in source:
            d = self.distances.get(s,0)
            if group is not None and s not in group:
                continue
            if meters is not None and (d <= 3000 if meters==-1 else d!=meters):
                continue
            if query in s.casefold():
                yield s

    def import_list(self,path):
        items=read_custom(path)
        return items,[s for s in items if s not in self.known]

    def template(self):
        return ("# AniTTS Studio • "+self.code+"\n"
                "# Keep one instruction per line. Preserve every space and punctuation mark.\n"
                "# Put frequent instructions first. Blank lines and lines beginning with # are ignored.\n\n"
                +"\n".join(self.items[:12])+"\n")


JAPANESE = LanguagePack(ASSETS/"ja-JP.json")
PACKS = {JAPANESE.code:JAPANESE}
