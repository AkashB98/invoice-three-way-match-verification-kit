"""Seeded, deterministic synthetic dataset.

Hand-built scenarios (no randomness at runtime) covering every rule plus
tricky valid cases that must pass:

Valid (must pass):
- INV-001 + INV-002  split invoices: 40 + 60 units against 100 received.
- INV-003            partial delivery: only 30 of 50 ordered were received,
                     and only those 30 are billed.
- INV-004            within-tolerance price: billed 1c/unit over the PO
                     price (tolerance is 2c/unit).
- INV-005            ordinary full match.

Planted mismatches (each carries agent_claimed_matched=True, i.e. the
synthetic agent flag got it wrong; the verifier must catch them):
- INV-101  PRICE_ABOVE_ORDER
- INV-102  BILLED_QTY_ABOVE_RECEIVED (cumulative: 30 already billed on
           INV-003, +25 here = 55 > 30 received)
- INV-103  DUPLICATE_INVOICE (re-submits invoice_number INV-001)
- INV-104  NO_MATCHING_ORDER_OR_RECEIPT (unknown PO-9999)
- INV-105  NO_MATCHING_ORDER_OR_RECEIPT (PO-1004 exists, no receipt)
- INV-106  TAX_RECALCULATION_MISMATCH
"""
from __future__ import annotations

from .models import (Dataset, GoodsReceipt, Invoice, InvoiceLine,
                     PurchaseOrder, PurchaseOrderLine)
from .verifier import (BILLED_QTY_ABOVE_RECEIVED, DUPLICATE_INVOICE,
                       NO_MATCHING_ORDER_OR_RECEIPT, PRICE_ABOVE_ORDER,
                       TAX_RECALCULATION_MISMATCH, expected_tax_cents)

TAX_RATE_BPS = 825  # 8.25%


def _inv(invoice_id, invoice_number, vendor_id, lines, mismatch,
         claimed_matched=True, tax_override=None):
    subtotal = sum(qty * price for _, _, qty, price in lines)
    tax = (expected_tax_cents(subtotal, TAX_RATE_BPS)
           if tax_override is None else tax_override)
    return Invoice(
        invoice_id=invoice_id,
        invoice_number=invoice_number,
        vendor_id=vendor_id,
        lines=tuple(InvoiceLine(po_id=p, line_id=l, qty=q, unit_price_cents=pr)
                    for p, l, q, pr in lines),
        tax_cents=tax,
        tax_rate_bps=TAX_RATE_BPS,
        agent_claimed_matched=claimed_matched,
        ground_truth_mismatch=mismatch,
    )


def build_dataset() -> Dataset:
    purchase_orders = (
        PurchaseOrder("PO-1001", "V-ACME", (
            PurchaseOrderLine("PO-1001", "L1", "SKU-A", 100, 5000),
            PurchaseOrderLine("PO-1001", "L2", "SKU-B", 50, 12000),
        )),
        PurchaseOrder("PO-1002", "V-BETA", (
            PurchaseOrderLine("PO-1002", "L1", "SKU-C", 200, 1500),
        )),
        PurchaseOrder("PO-1003", "V-ACME", (
            PurchaseOrderLine("PO-1003", "L1", "SKU-D", 20, 25000),
        )),
        PurchaseOrder("PO-1004", "V-GAMMA", (
            PurchaseOrderLine("PO-1004", "L1", "SKU-E", 10, 8000),
        )),
    )
    receipts = (
        GoodsReceipt("GR-1", "PO-1001", "L1", 100),
        GoodsReceipt("GR-2", "PO-1001", "L2", 30),  # partial delivery
        GoodsReceipt("GR-3", "PO-1002", "L1", 200),
        GoodsReceipt("GR-4", "PO-1003", "L1", 20),
        # deliberately no receipt for PO-1004
    )
    invoices = (
        # --- valid ---
        _inv("INV-001", "INV-001", "V-ACME",
             [("PO-1001", "L1", 40, 5000)], mismatch=False),
        _inv("INV-002", "INV-002", "V-ACME",
             [("PO-1001", "L1", 60, 5000)], mismatch=False),
        _inv("INV-003", "INV-003", "V-ACME",
             [("PO-1001", "L2", 30, 12000)], mismatch=False),
        _inv("INV-004", "INV-004", "V-BETA",
             [("PO-1002", "L1", 100, 1501)], mismatch=False),
        _inv("INV-005", "INV-005", "V-ACME",
             [("PO-1003", "L1", 20, 25000)], mismatch=False),
        # --- planted mismatches (agent claimed matched on every one) ---
        _inv("INV-101", "INV-101", "V-BETA",
             [("PO-1002", "L1", 10, 1600)], mismatch=True),
        _inv("INV-102", "INV-102", "V-ACME",
             [("PO-1001", "L2", 25, 12000)], mismatch=True),
        _inv("INV-103", "INV-001", "V-ACME",  # duplicate of INV-001
             [("PO-1001", "L1", 40, 5000)], mismatch=True),
        _inv("INV-104", "INV-104", "V-ACME",
             [("PO-9999", "L1", 5, 1000)], mismatch=True),
        _inv("INV-105", "INV-105", "V-GAMMA",
             [("PO-1004", "L1", 5, 8000)], mismatch=True),
        _inv("INV-106", "INV-106", "V-BETA",
             [("PO-1002", "L1", 10, 1500)], mismatch=True, tax_override=2000),
    )
    expected_codes = {
        "INV-001": set(), "INV-002": set(), "INV-003": set(),
        "INV-004": set(), "INV-005": set(),
        "INV-101": {PRICE_ABOVE_ORDER},
        "INV-102": {BILLED_QTY_ABOVE_RECEIVED},
        "INV-103": {DUPLICATE_INVOICE},
        "INV-104": {NO_MATCHING_ORDER_OR_RECEIPT},
        "INV-105": {NO_MATCHING_ORDER_OR_RECEIPT},
        "INV-106": {TAX_RECALCULATION_MISMATCH},
    }
    return Dataset(purchase_orders=purchase_orders, receipts=receipts,
                   invoices=invoices, expected_codes=expected_codes)
