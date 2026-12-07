"""Matches the supplier names people type in the Excel files to SAP vendor numbers.

The same supplier is written many ways: 'PERKASA INDUSTRIES SDN BHD', 'Perkasa Industries',
'Stuttgart Technik'. SAP's vendor list (LFA1) is the master. Three tries, strictest first:
1. same name once case, punctuation and endings like SDN BHD or GMBH are ignored
2. short name: the typed name is the start of exactly one SAP name
3. close spelling: catches typos, only when one SAP name is clearly the closest
A name that passes none of these is reported as unmatched, never guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

_LEGAL_ENDINGS = ("SDN BHD", "BHD", "CO LTD", "LTD", "LIMITED", "GMBH", "INC", "JSC", "CORP",
                  "CORPORATION", "PTE", "PLC", "LLC")
CLOSE_SPELLING = 0.85


def normalise(name: str) -> str:
    """'Perkasa Industries Sdn. Bhd.' -> 'PERKASA INDUSTRIES'"""
    text = re.sub(r"[^A-Z0-9 ]", " ", name.upper().replace("&", " AND "))
    text = " ".join(text.split())
    stripped = True
    while stripped:
        stripped = False
        for ending in _LEGAL_ENDINGS:
            if text.endswith(" " + ending):
                text = text[: -len(ending)].strip()
                stripped = True
    return text


@dataclass(frozen=True)
class SupplierMatch:
    vendor: str | None  # SAP vendor number, or None when there is no match
    method: str  # "same name", "short name", "close spelling" or "no match"
    score: float  # 1.0 for the first two methods, the spelling similarity otherwise


class SupplierMatcher:
    def __init__(self, vendor_names: dict[str, str]):
        """vendor_names: SAP vendor number -> SAP name (from LFA1)."""
        self._names = {vendor: normalise(name) for vendor, name in vendor_names.items()}
        self._cache: dict[str, SupplierMatch] = {}

    def match(self, raw: str) -> SupplierMatch:
        key = normalise(raw)
        if key not in self._cache:
            self._cache[key] = self._match(key)
        return self._cache[key]

    def _match(self, key: str) -> SupplierMatch:
        if not key:
            return SupplierMatch(None, "no match", 0.0)
        same = [v for v, name in self._names.items() if name == key]
        if len(same) == 1:
            return SupplierMatch(same[0], "same name", 1.0)

        short = [v for v, name in self._names.items() if name.startswith(key + " ")]
        if len(short) == 1:
            return SupplierMatch(short[0], "short name", 1.0)

        # Compare with each full SAP name and with its first words, so a short name with a typo still matches.
        words = len(key.split())
        scores = []
        for vendor, name in self._names.items():
            first_words = " ".join(name.split()[:words])
            score = max(SequenceMatcher(None, key, name).ratio(), SequenceMatcher(None, key, first_words).ratio())
            scores.append((score, vendor))
        scores.sort(reverse=True)
        best_score, best_vendor = scores[0]
        runner_up = scores[1][0] if len(scores) > 1 else 0.0
        if best_score >= CLOSE_SPELLING and best_score - runner_up >= 0.05:
            return SupplierMatch(best_vendor, "close spelling", round(best_score, 3))
        return SupplierMatch(None, "no match", round(best_score, 3))
