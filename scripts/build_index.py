"""python scripts/build_index.py  -> data/index/  (reads data/corpus/manifest.json)"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from regdoc.index.store import Corpus

root = Path(__file__).resolve().parents[1]
man = json.loads((root / "data/corpus/manifest.json").read_text(encoding="utf-8"))
corpus = Corpus.from_files(
    [(d["id"], d["title"], root / "data/corpus" / d["file"]) for d in man["documents"]]
)
corpus.save(root / "data/index")
print(json.dumps(corpus.stats()))
