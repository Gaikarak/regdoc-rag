"""python -m regdoc "How long must batch records be kept?"   (prints the cited answer)"""

import sys

from .service import RagService


def main() -> int:
    if len(sys.argv) < 2:
        print('usage: python -m regdoc "your question"')
        return 2
    a = RagService.from_dir().ask(" ".join(sys.argv[1:]))
    print(a.answer)
    for c in a.citations:
        print(f"  [{c.n}] {c.doc_title} {c.section} {c.heading}")
    print(f"mode={a.mode} evidence={a.evidence_score} support={a.support}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
