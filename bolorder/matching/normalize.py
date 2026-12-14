"""Turn a spoken product mention into a canonical Latin-script string.

Steps: transliterate Devanagari/Gujarati to Latin, lowercase, drop punctuation, turn sizes
into tokens ("paanch sau gram" -> "500g", "1 kilo" -> "1kg"), and drop filler words.
The same function is applied to catalog aliases, so both sides end up in the same form.
"""

from __future__ import annotations

import re
import unicodedata

from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
GUJARATI = re.compile(r"[઀-૿]")

FILLER = {
    "bhej", "bhejo", "bhejna", "bhejdo", "dena", "dijiye", "dedo", "bhai", "bhaiya", "ji",
    "please", "plz", "pls", "sir", "saab", "jaldi", "chahiye", "mujhe", "hame", "hume",
    "humko", "aur", "and", "ka", "ki", "ke", "hai", "the", "of", "moklo", "mokaljo", "apjo",
}
NUMBER_WORDS = {
    "ek": 1, "do": 2, "be": 2, "teen": 3, "tran": 3, "char": 4, "chaar": 4, "paanch": 5,
    "panch": 5, "chhe": 6, "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "bees": 20,
    "pachees": 25, "tees": 30, "pachas": 50, "dhai": 2.5, "paav": 0.25, "pav": 0.25,
    "aadha": 0.5, "adha": 0.5, "aadho": 0.5, "dedh": 1.5, "sava": 1.25, "pandrah": 15,
    "dus": 10, "bis": 20, "tis": 30, "chalis": 40, "chaalis": 40, "chalees": 40,
    "pachaas": 50, "pachchis": 25, "pachhattar": 75, "pachattar": 75,
    "adadho": 0.5, "addho": 0.5, "adadha": 0.5, "pamdrah": 15, "pachahattar": 75,
    "pachchees": 25, "pachchis.": 25,
}
PRICE_SUFFIX = {"wala", "wale", "wali", "waala", "waale", "waali", "vala", "vale", "vali",
                "valu", "vadu", "vada", "vadi"}
MULTIPLIERS = {"sau": 100, "so": 100, "hazaar": 1000, "hajar": 1000, "hazar": 1000}
SIZE_UNITS = {
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g", "gramm": "g",
    "kg": "kg", "kilo": "kg", "kgs": "kg", "kilogram": "kg",
    "ml": "ml", "l": "l", "ltr": "l", "litre": "l", "liter": "l", "litres": "l",
}
CONSONANT_A = re.compile(r"(?<=[bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ])a$")
SYNONYMS = {"chay": "chai", "cha": "chai", "chaa": "chai", "chaay": "chai", "chaha": "chai",
            "biskit": "biscuit", "biskut": "biscuit", "sabu": "sabun", "tael": "tel",
            "litar": "litre", "primiyam": "premium", "primium": "premium", "kilu": "kilo",
            "gramm": "gram", "rupiya": "rupaye", "rs": "rupaye", "rupiye": "rupaye",
            "rupaya": "rupaye", "rupee": "rupaye", "rupees": "rupaye",
            "emael": "ml", "emel": "ml", "emal": "ml", "mili": "ml", "lItar": "litre",
            "litar.": "litre", "liter": "litre", "lit": "litre", "kilogram": "kilo"}
SIZE_TOKEN = re.compile(r"^\d+(?:\.\d+)?(?:g|kg|ml|l)$")


def size_tokens(normalized: str) -> set[str]:
    """Size tokens such as '500g' or '1kg' in a normalized string."""
    return {t for t in normalized.split() if SIZE_TOKEN.match(t)}


def price_point(normalized: str) -> int | None:
    """'10 wala', 'das rupaye wale' or 'dus vadu' -> 10."""
    tokens = normalized.split()
    for i, t in enumerate(tokens):
        if t in PRICE_SUFFIX and i > 0:
            j = i - 1
            if tokens[j] == "rupaye" and j > 0:
                j -= 1
            value = _number_value([tokens[j]])
            if value is not None and value >= 5:
                return int(value)
    return None


INDIC_DIGITS = str.maketrans("०१२३४५६७८९૦૧૨૩૪૫૬૭૮૯", "01234567890123456789")


def to_latin(text: str) -> str:
    """Devanagari or Gujarati script -> lowercase Latin; Latin text is returned unchanged
    except for Indic digits, which become 0-9."""
    return _to_latin(text)


# Vowels ITRANS does not cover: the "candra o" of English loanwords (ऑयल = oil).
CANDRA_O = str.maketrans({"ऑ": "ओ", "ॉ": "ो", "ઑ": "ઓ", "ૉ": "ો"})


def _to_latin(text: str) -> str:
    text = unicodedata.normalize("NFC", text).translate(INDIC_DIGITS).translate(CANDRA_O)
    if DEVANAGARI.search(text):
        text = transliterate(text, sanscript.DEVANAGARI, sanscript.ITRANS)
    elif GUJARATI.search(text):
        text = transliterate(text, sanscript.GUJARATI, sanscript.ITRANS)
    else:
        return text
    # ITRANS spells the inherent vowel at word ends as lowercase "a" ("chAya"); spoken
    # Hinglish drops it. A long vowel is uppercase "A" ("AdhA"), so it must survive:
    # drop the schwa before lowercasing.
    # Anusvara "M" is "m" before p/b/m and "n" elsewhere: पांच -> panch, सिंगतेल -> singtel.
    text = re.sub(r"M(?=[pPbBm])", "m", text).replace("M", "n")
    words = re.sub(r"[^A-Za-z0-9 ]", "", text).split()
    return " ".join((CONSONANT_A.sub("", w) if len(w) > 2 else w).lower() for w in words)


_PHON_SUBS = (("qu", "kv"), ("tch", "C"), ("ch", "C"), ("sh", "s"), ("ph", "f"), ("bh", "b"),
              ("kh", "k"), ("gh", "g"), ("th", "t"), ("dh", "d"), ("jh", "j"), ("ck", "k"),
              ("q", "k"), ("x", "ks"), ("z", "j"), ("w", "v"), ("c", "k"), ("C", "c"))


def _phonetic_word(w: str) -> str:
    if any(ch.isdigit() for ch in w):
        return w                      # sizes like 500g stay exact
    for a, b in _PHON_SUBS:
        w = w.replace(a, b)
    starts_with_vowel = w[:1] in "aeiouy"
    body = re.sub(r"[aeiouyh]", "", w)
    body = re.sub(r"(.)\1+", r"\1", body)
    return ("a" + body) if starts_with_vowel else body


def phonetic(normalized: str) -> str:
    """A sound-alike key for an already normalized string: consonant skeleton with
    ph/f, c/k, z/j, w/v merged and vowels dropped, so spellings that come out of Devanagari
    ("nimbas glukoz", "sanaphlavar oyal") meet the catalog's ("nimbus glucose",
    "sunflower oil")."""
    return " ".join(p for p in (_phonetic_word(w) for w in normalized.split()) if p)


def _number_value(words: list[str]) -> float | None:
    if not words:
        return None
    if len(words) == 1 and words[0].replace(".", "", 1).isdigit():
        return float(words[0])
    total, current = 0.0, None
    for w in words:
        if w in NUMBER_WORDS:
            current = NUMBER_WORDS[w]
        elif w in MULTIPLIERS:
            total += (current or 1) * MULTIPLIERS[w]
            current = None
        else:
            return None
    return total + (current or 0)


def _size_tokens(tokens: list[str]) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        glued = re.fullmatch(r"(\d+(?:\.\d+)?)([a-z]+)", tok)
        if glued and glued.group(2) in SIZE_UNITS:
            out.append(_fmt(float(glued.group(1)), SIZE_UNITS[glued.group(2)]))
            i += 1
            continue
        if tok in SIZE_UNITS and out:
            # look back over up to 3 number tokens
            for back in (3, 2, 1):
                if len(out) >= back:
                    value = _number_value(out[-back:])
                    if value is not None:
                        del out[-back:]
                        out.append(_fmt(value, SIZE_UNITS[tok]))
                        break
            else:
                out.append(tok)
            i += 1
            continue
        out.append(tok)
        i += 1
    return out


def _fmt(value: float, unit: str) -> str:
    if unit == "kg" and value < 1:
        value, unit = value * 1000, "g"
    if unit == "l" and value < 1:
        value, unit = value * 1000, "ml"
    if unit == "g" and value >= 1000 and value % 1000 == 0:
        value, unit = value / 1000, "kg"
    if unit == "ml" and value >= 1000 and value % 1000 == 0:
        value, unit = value / 1000, "l"
    return f"{value:g}{unit}"


def normalize(text: str) -> str:
    text = _to_latin(text).lower()
    text = re.sub(r"[^a-z0-9. ]+", " ", text)
    tokens = [SYNONYMS.get(t.strip("."), t.strip(".")) for t in text.split() if t.strip(".")]
    tokens = _size_tokens(tokens)
    return " ".join(t for t in tokens if t not in FILLER)
