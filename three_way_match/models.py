"""Data models. All money is integer cents; quantities are integers."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PurchaseOrderLine:
    po_id: str
    line_id: str
    sku: str
    ordered_qty: int
    unit_price_cents: int


@dataclass(frozen=True)
class PurchaseOrder:
    po_id: str
    vendor_id: str
    lines: tuple[PurchaseOrderLine, ...]


@dataclass(frozen=True)
class GoodsReceipt:
    receipt_id: str
    po_id: str
    line_id: str
    received_qty: int


@dataclass(frozen=True)
class InvoiceLine:
    po_id: str
    line_id: str
    qty: int
    unit_price_cents: int


@dataclass(frozen=True)
class Invoice:
    invoice_id: str  # internal, unique record id (processing order key)
    invoice_number: str  # vendor-facing number; duplicates share this
    vendor_id: str
    lines: tuple[InvoiceLine, ...]
    tax_cents: int
    tax_rate_bps: int
    agent_claimed_matched: bool
    ground_truth_mismatch: bool

    @property
    def subtotal_cents(self) -> int:
        return sum(line.qty * line.unit_price_cents for line in self.lines)

    @property
    def total_cents(self) -> int:
        return self.subtotal_cents + self.tax_cents


@dataclass(frozen=True)
class Dataset:
    purchase_orders: tuple[PurchaseOrder, ...]
    receipts: tuple[GoodsReceipt, ...]
    invoices: tuple[Invoice, ...]
    # invoice_id -> set of expected finding codes (empty = must pass)
    expected_codes: dict = field(default_factory=dict)
