"""Hinglish and Indian-English code-switching voice parser with self-correction resolution."""

from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz, process

from sutra_khata.models import (
    ParsedLineItem,
    SelfCorrection,
    VoiceIntent,
    VoiceParseResult,
)

# Default Indian Kirana SKU catalog for entity grounding and price inference.
DEFAULT_CATALOG: tuple[dict[str, object], ...] = (
    {
        "sku_id": "SKU-AATA-01",
        "name": "Aashirvaad Aata",
        "unit": "kg",
        "price": 46.0,
        "aliases": ("aata", "atta", "wheat flour", "gehu aata", "aashirvaad"),
    },
    {
        "sku_id": "SKU-CHAWAL-02",
        "name": "Basmati Chawal",
        "unit": "kg",
        "price": 92.0,
        "aliases": ("chawal", "rice", "basmati", "basmati chawal", "kolam"),
    },
    {
        "sku_id": "SKU-DAL-03",
        "name": "Toor Dal",
        "unit": "kg",
        "price": 154.0,
        "aliases": ("toor dal", "arhar dal", "dal", "tuvar dal", "moong dal"),
    },
    {
        "sku_id": "SKU-DOODH-04",
        "name": "Amul Taaza Milk",
        "unit": "pkt",
        "price": 28.0,
        "aliases": ("doodh", "dudh", "milk", "amul doodh", "amul milk", "taaza"),
    },
    {
        "sku_id": "SKU-PYAAZ-05",
        "name": "Pyaaz (Onion)",
        "unit": "kg",
        "price": 44.0,
        "aliases": ("pyaaz", "pyaz", "kanda", "onion", "onions"),
    },
    {
        "sku_id": "SKU-ALOO-06",
        "name": "Aloo (Potato)",
        "unit": "kg",
        "price": 32.0,
        "aliases": ("aloo", "alu", "batata", "potato", "potatoes"),
    },
    {
        "sku_id": "SKU-TEL-07",
        "name": "Fortune Mustard Oil",
        "unit": "ltr",
        "price": 162.0,
        "aliases": ("tel", "mustard oil", "oil", "sarso tel", "fortune oil"),
    },
    {
        "sku_id": "SKU-CHINI-08",
        "name": "Chini (Sugar)",
        "unit": "kg",
        "price": 45.0,
        "aliases": ("chini", "sugar", "shakkar", "sakhar"),
    },
    {
        "sku_id": "SKU-POHA-09",
        "name": "Indori Poha",
        "unit": "kg",
        "price": 56.0,
        "aliases": ("poha", "indori poha", "chivda"),
    },
    {
        "sku_id": "SKU-CHAI-10",
        "name": "Tata Tea Gold",
        "unit": "pkt",
        "price": 140.0,
        "aliases": ("chai patti", "chai", "tea", "tata tea"),
    },
    {
        "sku_id": "SKU-PARLE-11",
        "name": "Parle-G Gold",
        "unit": "pkt",
        "price": 10.0,
        "aliases": ("parle", "parle-g", "biscuit", "biscuits"),
    },
    {
        "sku_id": "SKU-MAGGI-12",
        "name": "Maggi Noodles",
        "unit": "pkt",
        "price": 14.0,
        "aliases": ("maggi", "maggie", "noodles"),
    },
)

KNOWN_CUSTOMERS: tuple[str, ...] = (
    "Ramesh",
    "Sunita",
    "Vikram",
    "Prakash",
    "Meena",
    "Suresh",
    "Kavita",
    "Rajesh",
    "Anita",
    "Mahesh",
)

FILLER_PATTERNS: tuple[str, ...] = (
    "um+",
    "uh+",
    "erm+",
    "arey",
    "arre",
    "sunno",
    "suno",
    "ek minute",
    "ek second",
    "matlab",
    "yaar",
    "toh",
    "accha",
    "acha",
    "dekho",
    "batao",
)

HINDI_ONES: dict[str, float] = {
    "ek": 1.0,
    "one": 1.0,
    "do": 2.0,
    "two": 2.0,
    "teen": 3.0,
    "three": 3.0,
    "chaar": 4.0,
    "char": 4.0,
    "four": 4.0,
    "paanch": 5.0,
    "panch": 5.0,
    "five": 5.0,
    "chhe": 6.0,
    "che": 6.0,
    "six": 6.0,
    "saat": 7.0,
    "sat": 7.0,
    "seven": 7.0,
    "aath": 8.0,
    "ath": 8.0,
    "eight": 8.0,
    "nau": 9.0,
    "nine": 9.0,
    "das": 10.0,
    "ten": 10.0,
    "gyarah": 11.0,
    "barah": 12.0,
    "pandrah": 15.0,
    "bees": 20.0,
    "pachees": 25.0,
    "tees": 30.0,
    "chalis": 40.0,
    "pachas": 50.0,
    "pachaas": 50.0,
    "saath": 60.0,
    "sattar": 70.0,
    "assi": 80.0,
    "nabbe": 90.0,
}

HINDI_FRACTIONS: dict[str, float] = {
    "paav": 0.25,
    "pav": 0.25,
    "quarter": 0.25,
    "aadha": 0.5,
    "adha": 0.5,
    "half": 0.5,
    "pauna": 0.75,
    "sava": 1.25,
    "sawa": 1.25,
    "dedh": 1.5,
    "dhai": 2.5,
}

UNIT_CANONICAL: dict[str, str] = {
    "kg": "kg",
    "kilo": "kg",
    "kilos": "kg",
    "kilogram": "kg",
    "g": "g",
    "gm": "g",
    "gram": "g",
    "grams": "g",
    "ltr": "ltr",
    "litre": "ltr",
    "litres": "ltr",
    "liter": "ltr",
    "ml": "ml",
    "pkt": "pkt",
    "packet": "pkt",
    "packets": "pkt",
    "pouch": "pkt",
    "bottle": "btl",
    "btl": "btl",
    "darjan": "dozen",
    "dozen": "dozen",
    "piece": "pcs",
    "pieces": "pcs",
    "pcs": "pcs",
}

CORRECTION_MARKERS_RE = re.compile(
    r"(?:\.{2,}|,|—|--|-)?\s*\b(nahi\s+ruko|nahi\s+nahi|nahi\s+actually|uske\s+badle|no\s+wait|actually\s+no|sorry\s+change|nahi)\b\s*",
    re.IGNORECASE,
)

UNIT_WORDS_GROUP = "|".join(sorted(UNIT_CANONICAL.keys(), key=len, reverse=True))
CUSTOMER_PREFIX_RE = re.compile(
    r"\b([A-Za-z][a-z]{2,20})(?:\s+(?:bhai|bhaiya|ji|didi|uncle|aunty|sir|madam|ben))?\s+(?:ka|ki|ke|ko|ne|se)\b",
    re.IGNORECASE,
)
REMINDER_RE = re.compile(
    r"\b(kal\s+(?:subah|shaam|sham)|aaj\s+shaam|parso|tomorrow(?:\s+morning|\s+evening)?|evening|morning)\b[^,.]*?\b(?:yaad|remind|bhej|reminder)\b",
    re.IGNORECASE,
)
AMOUNT_EXPLICIT_RE = re.compile(
    r"(?:₹|rs\.?|inr)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:rupaye|rupees|rs\.?|ka\s+bill|udhaar|udhar|cash|nakad|gpay|upi|jama|paid)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AliasEntry:
    """Flattened lookup entry for fuzzy SKU resolution."""

    alias: str
    sku_id: str
    name: str
    unit: str
    price: float


ALIAS_ENTRIES: tuple[AliasEntry, ...] = tuple(
    AliasEntry(
        alias=alias,
        sku_id=str(row["sku_id"]),
        name=str(row["name"]),
        unit=str(row["unit"]),
        price=float(row["price"]),  # type: ignore[arg-type]
    )
    for row in DEFAULT_CATALOG
    for alias in row["aliases"]  # type: ignore[attr-defined]
)


def strip_fillers(text: str) -> tuple[str, list[str]]:
    """Remove conversational hesitation tokens while preserving meaningful words."""
    removed: list[str] = []
    cleaned = text
    for pat in FILLER_PATTERNS:
        regex = re.compile(rf"\b{pat}\b[,.]?\s*", re.IGNORECASE)
        matches = regex.findall(cleaned)
        if matches:
            removed.extend(m.strip().lower() for m in matches)
            cleaned = regex.sub("", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.")
    return cleaned, removed


def normalize_spoken_numbers(text: str) -> str:
    """Convert spoken Hindi/English number phrases and fractions into numeric literals."""
    tokens = text.split()
    out: list[str] = []
    idx = 0
    while idx < len(tokens):
        raw_tok = tokens[idx]
        low = raw_tok.strip(",.?").lower()

        if low in {"saadhe", "sadhe"} and idx + 1 < len(tokens):
            nxt = tokens[idx + 1].strip(",.?").lower()
            base = HINDI_ONES.get(nxt)
            if base is not None:
                out.append(f"{base + 0.5:g}")
                idx += 2
                continue

        if low in HINDI_FRACTIONS:
            val = HINDI_FRACTIONS[low]
            if idx + 1 < len(tokens) and tokens[idx + 1].strip(",.?").lower() in {"sau", "hundred"}:
                out.append(f"{val * 100:g}")
                idx += 2
                continue
            out.append(f"{val:g}")
            idx += 1
            continue

        if low in HINDI_ONES:
            val = HINDI_ONES[low]
            if idx + 1 < len(tokens):
                nxt = tokens[idx + 1].strip(",.?").lower()
                if nxt in {"sau", "hundred"}:
                    total = val * 100
                    idx += 2
                    if idx < len(tokens) and tokens[idx].strip(",.?").lower() in HINDI_ONES:
                        total += HINDI_ONES[tokens[idx].strip(",.?").lower()]
                        idx += 1
                    out.append(f"{total:g}")
                    continue
                if nxt in {"hazaar", "hazar", "thousand"}:
                    out.append(f"{val * 1000:g}")
                    idx += 2
                    continue
            out.append(f"{val:g}")
            idx += 1
            continue

        out.append(raw_tok)
        idx += 1
    return " ".join(out)


def _apply_pair_correction(
    left: str,
    right: str,
    cue: str,
) -> tuple[str, SelfCorrection | None]:
    """Resolve an inline self-correction between left and right spans."""
    qty_pat = re.compile(
        rf"(\d+(?:\.\d+)?\s*(?:{UNIT_WORDS_GROUP})\s+[a-z][a-z0-9\- ]{{1,24}}?)(?=$|\s*(?:,|\.|—|--|₹)|\s+(?:aur|and|rs|udhaar|udhar|cash|nakad)\b|\s+\d)",
        re.IGNORECASE,
    )
    amt_pat = re.compile(
        r"(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)\s*(?:rupaye|rupees|rs\.?)?",
        re.IGNORECASE,
    )

    right_qty = qty_pat.search(right)
    left_qtys = list(qty_pat.finditer(left))
    if right_qty and left_qtys:
        target = left_qtys[-1]
        discarded = target.group(1).strip()
        accepted = right_qty.group(1).strip()
        merged = left[: target.start()] + right
        return merged, SelfCorrection(
            cue=cue,
            discarded_text=discarded,
            accepted_text=accepted,
            reason="Replaced prior item quantity/SKU after correction cue",
        )

    right_drop = re.search(r"([a-z][a-z\- ]{1,24}?)\s+(?:rehne\s+do|hatao|cancel)\b", right, re.IGNORECASE)
    if right_drop:
        dropped_item = right_drop.group(1).strip().lower()
        item_remove_re = re.compile(
            rf"(?:\d+(?:\.\d+)?\s*(?:{UNIT_WORDS_GROUP})\s+)?[a-z ]*{re.escape(dropped_item)}[a-z ]*",
            re.IGNORECASE,
        )
        m_drop = list(item_remove_re.finditer(left))
        if m_drop:
            target = m_drop[-1]
            cleaned_left = (left[: target.start()] + left[target.end() :]).strip()
            cleaned_right = right[right_drop.end() :].lstrip(" ,.")
            merged = f"{cleaned_left} {cleaned_right}".strip()
            return merged, SelfCorrection(
                cue=cue,
                discarded_text=target.group(0).strip(),
                accepted_text="(removed)" if not cleaned_right else cleaned_right,
                reason="Cancelled previous item via spoken retraction",
            )

    right_amt = amt_pat.match(right.strip())
    left_nums = list(
        re.finditer(r"(?:₹|rs\.?\s*)?\b\d+(?:\.\d+)?\b(?:\s*(?:rupaye|rupees|rs\.?))?", left, re.IGNORECASE)
    )
    if right_amt and left_nums:
        target = left_nums[-1]
        discarded = target.group(0).strip()
        accepted = right_amt.group(0).strip()
        trailing_left = left[target.end() :].strip()
        right_tail = right[right_amt.end() :].strip()
        has_mode_override = bool(re.search(r"\b(udhaar|udhar|cash|nakad|gpay|upi)\b", right_tail, re.IGNORECASE))
        preserved_tail = "" if has_mode_override or not trailing_left else f" {trailing_left}"
        merged = f"{left[: target.start()].rstrip()} {accepted}{preserved_tail} {right_tail}".strip()
        return merged, SelfCorrection(
            cue=cue,
            discarded_text=discarded,
            accepted_text=accepted,
            reason="Replaced prior spoken amount after correction cue",
        )

    return f"{left} {right}".strip(), None


def resolve_self_corrections(text: str) -> tuple[str, list[SelfCorrection]]:
    """Iteratively resolve mid-sentence self-corrections left-to-right."""
    corrections: list[SelfCorrection] = []
    working = text
    for _ in range(5):
        match = CORRECTION_MARKERS_RE.search(working)
        if not match:
            break
        left = working[: match.start()].strip()
        right = working[match.end() :].strip()
        cue = match.group(1).strip()
        if not left or not right:
            working = f"{left} {right}".strip()
            continue
        merged, corr = _apply_pair_correction(left, right, cue)
        if corr is not None:
            corrections.append(corr)
        working = re.sub(r"\s+", " ", merged).strip()
    return working, corrections


def extract_customer(text: str, extra_customers: tuple[str, ...] = ()) -> str | None:
    """Identify the customer name from Hinglish postposition patterns or known ledger names."""
    banned_words = {"aaj", "kal", "ek", "do", "teen", "kilo", "gram", "packet", "udhaar", "cash", "total"}
    match = CUSTOMER_PREFIX_RE.search(text)
    if match:
        cand = match.group(1).strip().title()
        if cand.lower() not in banned_words:
            pool = extra_customers + KNOWN_CUSTOMERS
            fuzzy = process.extractOne(cand, pool, scorer=fuzz.ratio)
            if fuzzy and fuzzy[1] >= 84:
                return str(fuzzy[0])
            return cand

    pool = extra_customers + KNOWN_CUSTOMERS
    for token in re.findall(r"\b[A-Za-z]{3,18}\b", text):
        if token.lower() in banned_words:
            continue
        for known in pool:
            if fuzz.ratio(token.lower(), known.lower()) >= 88:
                return known
    return None


def _match_sku(phrase: str) -> tuple[AliasEntry | None, float]:
    """Fuzzy match a spoken item phrase against the Indian Kirana SKU catalog."""
    cleaned = re.sub(r"\b(aur|and|ka|ki|ke|mein|me|likh|do|kar|de|bhej|dena|the|of)\b", " ", phrase.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.-")
    if not cleaned:
        return None, 0.0

    aliases = [entry.alias for entry in ALIAS_ENTRIES]
    best = process.extractOne(cleaned, aliases, scorer=fuzz.WRatio)
    if best and best[1] >= 74:
        return ALIAS_ENTRIES[best[2]], float(best[1])
    return None, 0.0


def extract_line_items(text: str) -> list[ParsedLineItem]:
    """Extract structured SKU quantities, canonical units, and catalog subtotals."""
    pattern = re.compile(
        rf"(\d+(?:\.\d+)?)\s*({UNIT_WORDS_GROUP})\s+([a-z][a-z0-9\- ]{{1,32}}?)(?=$|\s*,|\s*₹|\s+(?:aur|and|rs|udhaar|udhar|cash|nakad|khate|mein)\b|\s+\d+(?:\.\d+)?\s*(?:{UNIT_WORDS_GROUP})\b|\s+\d+\s*(?:rupaye|rs)\b)",
        re.IGNORECASE,
    )
    items: list[ParsedLineItem] = []
    for match in pattern.finditer(text):
        qty = float(match.group(1))
        raw_unit = match.group(2).lower()
        unit = UNIT_CANONICAL.get(raw_unit, raw_unit)
        spoken_item = match.group(3).strip(" ,.")
        sku, score = _match_sku(spoken_item)

        effective_qty = qty / 1000.0 if unit == "g" and sku and sku.unit == "kg" else qty
        effective_unit = "kg" if unit == "g" and sku and sku.unit == "kg" else unit

        if sku is not None:
            subtotal = round(effective_qty * sku.price, 2)
            items.append(
                ParsedLineItem(
                    sku_id=sku.sku_id,
                    spoken_name=spoken_item,
                    canonical_name=sku.name,
                    quantity=round(effective_qty, 3),
                    unit=effective_unit,
                    unit_price_inr=sku.price,
                    subtotal_inr=subtotal,
                    match_score=round(score, 1),
                )
            )
        else:
            items.append(
                ParsedLineItem(
                    sku_id=None,
                    spoken_name=spoken_item,
                    canonical_name=spoken_item.title(),
                    quantity=round(qty, 3),
                    unit=unit,
                    unit_price_inr=0.0,
                    subtotal_inr=0.0,
                    match_score=45.0,
                )
            )
    return items


def detect_intent(text: str) -> VoiceIntent:
    """Classify merchant spoken utterance into actionable ledger intent."""
    low = text.lower()
    if any(k in low for k in ("undo", "pichla cancel", "last entry cancel", "galti se likha", "pichla hatao")):
        return VoiceIntent.UNDO_LAST
    if any(k in low for k in ("aaj ki bikri", "daily summary", "aaj ka hisab", "kitni bikri", "total hisab", "kitna udhaar baaki")):
        return VoiceIntent.DAILY_SUMMARY
    if any(k in low for k in ("stock", "inventory", "kitna bacha", "kya kam hai", "low stock")):
        return VoiceIntent.INVENTORY_CHECK
    if any(k in low for k in ("jama", "wapas", "chukaya", "paid back", "clear karo", "udhaar kam")):
        return VoiceIntent.SETTLE_PAYMENT
    if any(k in low for k in ("udhaar", "udhar", "khate mein", "baaki", "credit")):
        return VoiceIntent.RECORD_UDHAAR
    return VoiceIntent.RECORD_CASH


def extract_amount(text: str, items: list[ParsedLineItem]) -> tuple[float, str]:
    """Extract explicit rupee total or fall back cleanly to catalog item sum."""
    matches = list(AMOUNT_EXPLICIT_RE.finditer(text))
    if matches:
        last = matches[-1]
        raw_val = last.group(1) or last.group(2)
        if raw_val:
            return round(float(raw_val), 2), "spoken"

    catalog_sum = round(sum(item.subtotal_inr for item in items), 2)
    if catalog_sum > 0:
        return catalog_sum, "catalog_inferred"
    return 0.0, "none"


def build_spoken_confirmation(
    intent: VoiceIntent,
    customer: str | None,
    items: list[ParsedLineItem],
    amount_inr: float,
) -> str:
    """Build a crisp < 2.5s eyes-free Hinglish voice readback string."""
    item_text = ", ".join(f"{it.quantity:g} {it.unit} {it.canonical_name}" for it in items)
    who = customer or "Walk-in customer"

    if intent == VoiceIntent.RECORD_UDHAAR:
        parts = [f"{who}:"]
        if item_text:
            parts.append(item_text)
        parts.append(f"₹{amount_inr:g} udhaar. Pakka?")
        return " ".join(parts)
    if intent == VoiceIntent.RECORD_CASH:
        parts = [f"{who}:"]
        if item_text:
            parts.append(item_text)
        parts.append(f"₹{amount_inr:g} cash/UPI jama. Sahi hai?")
        return " ".join(parts)
    if intent == VoiceIntent.SETTLE_PAYMENT:
        return f"{who} ne ₹{amount_inr:g} jama kiye. Udhaar ghatayein?"
    if intent == VoiceIntent.UNDO_LAST:
        return "Pichli entry undo karne ke liye taiyaar. Confirm karein?"
    if intent == VoiceIntent.INVENTORY_CHECK:
        return "Aaj ka stock aur low-stock list nikaal raha hoon."
    return "Aaj ki bikri aur kul udhaar hisab dikha raha hoon."


def parse_voice_utterance(
    transcript: str,
    known_customers: tuple[str, ...] = (),
) -> VoiceParseResult:
    """Parse messy Hinglish/English speech into structured, self-corrected ledger actions."""
    raw = transcript.strip()
    no_fillers, fillers = strip_fillers(raw)
    normalized = normalize_spoken_numbers(no_fillers)
    cleaned, corrections = resolve_self_corrections(normalized)

    intent = detect_intent(cleaned)
    customer = extract_customer(cleaned, extra_customers=known_customers)
    items = extract_line_items(cleaned) if intent in {VoiceIntent.RECORD_UDHAAR, VoiceIntent.RECORD_CASH} else []
    amount_inr, amount_source = (
        extract_amount(cleaned, items)
        if intent in {VoiceIntent.RECORD_UDHAAR, VoiceIntent.RECORD_CASH, VoiceIntent.SETTLE_PAYMENT}
        else (0.0, "none")
    )

    rem_match = REMINDER_RE.search(cleaned)
    reminder_text = rem_match.group(1).strip() if rem_match else None

    score = 0.62
    if items:
        score += 0.16
    if amount_inr > 0:
        score += 0.12
    if customer or intent in {VoiceIntent.DAILY_SUMMARY, VoiceIntent.INVENTORY_CHECK, VoiceIntent.UNDO_LAST}:
        score += 0.08
    confidence = round(min(score, 0.99), 2)

    spoken_confirmation = build_spoken_confirmation(intent, customer, items, amount_inr)
    requires_conf = intent in {
        VoiceIntent.RECORD_UDHAAR,
        VoiceIntent.RECORD_CASH,
        VoiceIntent.SETTLE_PAYMENT,
        VoiceIntent.UNDO_LAST,
    }

    return VoiceParseResult(
        raw_transcript=raw,
        cleaned_transcript=cleaned,
        intent=intent,
        customer_name=customer,
        items=items,
        amount_inr=amount_inr,
        amount_source=amount_source,  # type: ignore[arg-type]
        reminder_text=reminder_text,
        corrections=corrections,
        fillers_removed=fillers,
        confidence=confidence,
        spoken_confirmation=spoken_confirmation,
        requires_confirmation=requires_conf,
    )
