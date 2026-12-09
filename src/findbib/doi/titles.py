"""Titles: braces around the words whose capitals a BibTeX style must keep.

Styles that lowercase titles (plain, alpha...) keep what is between braces.  A
whole word is protected when

* it has a capital after its first letter ({ViT}, {LLMs}, {3D}, {PixMamba}), or
* it is a listed name (constants: acronyms, proper names, cities...), or a listed
  name followed by an ending: {Gaussians}, {Bayesian}, {Markovian}, {Korean},
  {Gaussianity}, {Mamba2};
  ("Malignant" and "Polishing" are not "Mali" and "Polish" + an ending: not protected),

and listed phrases are protected as a whole ({Monte Carlo}, {2D/3D}).  Never a part
of a word: the braces of the authors around a part of a word ({S}cam2{P}rompt,
{S}inkhorn) become braces around the word ({Scam2Prompt}, {Sinkhorn}).  The same rule for findbib and the findbib library (findbib-lib).
"""
from __future__ import annotations

import re
from typing import List, Tuple

from .constants import ACRONYMS, ALGORITHMS, CITIES, COUNTRIES, MULTI_D, PROPER_NAMES

_LISTED = ACRONYMS + ALGORITHMS + CITIES + COUNTRIES + MULTI_D + PROPER_NAMES
_WORDS = {w for w in _LISTED if re.fullmatch(r"\w+", w)}
_PHRASES = sorted((w for w in _LISTED if not re.fullmatch(r"\w+", w)), key=len, reverse=True)
# a listed name + one of these endings is still the name (Gaussians, Bayesian, Korean)
_ENDINGS = ("s", "es", "n", "ns", "an", "ans", "ian", "ians", "ese", "ity", "ities")
_STEMS = sorted((w for w in _WORDS if w[:1].isupper() and len(w) >= 4), key=len, reverse=True)
_DERIVED = re.compile(r"(?:%s)(?:%s|\d+)" % ("|".join(map(re.escape, _STEMS)),
                                            "|".join(_ENDINGS)))      # Mamba2 too


def _protect_word(m: "re.Match[str]") -> str:
    w = m[0]
    if any(c.isupper() for c in w[1:]) or w in _WORDS or _DERIVED.fullmatch(w):
        return "{" + w + "}"
    return w


def _protect_plain(text: str) -> str:
    """Protection of a text without braces (nor LaTeX commands)."""
    parts: List[Tuple[bool, str]] = [(False, text)]
    for phrase in _PHRASES:                           # "Monte Carlo", "2D/3D"...
        pattern = re.compile(r"(?<![\w{])" + re.escape(phrase) + r"(?![\w}])")
        new: List[Tuple[bool, str]] = []
        for done, piece in parts:
            if done:
                new.append((done, piece))
                continue
            pos = 0
            for m in pattern.finditer(piece):
                new.append((False, piece[pos:m.start()]))
                new.append((True, "{" + m[0] + "}"))
                pos = m.end()
            new.append((False, piece[pos:]))
        parts = new
    return "".join(t if done else re.sub(r"\w+", _protect_word, t) for done, t in parts)


# kept as they are: a group between braces ({LiFT}, {\'e}), a LaTeX command (\textdegree),
# math ($k$)
_KEEP = re.compile(r"\{(?:[^{}]|\{[^{}]*\})*\}|\\[A-Za-z]+|\\.|\$[^$]*\$")


# braces around a part of a word, as authors write them ({S}cam2{P}rompt, {LLM}s,
# {S}inkhorn): the whole word between braces instead ({Scam2Prompt}, {Sinkhorn}).  Not
# a group after an accent or a command (Schr\"{o}dinger, \underline{T}ool).
_GROUP = r"\{\{?[A-Za-z0-9]+\}?\}"               # {S}, {{SR}} (Allo{{SR}}2)
_PARTIAL = re.compile(r"(?<![\w}\\\"'`^~=.])((?:\w|%s)*(?:\w%s|%s\w)(?:\w|%s)*)"
                      % (_GROUP, _GROUP, _GROUP, _GROUP))


def _whole_word(m: "re.Match[str]") -> str:
    return "{" + m[1].replace("{", "").replace("}", "") + "}"


def protect(title: str) -> str:
    """The title with braces around the words whose capitals must be kept."""
    title = _PARTIAL.sub(_whole_word, title)
    out, pos = [], 0
    for m in _KEEP.finditer(title):
        out.append(_protect_plain(title[pos:m.start()]))
        out.append(m[0])
        pos = m.end()
    out.append(_protect_plain(title[pos:]))
    return "".join(out)
