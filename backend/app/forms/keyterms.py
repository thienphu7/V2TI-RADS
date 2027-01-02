"""Words a form expects to hear, for a speech engine that takes a list (ElevenLabs keyterms).

They are the ``say`` phrases of the pack. Vocabulary only, as for the thyroid hotwords: no number
and no negated phrase, so a biased model cannot copy a finding the physician did not dictate.
"""

import unicodedata

from app.domain.common.text import tokenize
from app.forms.ontology import PackOntology

MAX_TERMS = 100
# the API refuses a request with a longer term, which would lose the whole dictation
MAX_WORDS, MAX_CHARS = 5, 50
_NEGATIONS = {"không", "chưa"}
_REFUSED = set("<>{}[]\\")


def _usable(term: str) -> bool:
    words = term.split()
    return (
        0 < len(words) <= MAX_WORDS
        and len(term) <= MAX_CHARS
        and not _NEGATIONS & set(words)
        and not _REFUSED & set(term)
        and all(t.value is None for t in tokenize(term))
    )


def pack_keyterms(onto: PackOntology) -> list[str]:
    """The pack's usable phrases in lower case, each once, in the order of the ontology.

    ``speech_first`` of a pack with more phrases than fit names the fields that must not be cut.
    """
    first = (onto.model_extra or {}).get("speech_first") or []
    said = (
        " ".join(unicodedata.normalize("NFC", phrase).lower().split())
        for key in dict.fromkeys([*first, *onto.fields])
        for value in onto.values_of(key).values()
        for phrase in value.say
    )
    return [term for term in dict.fromkeys(said) if _usable(term)][:MAX_TERMS]
