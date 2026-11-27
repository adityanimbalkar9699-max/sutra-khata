"""Unit and property tests for SutraKhata bilingual Hinglish voice parser."""

from __future__ import annotations

import sys
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutra_khata.models import VoiceIntent
from sutra_khata.voice_parser import (
    normalize_spoken_numbers,
    parse_voice_utterance,
)


def test_spoken_hindi_numbers_and_fractions() -> None:
    assert normalize_spoken_numbers("dhai kilo aata") == "2.5 kilo aata"
    assert normalize_spoken_numbers("dedh kilo poha") == "1.5 kilo poha"
    assert normalize_spoken_numbers("aadha kilo toor dal") == "0.5 kilo toor dal"
    assert normalize_spoken_numbers("saadhe teen kilo chawal") == "3.5 kilo chawal"
    assert normalize_spoken_numbers("teen sau rupaye") == "300 rupaye"
    assert normalize_spoken_numbers("ek sau pachaas rupaye") == "150 rupaye"


def test_rush_hour_self_correction_and_item_grounding() -> None:
    utterance = (
        "Arey Ramesh bhai ka do kilo aata... nahi ruko, dhai kilo aata aur "
        "ek packet Amul doodh, 180 rupaye udhaar mein likh do—nahi 165 kar do, kal subah yaad dilana"
    )
    res = parse_voice_utterance(utterance, known_customers=("Ramesh", "Sunita"))

    assert res.intent == VoiceIntent.RECORD_UDHAAR
    assert res.customer_name == "Ramesh"
    assert res.amount_inr == 165.0
    assert res.amount_source == "spoken"
    assert res.reminder_text is not None
    assert "kal subah" in res.reminder_text.lower()
    assert len(res.corrections) >= 2
    assert any(it.canonical_name == "Aashirvaad Aata" and it.quantity == 2.5 for it in res.items)
    assert any(it.canonical_name == "Amul Taaza Milk" and it.quantity == 1.0 for it in res.items)
    assert "₹165" in res.spoken_confirmation


def test_mid_sentence_item_cancellation_and_swap() -> None:
    utterance = "Sunita didi ko ek kilo aata... nahi aata rehne do, uske badle dedh kilo poha aur 115 rupaye udhaar daal do"
    res = parse_voice_utterance(utterance, known_customers=("Ramesh", "Sunita"))

    assert res.intent == VoiceIntent.RECORD_UDHAAR
    assert res.customer_name == "Sunita"
    assert res.amount_inr == 115.0
    assert len(res.corrections) >= 1
    assert all(it.canonical_name != "Aashirvaad Aata" for it in res.items)
    assert any(it.canonical_name == "Indori Poha" and it.quantity == 1.5 for it in res.items)


def test_gram_to_kg_conversion_and_upi_cash_intent() -> None:
    utterance = "Meena ko 500 gram toor dal aur do packet maggi, ek sau paanch rupaye UPI paid"
    res = parse_voice_utterance(utterance, known_customers=("Meena",))

    assert res.intent == VoiceIntent.RECORD_CASH
    assert res.customer_name == "Meena"
    assert res.amount_inr == 105.0
    assert any(it.canonical_name == "Toor Dal" and it.quantity == 0.5 and it.unit == "kg" for it in res.items)
    assert any(it.canonical_name == "Maggi Noodles" and it.quantity == 2.0 for it in res.items)


def test_settlement_summary_inventory_and_undo_intents() -> None:
    settle = parse_voice_utterance("Vikram ji ne teen sau rupaye jama kiye, khate se kam kar do")
    assert settle.intent == VoiceIntent.SETTLE_PAYMENT
    assert settle.customer_name == "Vikram"
    assert settle.amount_inr == 300.0

    summary = parse_voice_utterance("Aaj ki bikri aur total hisab batao")
    assert summary.intent == VoiceIntent.DAILY_SUMMARY
    assert summary.requires_confirmation is False

    inv = parse_voice_utterance("Stock check karo kya kam hai")
    assert inv.intent == VoiceIntent.INVENTORY_CHECK

    undo = parse_voice_utterance("Pichla cancel karo galti se likha")
    assert undo.intent == VoiceIntent.UNDO_LAST


@given(st.text(min_size=2, max_size=180))
@settings(max_examples=40, deadline=None)
def test_parser_never_crashes_on_noisy_transcripts(noise: str) -> None:
    res = parse_voice_utterance(noise)
    assert 0.0 <= res.confidence <= 1.0
    assert res.amount_inr >= 0.0
