"""SQLite WAL-mode ACID ledger store with idempotent commits and UPI/WhatsApp links."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from sutra_khata.models import (
    CustomerRecord,
    DashboardSummary,
    InventoryRecord,
    TransactionRecord,
    VoiceCommitRequest,
    VoiceCommitResponse,
    VoiceIntent,
    WhatsAppReceipt,
)
from sutra_khata.voice_parser import DEFAULT_CATALOG

SEED_CUSTOMERS: tuple[tuple[str, str, float], ...] = (
    ("Ramesh", "+919820112233", 420.0),
    ("Sunita", "+919820445566", 185.0),
    ("Vikram", "+919819778899", 640.0),
    ("Meena", "+919821334455", 90.0),
    ("Prakash", "+919823556677", 0.0),
)

SEED_STOCK: dict[str, tuple[float, float]] = {
    "SKU-AATA-01": (38.0, 10.0),
    "SKU-CHAWAL-02": (24.0, 8.0),
    "SKU-DAL-03": (9.5, 10.0),
    "SKU-DOODH-04": (28.0, 12.0),
    "SKU-PYAAZ-05": (45.0, 15.0),
    "SKU-ALOO-06": (52.0, 15.0),
    "SKU-TEL-07": (7.0, 8.0),
    "SKU-CHINI-08": (30.0, 10.0),
    "SKU-POHA-09": (18.0, 6.0),
    "SKU-CHAI-10": (14.0, 5.0),
    "SKU-PARLE-11": (60.0, 20.0),
    "SKU-MAGGI-12": (40.0, 15.0),
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


class LedgerStore:
    """Thread-safe SQLite repository for Bharat voice commerce operations."""

    def __init__(self, db_path: str | Path, store_name: str = "Shree Ganesh Kirana & Mandi") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.store_name = store_name
        self._init_schema()
        self._seed_defaults()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS customers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    phone TEXT NOT NULL DEFAULT '+919800000000',
                    balance_inr REAL NOT NULL DEFAULT 0.0,
                    last_tx_at TEXT
                );
                CREATE TABLE IF NOT EXISTS inventory (
                    sku_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    unit_price_inr REAL NOT NULL,
                    stock_qty REAL NOT NULL,
                    reorder_level REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    intent TEXT NOT NULL,
                    customer_name TEXT,
                    amount_inr REAL NOT NULL DEFAULT 0.0,
                    raw_transcript TEXT NOT NULL,
                    cleaned_transcript TEXT NOT NULL,
                    spoken_confirmation TEXT NOT NULL,
                    corrections_json TEXT NOT NULL DEFAULT '[]',
                    items_json TEXT NOT NULL DEFAULT '[]',
                    reminder_text TEXT,
                    status TEXT NOT NULL DEFAULT 'COMMITTED',
                    created_at TEXT NOT NULL
                );
                """
            )

    def _seed_defaults(self) -> None:
        with self._connect() as conn:
            existing_cust = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            if existing_cust == 0:
                now = _utc_now()
                for name, phone, bal in SEED_CUSTOMERS:
                    conn.execute(
                        "INSERT INTO customers (name, phone, balance_inr, last_tx_at) VALUES (?, ?, ?, ?)",
                        (name, phone, bal, now),
                    )

            existing_inv = conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0]
            if existing_inv == 0:
                for row in DEFAULT_CATALOG:
                    sku = str(row["sku_id"])
                    qty, reorder = SEED_STOCK.get(sku, (25.0, 5.0))
                    conn.execute(
                        """
                        INSERT INTO inventory (sku_id, name, unit, unit_price_inr, stock_qty, reorder_level)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (sku, str(row["name"]), str(row["unit"]), float(row["price"]), qty, reorder),  # type: ignore[arg-type]
                    )

    def known_customer_names(self) -> tuple[str, ...]:
        """Return existing customer names for fuzzy voice disambiguation."""
        with self._connect() as conn:
            rows = conn.execute("SELECT name FROM customers ORDER BY name").fetchall()
            return tuple(str(r["name"]) for r in rows)

    def _ensure_customer(self, conn: sqlite3.Connection, name: str) -> sqlite3.Row:
        row = conn.execute("SELECT * FROM customers WHERE lower(name) = lower(?)", (name,)).fetchone()
        if row is not None:
            return row
        conn.execute(
            "INSERT INTO customers (name, phone, balance_inr, last_tx_at) VALUES (?, ?, 0.0, ?)",
            (name.title(), "+919800000000", _utc_now()),
        )
        created = conn.execute("SELECT * FROM customers WHERE lower(name) = lower(?)", (name,)).fetchone()
        assert created is not None
        return created

    def build_whatsapp_receipt(
        self,
        customer_name: str,
        phone: str,
        new_amount: float,
        total_balance: float,
        items_summary: str,
    ) -> WhatsAppReceipt:
        """Construct polite Hinglish WhatsApp & UPI payment deep links."""
        clean_phone = phone.replace("+", "").replace(" ", "")
        payable = max(total_balance, new_amount, 1.0)
        upi_uri = (
            f"upi://pay?pa=sutrakhata@okaxis&pn={quote(self.store_name)}"
            f"&am={payable:.2f}&cu=INR&tn={quote(f'Khata bill {customer_name}')}"
        )
        msg = (
            f"Namaste {customer_name} ji, {self.store_name} mein aapka ₹{new_amount:g} "
            f"({items_summary or 'Kirana items'}) darj hua hai. "
            f"Kul baaki: ₹{total_balance:g}. UPI: {upi_uri}"
        )
        return WhatsAppReceipt(
            customer_name=customer_name,
            phone=phone,
            message_text=msg,
            upi_uri=upi_uri,
            whatsapp_url=f"https://wa.me/{clean_phone}?text={quote(msg)}",
        )

    def _row_to_tx(self, row: sqlite3.Row) -> TransactionRecord:
        items_raw = json.loads(str(row["items_json"]))
        corrections_raw = json.loads(str(row["corrections_json"]))
        items_summary = ", ".join(
            f"{it['quantity']:g} {it['unit']} {it['canonical_name']}" for it in items_raw
        ) or ("Payment settlement" if row["intent"] == VoiceIntent.SETTLE_PAYMENT.value else "Voice entry")
        return TransactionRecord(
            id=int(row["id"]),
            idempotency_key=str(row["idempotency_key"]),
            intent=VoiceIntent(str(row["intent"])),
            customer_name=str(row["customer_name"]) if row["customer_name"] else None,
            amount_inr=float(row["amount_inr"]),
            raw_transcript=str(row["raw_transcript"]),
            cleaned_transcript=str(row["cleaned_transcript"]),
            spoken_confirmation=str(row["spoken_confirmation"]),
            corrections_count=len(corrections_raw),
            status=str(row["status"]),
            created_at=str(row["created_at"]),
            items_summary=items_summary,
        )

    def _handle_read_query(self, intent: VoiceIntent) -> VoiceCommitResponse | None:
        """Execute read-only voice queries or undo commands before write path."""
        if intent == VoiceIntent.UNDO_LAST:
            return self.undo_last_transaction()
        if intent == VoiceIntent.DAILY_SUMMARY:
            dash = self.get_dashboard()
            total_sales = dash.cash_today_inr + dash.udhaar_issued_today_inr
            reply = (
                f"Aaj kul bikri ₹{total_sales:g}. Cash ₹{dash.cash_today_inr:g}, "
                f"naya udhaar ₹{dash.udhaar_issued_today_inr:g}, "
                f"aur market mein kul baaki ₹{dash.total_outstanding_udhaar_inr:g} hai."
            )
            return VoiceCommitResponse(
                committed=False,
                message="Daily summary retrieved.",
                spoken_reply=reply,
                query_data={
                    "cash_today_inr": dash.cash_today_inr,
                    "udhaar_issued_today_inr": dash.udhaar_issued_today_inr,
                    "total_outstanding_udhaar_inr": dash.total_outstanding_udhaar_inr,
                },
            )
        if intent == VoiceIntent.INVENTORY_CHECK:
            dash = self.get_dashboard()
            low = [f"{i.name} ({i.stock_qty:g} {i.unit})" for i in dash.inventory if i.low_stock]
            reply = f"Low stock alert: {', '.join(low)}." if low else "Sabhi mukhya items ka stock paryapt hai."
            return VoiceCommitResponse(
                committed=False,
                message="Inventory check complete.",
                spoken_reply=reply,
                query_data={"low_stock_items": low},
            )
        return None

    def _apply_balance_and_stock(
        self,
        conn: sqlite3.Connection,
        req: VoiceCommitRequest,
        customer_row: sqlite3.Row | None,
        now: str,
    ) -> float:
        """Apply customer khata balance delta and deduct SKU stock quantities."""
        new_balance = float(customer_row["balance_inr"]) if customer_row is not None else 0.0
        if customer_row is not None:
            delta = req.amount_inr if req.intent == VoiceIntent.RECORD_UDHAAR else (
                -req.amount_inr if req.intent == VoiceIntent.SETTLE_PAYMENT else 0.0
            )
            if delta != 0.0:
                new_balance = round(max(0.0, new_balance + delta), 2)
                conn.execute(
                    "UPDATE customers SET balance_inr = ?, last_tx_at = ? WHERE id = ?",
                    (new_balance, now, customer_row["id"]),
                )

        for item in req.items:
            if item.sku_id:
                conn.execute(
                    "UPDATE inventory SET stock_qty = MAX(0.0, ROUND(stock_qty - ?, 3)) WHERE sku_id = ?",
                    (item.quantity, item.sku_id),
                )
        return new_balance

    def commit_voice_action(self, req: VoiceCommitRequest) -> VoiceCommitResponse:
        """Execute an idempotent ACID ledger commit, query, or undo operation."""
        read_resp = self._handle_read_query(req.intent)
        if read_resp is not None:
            return read_resp

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM transactions WHERE idempotency_key = ?",
                (req.idempotency_key,),
            ).fetchone()
            if existing is not None:
                return VoiceCommitResponse(
                    committed=True,
                    duplicate_prevented=True,
                    message="Idempotent replay prevented duplicate ledger write.",
                    spoken_reply="Yeh entry pehle hi darj ho chuki hai.",
                    transaction=self._row_to_tx(existing),
                )

            now = _utc_now()
            customer_row = self._ensure_customer(conn, req.customer_name) if req.customer_name else None
            new_balance = self._apply_balance_and_stock(conn, req, customer_row, now)
            items_summary = ", ".join(f"{it.quantity:g} {it.unit} {it.canonical_name}" for it in req.items)
            spoken_conf = f"Done. {req.customer_name or 'Walk-in'}: ₹{req.amount_inr:g} saved."

            conn.execute(
                """
                INSERT INTO transactions (
                    idempotency_key, intent, customer_name, amount_inr,
                    raw_transcript, cleaned_transcript, spoken_confirmation,
                    corrections_json, items_json, reminder_text, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'COMMITTED', ?)
                """,
                (
                    req.idempotency_key,
                    req.intent.value,
                    customer_row["name"] if customer_row is not None else None,
                    req.amount_inr,
                    req.raw_transcript,
                    req.cleaned_transcript,
                    spoken_conf,
                    json.dumps([c.model_dump() for c in req.corrections]),
                    json.dumps([i.model_dump() for i in req.items]),
                    req.reminder_text,
                    now,
                ),
            )
            inserted = conn.execute(
                "SELECT * FROM transactions WHERE idempotency_key = ?",
                (req.idempotency_key,),
            ).fetchone()
            assert inserted is not None

            is_udhaar = customer_row is not None and req.intent == VoiceIntent.RECORD_UDHAAR
            receipt = (
                self.build_whatsapp_receipt(
                    str(customer_row["name"]),
                    str(customer_row["phone"]),
                    req.amount_inr,
                    new_balance,
                    items_summary,
                )
                if is_udhaar and customer_row is not None
                else None
            )
            reply = (
                f"{customer_row['name']} ke khate mein ₹{req.amount_inr:g} udhaar likh diya. Kul baaki ₹{new_balance:g}."
                if is_udhaar and customer_row is not None
                else f"₹{req.amount_inr:g} jama ho gaya. Dhanyavaad!"
            )

            return VoiceCommitResponse(
                committed=True,
                message="Transaction committed to SutraKhata ledger.",
                spoken_reply=reply,
                transaction=self._row_to_tx(inserted),
                whatsapp_receipt=receipt,
            )

    def undo_last_transaction(self) -> VoiceCommitResponse:
        """Safely revert the most recent committed transaction and restore balances/stock."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM transactions WHERE status = 'COMMITTED' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return VoiceCommitResponse(
                    committed=False,
                    message="No committed transaction available to undo.",
                    spoken_reply="Abhi undo karne ke liye koi nayi entry nahi hai.",
                )

            intent = VoiceIntent(str(row["intent"]))
            amount = float(row["amount_inr"])
            cust_name = row["customer_name"]

            if cust_name and intent == VoiceIntent.RECORD_UDHAAR:
                conn.execute(
                    "UPDATE customers SET balance_inr = MAX(0.0, ROUND(balance_inr - ?, 2)) WHERE name = ?",
                    (amount, cust_name),
                )
            elif cust_name and intent == VoiceIntent.SETTLE_PAYMENT:
                conn.execute(
                    "UPDATE customers SET balance_inr = ROUND(balance_inr + ?, 2) WHERE name = ?",
                    (amount, cust_name),
                )

            for item in json.loads(str(row["items_json"])):
                if item.get("sku_id"):
                    conn.execute(
                        "UPDATE inventory SET stock_qty = ROUND(stock_qty + ?, 3) WHERE sku_id = ?",
                        (float(item["quantity"]), str(item["sku_id"])),
                    )

            conn.execute("UPDATE transactions SET status = 'REVERTED' WHERE id = ?", (row["id"],))
            updated = conn.execute("SELECT * FROM transactions WHERE id = ?", (row["id"],)).fetchone()
            assert updated is not None

            return VoiceCommitResponse(
                committed=True,
                message=f"Reverted transaction #{row['id']}.",
                spoken_reply=f"Pichli ₹{amount:g} ki entry hata di gayi hai.",
                transaction=self._row_to_tx(updated),
            )

    def get_customer_reminder(self, customer_id: int) -> WhatsAppReceipt | None:
        """Build a WhatsApp payment link reminder for a specific customer."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
            if row is None:
                return None
            bal = float(row["balance_inr"])
            return self.build_whatsapp_receipt(
                str(row["name"]),
                str(row["phone"]),
                bal,
                bal,
                "Pending Khata Balance",
            )

    def get_dashboard(self) -> DashboardSummary:
        """Aggregate real-time financial, stock, and correction telemetry."""
        with self._connect() as conn:
            cust_rows = conn.execute(
                """
                SELECT c.*, (
                    SELECT COUNT(*) FROM transactions t
                    WHERE t.customer_name = c.name AND t.status = 'COMMITTED'
                ) AS tx_count
                FROM customers c
                ORDER BY c.balance_inr DESC, c.name ASC
                """
            ).fetchall()
            inv_rows = conn.execute("SELECT * FROM inventory ORDER BY (stock_qty <= reorder_level) DESC, name ASC").fetchall()
            tx_rows = conn.execute("SELECT * FROM transactions ORDER BY id DESC LIMIT 20").fetchall()

            cash_today = 0.0
            udhaar_today = 0.0
            collected_today = 0.0
            corrections_count = 0
            tx_count = 0

            for tx in conn.execute("SELECT intent, amount_inr, corrections_json FROM transactions WHERE status = 'COMMITTED'"):
                tx_count += 1
                corrections_count += len(json.loads(str(tx["corrections_json"])))
                intent = str(tx["intent"])
                amt = float(tx["amount_inr"])
                if intent == VoiceIntent.RECORD_CASH.value:
                    cash_today += amt
                elif intent == VoiceIntent.RECORD_UDHAAR.value:
                    udhaar_today += amt
                elif intent == VoiceIntent.SETTLE_PAYMENT.value:
                    collected_today += amt

            customers = [
                CustomerRecord(
                    id=int(r["id"]),
                    name=str(r["name"]),
                    phone=str(r["phone"]),
                    balance_inr=round(float(r["balance_inr"]), 2),
                    last_tx_at=str(r["last_tx_at"]) if r["last_tx_at"] else None,
                    tx_count=int(r["tx_count"]),
                )
                for r in cust_rows
            ]
            inventory = [
                InventoryRecord(
                    sku_id=str(r["sku_id"]),
                    name=str(r["name"]),
                    unit=str(r["unit"]),
                    unit_price_inr=float(r["unit_price_inr"]),
                    stock_qty=float(r["stock_qty"]),
                    reorder_level=float(r["reorder_level"]),
                    low_stock=float(r["stock_qty"]) <= float(r["reorder_level"]),
                )
                for r in inv_rows
            ]
            recent_txs = [self._row_to_tx(r) for r in tx_rows]

            return DashboardSummary(
                store_name=self.store_name,
                cash_today_inr=round(cash_today, 2),
                udhaar_issued_today_inr=round(udhaar_today, 2),
                udhaar_collected_today_inr=round(collected_today, 2),
                total_outstanding_udhaar_inr=round(sum(c.balance_inr for c in customers), 2),
                low_stock_count=sum(1 for i in inventory if i.low_stock),
                transactions_today_count=tx_count,
                self_corrections_caught=corrections_count,
                customers=customers,
                inventory=inventory,
                recent_transactions=recent_txs,
            )
