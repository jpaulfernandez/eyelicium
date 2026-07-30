"""Human-readable vocabulary for every feature the model uses.

Feature names are engineering identifiers; putting them in front of a creator
produces sentences like "higher than average on title has exclamation". Each
feature carries the parts needed to compose a clean sentence — a subject, an
optional pair of comparative adjectives, and a noun phrase — so the copy is
generated rather than hand-written, and never doubles a word ("This title has
an exclamation mark in the title").

Two sentence shapes:

- Continuous, with adjectives: *The thumbnail is brighter than average.*
- Continuous, without:         *The thumbnail has more on-image text than average.*
- Binary and counts:           *The title has no brackets.*
"""

from __future__ import annotations

from typing import Dict, NamedTuple, Optional

CONTINUOUS = "continuous"
BINARY = "binary"
COUNT = "count"

PERCENT = "percent"
CHARS = "chars"
PLAIN = "plain"

THUMBNAIL = "thumbnail"
TITLE = "title"


class Term(NamedTuple):
    label: str           # for tables: "on-image text"
    subject: str         # "thumbnail" or "title"
    kind: str
    unit: str
    noun: str            # for has-clauses: "brackets", "ALL-CAPS words"
    adj_more: Optional[str] = None   # "brighter"
    adj_less: Optional[str] = None   # "darker"


def _t(
    label: str,
    subject: str,
    unit: str = PLAIN,
    adj_more: str | None = None,
    adj_less: str | None = None,
    noun: str | None = None,
) -> Term:
    return Term(label, subject, CONTINUOUS, unit, noun or label, adj_more, adj_less)


def _b(label: str, noun: str, subject: str = TITLE) -> Term:
    return Term(label, subject, BINARY, PLAIN, noun)


def _n(label: str, noun: str, subject: str = TITLE, unit: str = PLAIN) -> Term:
    return Term(label, subject, COUNT, unit, noun)


VOCABULARY: Dict[str, Term] = {
    # Exposure and tone
    "brightness_mean": _t("brightness", THUMBNAIL, PERCENT, "brighter", "darker"),
    "brightness_std": _t("variation in brightness", THUMBNAIL, PERCENT),
    "dark_pixel_frac": _t("deep shadow", THUMBNAIL, PERCENT),
    "bright_pixel_frac": _t("blown-out highlights", THUMBNAIL, PERCENT),
    "contrast_rms": _t("contrast", THUMBNAIL, PLAIN, "punchier", "flatter"),
    # Colour
    "saturation_mean": _t("colour saturation", THUMBNAIL, PERCENT, "more saturated", "more muted"),
    "saturation_std": _t("variation in saturation", THUMBNAIL, PERCENT),
    "vivid_pixel_frac": _t("vivid colour", THUMBNAIL, PERCENT),
    "colorfulness": _t("colour variety", THUMBNAIL, PLAIN, "more colourful", "less colourful"),
    "warm_hue_frac": _t("warm colour", THUMBNAIL, PERCENT, "warmer", "cooler"),
    "red_frac": _t("red", THUMBNAIL, PERCENT),
    "hue_entropy": _t("colour-wheel spread", THUMBNAIL, PLAIN,
                      "more varied in palette", "more focused in palette"),
    "dominant_color_frac": _t("dominance by one colour", THUMBNAIL, PERCENT,
                              "more dominated by a single colour", "more evenly mixed in colour"),
    # Structure
    "edge_density": _t("visual detail", THUMBNAIL, PERCENT, "busier", "cleaner"),
    "detail_energy": _t("fine detail", THUMBNAIL, PLAIN, "sharper", "softer"),
    "center_border_contrast": _t("centre-to-edge separation", THUMBNAIL, PLAIN),
    "luma_third_spread": _t("left-middle-right balance", THUMBNAIL, PLAIN,
                            "more lopsided", "more evenly weighted"),
    # Text
    "text_area_frac": _t("on-image text", THUMBNAIL, PERCENT),
    "text_region_count": _t("number of text elements", THUMBNAIL, PLAIN),
    "text_band_concentration": _t("text tidiness", THUMBNAIL, PLAIN,
                                  "more neatly arranged in its text", "looser in its text layout"),
    # Faces
    "skin_area_frac": _t("skin-tone area", THUMBNAIL, PERCENT),
    "largest_skin_blob_frac": _t("largest face-like area", THUMBNAIL, PERCENT,
                                 "bigger in its largest face-like area",
                                 "smaller in its largest face-like area"),
    "skin_blob_count": _n("skin-tone regions", "skin-tone regions", THUMBNAIL),
    # Title
    "title_length": _t("title length", TITLE, CHARS, "longer", "shorter"),
    "title_word_count": _t("word count", TITLE, PLAIN, "wordier", "more concise"),
    "title_caps_ratio": _t("capital letters", TITLE, PERCENT,
                           "more heavily capitalised", "less heavily capitalised"),
    "title_allcaps_words": _n("ALL-CAPS words", "ALL-CAPS words"),
    "title_avg_word_length": _t("average word length", TITLE, PLAIN,
                                "made of longer words", "made of shorter words"),
    "title_digit_count": _n("numbers", "numbers"),
    "title_has_question": _b("question mark", "a question mark"),
    "title_has_exclamation": _b("exclamation mark", "an exclamation mark"),
    "title_has_bracket": _b("brackets", "brackets"),
    "title_symbol_frac": _t("punctuation", TITLE, PERCENT,
                            "more heavily punctuated", "more lightly punctuated"),
    "title_emoji_count": _n("emoji", "emoji"),
}

# Scaling applied at extraction time, needed to render a value in real units.
_SCALE_BACK = {
    "title_length": 120,
    "title_word_count": 25,
    "title_allcaps_words": 6,
    "title_avg_word_length": 12,
    "title_digit_count": 8,
    "title_emoji_count": 5,
    "skin_blob_count": 10,
}


def term(name: str) -> Term:
    """Vocabulary entry, falling back to a readable form of the raw name."""
    if name in VOCABULARY:
        return VOCABULARY[name]
    readable = name.replace("_", " ")
    subject = TITLE if name.startswith("title_") else THUMBNAIL
    return Term(readable, subject, CONTINUOUS, PLAIN, readable)


def label(name: str) -> str:
    return term(name).label


def display_value(name: str, value: float) -> str:
    """Render a feature value in the units a person would recognise."""
    entry = term(name)
    if entry.kind == BINARY:
        return "yes" if value >= 0.5 else "no"
    if name in _SCALE_BACK:
        return f"{value * _SCALE_BACK[name]:.0f}"
    if entry.unit == PERCENT:
        return f"{value * 100:.1f}%"
    if entry.unit == CHARS:
        return f"{value * 120:.0f} chars"
    return f"{value:.3f}"


def _subject_phrase(entry: Term) -> str:
    return "The thumbnail" if entry.subject == THUMBNAIL else "The title"


def _clause(name: str, higher: bool) -> str:
    """The part after the subject: 'is brighter than average', 'has no brackets'."""
    entry = term(name)

    if entry.kind == BINARY:
        return f"has {entry.noun}" if higher else f"has no {entry.noun}"

    if entry.kind == COUNT:
        return f"has more {entry.noun} than average" if higher else f"has fewer {entry.noun} than average"

    if entry.adj_more and entry.adj_less:
        return f"is {entry.adj_more if higher else entry.adj_less} than average"

    return f"has {'more' if higher else 'less'} {entry.noun} than average"


def describe_direction(name: str, higher: bool) -> str:
    """Short phrase for channel-history copy: 'more on-image text', 'brighter images'."""
    entry = term(name)
    if entry.kind == BINARY:
        return entry.noun if higher else f"no {entry.noun}"
    if entry.kind == COUNT:
        return f"more {entry.noun}" if higher else f"fewer {entry.noun}"
    if entry.adj_more and entry.adj_less:
        return f"{entry.adj_more} {entry.subject}s" if higher else f"{entry.adj_less} {entry.subject}s"
    return f"{'more' if higher else 'less'} {entry.noun}"


def candidate_sentence(name: str, higher: bool, helping: bool) -> str:
    """Why one measurement helped or hurt this candidate."""
    entry = term(name)
    verdict = "stronger" if helping else "weaker"
    return (
        f"{_subject_phrase(entry)} {_clause(name, higher)}, which the model links to "
        f"{verdict} relative performance."
    )


def advantage_sentence(name: str, winner: str, winner_is_higher: bool) -> str:
    """Which option a measurement favours, stated in the right direction.

    Direction matters: on features the model weights negatively, the *lower*
    value wins, and saying "B is stronger on face area" when B has less of it
    would be backwards.
    """
    entry = term(name)

    if entry.kind == BINARY:
        has = f"has {entry.noun}" if winner_is_higher else f"has no {entry.noun}"
        return f"Option {winner} {has}, which the model prefers here."

    if entry.kind == COUNT:
        return (
            f"Option {winner} has {'more' if winner_is_higher else 'fewer'} {entry.noun}, "
            "which the model prefers here."
        )

    if entry.adj_more and entry.adj_less:
        adjective = entry.adj_more if winner_is_higher else entry.adj_less
        return f"Option {winner} is {adjective}, which the model prefers here."

    return (
        f"Option {winner} has {'more' if winner_is_higher else 'less'} {entry.noun}, "
        "which the model prefers here."
    )
