"""Pydantic v2 domain models for SutraKhata Voice Munshi."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class VoiceIntent(str, Enum):
    """Supported spoken merchant intents."""

    RECORD_UDHAAR = "RECORD_UDHAAR"
    RECORD_CASH = "RECORD_CASH"
    SETTLE_PAYMENT = "SETTLE_PAYMENT"
    INVENTORY_CHECK = "INVENTORY_CHECK"
    DAILY_SUMMARY = "DAILY_SUMMARY"
    UNDO_LAST = "UNDO_LAST"


class SelfCorrection(BaseModel):
    """Represents a resolved mid-sentence speaker correction."""

    cue: str
    discarded_text: str
    accepted_text: str
    reason: str


class ParsedLineItem(BaseModel):
    """Normalized item, quantity, unit, and catalog price match."""

    sku_id: str | None = None
    spoken_name: str
    canonical_name: str
    quantity: float = Field(gt=0)
    unit: str
    unit_price_inr: float = Field(ge=0)
    subtotal_inr: float = Field(ge=0)
    match_score: float = Field(ge=0, le=100)


class VoiceParseRequest(BaseModel):
    """Input payload for parsing spoken Hinglish/English merchant utterances."""

    transcript: str = Field(min_length=2, max_length=800)
    language_hint: str = Field(default="hinglish", max_length=32)


class VoiceParseResult(BaseModel):
    """Structured parse output with self-correction diff and spoken confirmation."""

    raw_transcript: str
    cleaned_transcript: str
    intent: VoiceIntent
    customer_name: str | None = None
    items: list[ParsedLineItem] = Field(default_factory=list)
    amount_inr: float = Field(default=0.0, ge=0)
    amount_source: Literal["spoken", "catalog_inferred", "none"] = "none"
    reminder_text: str | None = None
    corrections: list[SelfCorrection] = Field(default_factory=list)
    fillers_removed: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    spoken_confirmation: str
    requires_confirmation: bool = True


class VoiceCommitRequest(BaseModel):
    """Confirmed transaction payload committed atomically to SQLite ledger."""

    idempotency_key: str = Field(min_length=6, max_length=128)
    raw_transcript: str = Field(min_length=2, max_length=800)
    cleaned_transcript: str = Field(min_length=1, max_length=800)
    intent: VoiceIntent
    customer_name: str | None = Field(default=None, max_length=120)
    items: list[ParsedLineItem] = Field(default_factory=list)
    amount_inr: float = Field(default=0.0, ge=0)
    reminder_text: str | None = Field(default=None, max_length=160)
    corrections: list[SelfCorrection] = Field(default_factory=list)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)


class WhatsAppReceipt(BaseModel):
    """Generated payment reminder / bill payload for WhatsApp & UPI."""

    customer_name: str
    phone: str
    message_text: str
    upi_uri: str
    whatsapp_url: str


class CustomerRecord(BaseModel):
    """Customer khata balance summary."""

    id: int
    name: str
    phone: str
    balance_inr: float
    last_tx_at: str | None = None
    tx_count: int = 0


class InventoryRecord(BaseModel):
    """Kirana SKU stock and reorder telemetry."""

    sku_id: str
    name: str
    unit: str
    unit_price_inr: float
    stock_qty: float
    reorder_level: float
    low_stock: bool


class TransactionRecord(BaseModel):
    """Committed ledger transaction audit row."""

    id: int
    idempotency_key: str
    intent: VoiceIntent
    customer_name: str | None
    amount_inr: float
    raw_transcript: str
    cleaned_transcript: str
    spoken_confirmation: str
    corrections_count: int
    status: str
    created_at: str
    items_summary: str


class VoiceCommitResponse(BaseModel):
    """Response returned after committing, querying, or undoing a voice action."""

    committed: bool
    duplicate_prevented: bool = False
    message: str
    spoken_reply: str
    transaction: TransactionRecord | None = None
    whatsapp_receipt: WhatsAppReceipt | None = None
    query_data: dict[str, object] | None = None


class DashboardSummary(BaseModel):
    """Aggregated real-time telemetry for the merchant control room."""

    store_name: str
    cash_today_inr: float
    udhaar_issued_today_inr: float
    udhaar_collected_today_inr: float
    total_outstanding_udhaar_inr: float
    low_stock_count: int
    transactions_today_count: int
    self_corrections_caught: int
    customers: list[CustomerRecord]
    inventory: list[InventoryRecord]
    recent_transactions: list[TransactionRecord]
