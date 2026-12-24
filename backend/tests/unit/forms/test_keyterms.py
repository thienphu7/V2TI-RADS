"""Words the cloud speech engine is told to expect, per form (spec 2026-12-24, C2)."""

from app.adapters.asr.elevenlabs import keyterms
from app.domain.common.text import tokenize
from app.forms import pack_ontology
from app.forms.keyterms import pack_keyterms
from app.services.rads.lungrads import LungRadsSystem

FORMS = "data/forms"

ONTO, _ = pack_ontology(FORMS, "lungrads-2022")


def test_lung_terms_are_phrases_of_the_pack() -> None:
    terms = pack_keyterms(ONTO)
    said = {s.lower() for k in ONTO.fields for v in ONTO.values_of(k).values() for s in v.say}
    assert set(terms) <= said and len(terms) == len(set(terms))
    assert {"nốt kính mờ", "thùy lưỡi", "bờ tua gai", "khí phế thũng"} <= set(terms)
    assert 30 < len(terms) <= 100


def test_no_number_and_no_negated_phrase_can_be_copied_into_a_transcript() -> None:
    for term in pack_keyterms(ONTO):
        assert not {"không", "chưa"} & set(term.split()), term
        assert all(t.value is None for t in tokenize(term)), term


def test_every_term_fits_the_api() -> None:
    # a refused request loses the whole dictation: at most 5 words and 50 characters a term
    for term in pack_keyterms(ONTO):
        assert len(term.split()) <= 5 and len(term) <= 50 and not set("<>{}[]\\") & set(term)


def test_the_lung_system_supplies_them() -> None:
    assert list(LungRadsSystem.load(FORMS).keyterms()) == pack_keyterms(ONTO)
    assert keyterms(pack_keyterms(ONTO)) != keyterms()
