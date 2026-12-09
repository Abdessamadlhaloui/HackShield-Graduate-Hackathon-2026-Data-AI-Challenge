"""Deterministic normalization helpers for amounts, dates, and FR/EN vehicle zones."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal


@dataclass(frozen=True)
class ParsedAmount:
    """Normalized monetary amount with currency and confidence."""

    amount: float | None
    currency: str
    confidence: float
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ParsedDate:
    """Normalized ISO date or explicit ambiguity marker."""

    iso_date: str | None
    ambiguous: bool
    confidence: float
    warnings: list[str] = field(default_factory=list)


_FRENCH_MONTHS: dict[str, int] = {
    "janvier": 1,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
}

_ENGLISH_MONTHS: dict[str, int] = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}

_ZONE_PART_MAP: dict[str, str] = {
    "portiere": "door",
    "porte": "door",
    "door": "door",
    "aile": "fender",
    "fender": "fender",
    "wing": "fender",
    "pare-chocs": "bumper",
    "parechocs": "bumper",
    "bumper": "bumper",
    "capot": "hood",
    "hood": "hood",
    "bonnet": "hood",
    "coffre": "trunk",
    "trunk": "trunk",
    "toit": "roof",
    "roof": "roof",
}

_ZONE_POSITION_MAP: dict[str, str] = {
    "avant": "front",
    "front": "front",
    "arriere": "rear",
    "rear": "rear",
    "gauche": "left",
    "left": "left",
    "droit": "right",
    "droite": "right",
    "right": "right",
    "lateral": "side",
    "laterale": "side",
    "side": "side",
}


def strip_accents(text: str) -> str:
    """Fold Unicode accents to ASCII for deterministic matching."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def parse_amount_value(raw: str) -> ParsedAmount | None:
    """Parse monetary amount with currency detection and separator disambiguation."""
    text = raw.strip()
    if not text:
        return None

    # Detect currency explicitly
    currency = "EUR"
    upper = text.upper()
    if re.search(r"\bMAD\b|\bDH\b", upper):
        currency = "MAD"
    elif re.search(r"\bUSD\b|\$", upper):
        currency = "USD"
    elif re.search(r"\bGBP\b|£", upper):
        currency = "GBP"
    elif re.search(r"\bCHF\b", upper):
        currency = "CHF"
    elif re.search(r"\bEUR\b|€|\bEUROS?\b", upper):
        currency = "EUR"

    # Extract numeric core (digits, spaces, NBSP, dots, commas)
    m_num = re.search(r"([0-9][0-9 \u00a0\u202f.,]*)", text)
    if not m_num:
        return None

    num_str = m_num.group(1).strip()
    # Remove space / NBSP thousands separators
    compact = num_str.replace(" ", "").replace("\u00a0", "").replace("\u202f", "")
    if not compact or not any(ch.isdigit() for ch in compact):
        return None

    warnings: list[str] = []
    confidence = 0.95

    if "," in compact and "." in compact:
        last_comma = compact.rfind(",")
        last_dot = compact.rfind(".")
        if last_comma > last_dot:
            # 1.850,00 -> 1850.00
            normalized = compact.replace(".", "").replace(",", ".")
        else:
            # 1,850.00 -> 1850.00
            normalized = compact.replace(",", "")
    elif "," in compact:
        parts = compact.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            normalized = compact.replace(",", ".")
        elif len(parts) == 2 and len(parts[1]) == 3 and parts[0].isdigit():
            normalized = compact.replace(",", "")
            confidence = 0.60
            warnings.append(f"Ambiguous comma thousands/decimal separator in '{num_str}'.")
        elif all(len(p) == 3 for p in parts[1:]):
            normalized = compact.replace(",", "")
        else:
            return None
    elif "." in compact:
        parts = compact.split(".")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            normalized = compact
        elif len(parts) == 2 and len(parts[1]) == 3 and parts[0].isdigit():
            normalized = compact.replace(".", "")
            confidence = 0.60
            warnings.append(f"Ambiguous dot thousands/decimal separator in '{num_str}'.")
        elif all(len(p) == 3 for p in parts[1:]):
            normalized = compact.replace(".", "")
        else:
            return None
    else:
        normalized = compact

    try:
        val = float(normalized)
    except ValueError:
        return None
    if val < 0:
        return None

    if currency != "EUR":
        warnings.append(f"Non-EUR currency '{currency}' detected; must not be treated as EUR.")

    return ParsedAmount(
        amount=val,
        currency=currency,
        confidence=confidence,
        warnings=warnings,
    )


def parse_date_value(raw: str) -> ParsedDate | None:
    """Parse ISO, European numeric, and French/English month-name dates.

    Slash-separated dates where both day and month <= 12 and day != month are
    marked ambiguous with lowered confidence rather than guessed.
    """
    text = raw.strip()
    if not text:
        return None

    # 1. ISO date or ISO datetime
    m_iso = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[T\s].*)?$", text)
    if m_iso:
        try:
            iso = date.fromisoformat(m_iso.group(1)).isoformat()
            return ParsedDate(iso_date=iso, ambiguous=False, confidence=0.95)
        except ValueError:
            return None

    # 2. Slash-separated numeric: DD/MM/YYYY (or ambiguous MM/DD/YYYY)
    m_slash = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", text)
    if m_slash:
        a, b, yr = int(m_slash.group(1)), int(m_slash.group(2)), int(m_slash.group(3))
        if 1 <= a <= 12 and 1 <= b <= 12 and a != b:
            return ParsedDate(
                iso_date=None,
                ambiguous=True,
                confidence=0.45,
                warnings=[f"Ambiguous slash date '{text}' (could be DD/MM or MM/DD)."],
            )
        try:
            if a > 12:
                iso = date(yr, b, a).isoformat()
            elif b > 12:
                iso = date(yr, a, b).isoformat()
            else:
                # a == b <= 12
                iso = date(yr, b, a).isoformat()
            return ParsedDate(iso_date=iso, ambiguous=False, confidence=0.92)
        except ValueError:
            return None

    # 3. Dash or dot European numeric: DD-MM-YYYY or DD.MM.YYYY
    m_eu = re.match(r"^(\d{1,2})[-.](\d{1,2})[-.](\d{4})$", text)
    if m_eu:
        d, m, yr = int(m_eu.group(1)), int(m_eu.group(2)), int(m_eu.group(3))
        try:
            iso = date(yr, m, d).isoformat()
            return ParsedDate(iso_date=iso, ambiguous=False, confidence=0.90)
        except ValueError:
            return None

    # 4. French or English month names
    folded = strip_accents(text).lower()
    m_fr = re.match(r"^(\d{1,2})\s+([a-z]+)\s+(\d{4})$", folded)
    if m_fr:
        day_i = int(m_fr.group(1))
        mon_name = m_fr.group(2)
        yr_i = int(m_fr.group(3))
        mon_i = _FRENCH_MONTHS.get(mon_name) or _ENGLISH_MONTHS.get(mon_name)
        if mon_i:
            try:
                return ParsedDate(iso_date=date(yr_i, mon_i, day_i).isoformat(), ambiguous=False, confidence=0.92)
            except ValueError:
                return None

    m_en = re.match(r"^([a-z]+)\s+(\d{1,2}),?\s+(\d{4})$", folded)
    if m_en:
        mon_i = _ENGLISH_MONTHS.get(m_en.group(1))
        day_i = int(m_en.group(2))
        yr_i = int(m_en.group(3))
        if mon_i:
            try:
                return ParsedDate(iso_date=date(yr_i, mon_i, day_i).isoformat(), ambiguous=False, confidence=0.92)
            except ValueError:
                return None

    return None


def parse_flexible_iso_date(raw: str) -> date | None:
    """Parse ISO date or ISO datetime with timezone for claim ingestion."""
    text = raw.strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def normalize_zone_tokens(zone_text: str) -> tuple[set[str], set[str]]:
    """Return (canonical_parts, canonical_positions) from FR/EN zone wording."""
    folded = strip_accents(zone_text).lower()
    raw_tokens = re.findall(r"[a-z]+(?:-[a-z]+)*", folded)
    parts: set[str] = set()
    positions: set[str] = set()
    for tok in raw_tokens:
        if tok in _ZONE_PART_MAP:
            parts.add(_ZONE_PART_MAP[tok])
        elif tok in _ZONE_POSITION_MAP:
            positions.add(_ZONE_POSITION_MAP[tok])
    return parts, positions


def zones_match(
    est_zones: list[str],
    img_zones: list[str],
) -> Literal["match", "mismatch", "unknown"]:
    """Compare FR/EN estimate and image zones using canonical alias normalization."""
    est_parts: set[str] = set()
    est_pos: set[str] = set()
    for z in est_zones:
        p, pos = normalize_zone_tokens(z)
        est_parts.update(p)
        est_pos.update(pos)

    img_parts: set[str] = set()
    img_pos: set[str] = set()
    for z in img_zones:
        p, pos = normalize_zone_tokens(z)
        img_parts.update(p)
        img_pos.update(pos)

    if not est_parts or not img_parts:
        return "unknown"

    if not (est_parts & img_parts):
        return "mismatch"

    # If both specify front/rear or left/right and they explicitly conflict, flag mismatch
    if ("front" in est_pos and "rear" in img_pos) or ("rear" in est_pos and "front" in img_pos):
        return "mismatch"
    if ("left" in est_pos and "right" in img_pos) or ("right" in est_pos and "left" in img_pos):
        return "mismatch"

    return "match"
