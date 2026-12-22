import json
import pytest

from regdoc.answer import ABSTAIN_TEXT
from regdoc.index.store import Corpus
from regdoc.index.vector import HashEmbedder
from regdoc.ingest.chunk import chunk_sections
from regdoc.ingest.parse import RawSection, parse_ecfr_xml
from regdoc.retrieve import RetrieveConfig, Retriever, rrf
from regdoc.service import RagService
from regdoc.textutil import find_refs


# ---------- ingestion ----------
def test_markdown_corpus_structure(corpus):
    assert len(corpus.chunks) == 10 and corpus.graph.stats()["edges"] == 4
    c = next(c for c in corpus.chunks if c.sec_id == "1.4")
    assert (
        c.id == "synth:1.4#0" and c.refs == ["1.6"] and c.section == "§ 1.4" and c.heading == "Audit trails"
    )


def test_find_refs_variants():
    assert find_refs("see § 11.10(a), section 211.68 and Part 11.3; also §§ 1.5") == [
        "11.10",
        "211.68",
        "11.3",
        "1.5",
    ]


def test_long_sections_split_but_keep_address():
    big = RawSection(
        "9.9",
        "Long",
        [("word " * 120).strip(), ("more " * 120).strip(), ("tail " * 120).strip() + " see § 9.1."],
    )
    cs = chunk_sections("d", "Doc", [big], max_words=170)
    assert (
        len(cs) == 3
        and {c.sec_id for c in cs} == {"9.9"}
        and cs[-1].refs == ["9.1"]
        and cs[1].id == "d:9.9#1"
    )


def test_ecfr_xml_parser():
    x = (
        '<ECFR><DIV5 TYPE="PART"><HEAD>PART 11</HEAD><DIV6 TYPE="SUBPART"><HEAD>Subpart B</HEAD>'
        '<DIV8 TYPE="SECTION" N="§ 11.10"><HEAD>§ 11.10   Controls for closed systems.</HEAD><P>Intro text.</P><P>(a) Validation. See § 11.30.</P></DIV8>'
        "</DIV6></DIV5></ECFR>"
    )
    s = parse_ecfr_xml(x)
    assert (
        s[0].sec_id == "11.10"
        and s[0].heading == "Controls for closed systems"
        and len(s[0].paragraphs) == 2
        and s[0].path[-1] == "Subpart B"
    )


# ---------- retrieval ----------
def test_rrf_math():
    out = rrf({"a": [10, 20], "b": [20, 30]}, {"a": 1.0, "b": 1.0}, k=60)
    assert out[20]["a"] == pytest.approx(1 / 62) and out[20]["b"] == pytest.approx(1 / 61)
    assert sum(out[20].values()) > sum(out[10].values()) > sum(out[30].values())


def test_basic_relevance(corpus):
    r = Retriever(corpus)
    top = r.retrieve("How often must passwords be changed?", RetrieveConfig(mode="bm25", k=3))
    assert top[0].chunk.sec_id == "1.3"
    top = r.retrieve("What must a signed record display?", RetrieveConfig(k=3))
    assert top[0].chunk.sec_id == "1.7"


def test_graph_recovers_multihop_that_text_search_misses(corpus, monkeypatch):
    """'1.6 Archival period' never shares vocabulary with the question; only the § 1.4 -> § 1.6 edge finds it."""
    monkeypatch.setattr(corpus.vec, "search", lambda q, k=20: [])  # isolate lexical + graph: dense is off
    r, q = Retriever(corpus), "How long must audit trail documentation be retained?"
    base = [p.chunk.sec_id for p in r.retrieve(q, RetrieveConfig(mode="bm25", k=5))]
    graph = r.retrieve(q, RetrieveConfig(mode="hybrid+graph", k=5))
    plain = [p.chunk.sec_id for p in r.retrieve(q, RetrieveConfig(mode="hybrid", k=4))]
    assert "1.6" not in base and "1.6" not in plain and "1.6" in [p.chunk.sec_id for p in graph]
    assert "graph" in next(p for p in graph if p.chunk.sec_id == "1.6").sources


def test_explicit_section_reference_is_honoured(corpus):
    top = Retriever(corpus).retrieve("explain § 1.8 please", RetrieveConfig(k=2))
    assert top[0].chunk.sec_id == "1.8" and "exact" in top[0].sources


def test_bad_mode_rejected(corpus):
    with pytest.raises(ValueError):
        Retriever(corpus).retrieve("x", RetrieveConfig(mode="magic"))


# ---------- answering ----------
def test_answer_is_cited_verbatim_and_supported(corpus):
    svc = RagService(corpus)
    a = svc.ask("How often must passwords be changed?")
    assert not a.abstained and a.citations and "[1]" in a.answer and a.support >= 0.7
    by_id = {c.id: c for c in corpus.chunks}
    for cit in a.citations:  # quote must literally exist in the cited chunk
        assert cit.quote.replace("  ", " ") in " ".join(by_id[cit.chunk_id].text.split())
    assert "90 days" in a.answer


def test_abstains_out_of_domain_and_names_nearest(corpus):
    a = RagService(corpus).ask("What is the capital of France and who painted the Mona Lisa?")
    assert a.abstained and a.answer.startswith(ABSTAIN_TEXT) and a.citations == []


def test_multihop_answer_cites_both_sections(corpus):
    a = RagService(corpus).ask("How long must audit trail documentation be retained?")
    secs = {c.section for c in a.citations}
    assert {"§ 1.4", "§ 1.6"} <= secs and "three years" in a.answer


def test_input_validation(corpus):
    svc = RagService(corpus)
    for bad in ["", "   ", "x" * 1001]:
        with pytest.raises(ValueError):
            svc.ask(bad)


class FakeLLM:
    name = "fake"

    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def complete(self, system, user):
        self.calls += 1
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def _svc(corpus, reply):
    return RagService(corpus, FakeLLM(reply))


def test_llm_answer_accepted_when_grounded(corpus):
    good = json.dumps(
        {"sentences": [{"text": "Passwords must be changed at least every 90 days.", "cites": [1]}]}
    )
    a = _svc(corpus, good).ask("How often must passwords be changed?")
    assert a.mode == "llm" and a.support >= 0.6 and a.citations[0].section == "§ 1.3"


@pytest.mark.parametrize(
    "reply,why",
    [
        (
            json.dumps(
                {
                    "sentences": [
                        {
                            "text": "Operators must wear blue helmets near quantum reactors daily.",
                            "cites": [1],
                        }
                    ]
                }
            ),
            "hallucinated",
        ),
        (json.dumps({"sentences": [{"text": "Passwords change every 90 days.", "cites": []}]}), "uncited"),
        ("not json at all", "bad json"),
        (RuntimeError("provider down"), "outage"),
    ],
)
def test_unsafe_llm_output_falls_back_to_extractive(corpus, reply, why):
    a = _svc(corpus, reply).ask("How often must passwords be changed?")
    assert a.mode == "llm->extractive" and "90 days" in a.answer, why
    assert a.support >= 0.7


def test_persistence_roundtrip_and_embedder_guard(corpus, tmp_path):
    corpus.save(tmp_path)
    c2 = Corpus.load(tmp_path, HashEmbedder())
    assert len(c2.chunks) == len(corpus.chunks) and (c2.vec.mat == corpus.vec.mat).all()
    meta = json.loads((tmp_path / "meta.json").read_text())
    meta["embedder"] = "other"
    (tmp_path / "meta.json").write_text(json.dumps(meta))
    with pytest.raises(RuntimeError, match="rebuild"):
        Corpus.load(tmp_path, HashEmbedder())
