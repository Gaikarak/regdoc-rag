import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import pytest
from regdoc.index.store import Corpus
from regdoc.index.vector import HashEmbedder

FIX = pathlib.Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def corpus():
    return Corpus.from_files([("synth", "Synthetic Records Rule", FIX / "synthetic_rule.md")], HashEmbedder())
