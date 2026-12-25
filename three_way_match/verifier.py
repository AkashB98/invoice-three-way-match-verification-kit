"""Deterministic three-way-match verifier.

Four main rules, plus exactly one tax rule:

1. PRICE_ABOVE_ORDER            -- billed unit price above the PO price
                                   (beyond a small per-unit tolerance).
2. BILLED_QTY_ABOVE_RECEIVED    -- cumulative billed quantity for a PO line,
                                   summed across invoices in processing
                                   order, exceeds the quantity received.
3. DUPLICATE_INVOICE            -- same (vendor_id, invoice_number) seen
                                   before. A duplicate is flagged and its
                                   quantities are NOT added to the cumulative
                                   billed tally (it is a re-submission, not
                                   new billing).
4. NO_MATCHING_ORDER_OR_RECEIPT -- the billed PO / PO line does not exist,
                                   or no goods receipt exists for that line.

Plus one tax rule:

5. TAX_RECALCULATION_MISMATCH   -- claimed tax differs from the tax
                                   recomputed from the invoice subtotal and
                                   its stated rate by more than 1 cent.

Payment gate: an invoice with any finding is blocked; its full total is
counted in dollars blocked. No LLM calls; integer cents everywhere.
"""
from __future__ import annotations

from dataclasses import dataclass

from .models import Dataset, Invoice

PRICE_ABOVE_ORDER = "PRICE_ABOVE_ORDER"
BILLED_QTY_ABOVE_RECEIVED = "BILLED_QTY_ABOVE_RECEIVED"
DUPLICATE_INVOICE = "DUPLICATE_INVOICE"
NO_MATCHING_ORDER_OR_RECEIPT = "NO_MATCHING_ORDER_OR_RECEIPT"
TAX_RECALCULATION_MISMATCH = "TAX_RECALCULATION_MISMATCH"

PRICE_TOLERANCE_CENTS = 2  # per unit
TAX_TOLERANCE_CENTS = 1


def expected_tax_cents(subtotal_cents: int, tax_rate_bps: int) -> int:
    """Tax in cents, rounded half-up, integer arithmetic only."""
    return (subtotal_cents * tax_rate_bps + 5000) // 10000


@dataclass(frozen=True)
class Finding:
    code: str
    invoice_id: str
    detail: str


@dataclass(frozen=True)
class InvoiceResult:
    invoice_id: str
    invoice_number: str
    matched: bool
    findings: tuple[Finding, ...]
    total_cents: int
    blocked_cents: int  # total_cents if blocked by the payment gate, else 0


@dataclass(frozen=True)
class VerificationReport:
    results: tuple[InvoiceResult, ...]

    @property
    def blocked_total_cents(self) -> int:
        return sum(r.blocked_cents for r in self.results)

    @property
    def passed_invoice_ids(self) -> tuple[str, ...]:
        return tuple(r.invoice_id for r in self.results if r.matched)


def verify(dataset: Dataset) -> VerificationReport:
    po_lines = {}
    for po in dataset.purchase_orders:
        for line in po.lines:
            po_lines[(po.po_id, line.line_id)] = line

    received: dict[tuple[str, str], int] = {}
    for receipt in dataset.receipts:
        key = (receipt.po_id, receipt.line_id)
        received[key] = received.get(key, 0) + receipt.received_qty

    seen_invoice_keys: set[tuple[str, str]] = set()
    cumulative_billed: dict[tuple[str, str], int] = {}
    results: list[InvoiceResult] = []

    for invoice in dataset.invoices:  # dataset order = processing order
        findings: list[Finding] = []

        dup_key = (invoice.vendor_id, invoice.invoice_number)
        is_duplicate = dup_key in seen_invoice_keys
        if is_duplicate:
            findings.append(Finding(
                DUPLICATE_INVOICE, invoice.invoice_id,
                f"invoice_number {invoice.invoice_number} from "
                f"{invoice.vendor_id} was already submitted"))
        else:
            seen_invoice_keys.add(dup_key)

        for line in invoice.lines:
            key = (line.po_id, line.line_id)
            po_line = po_lines.get(key)
            if po_line is None:
                findings.append(Finding(
                    NO_MATCHING_ORDER_OR_RECEIPT, invoice.invoice_id,
                    f"no purchase order line for {line.po_id}/{line.line_id}"))
                continue
            if received.get(key, 0) == 0:
                findings.append(Finding(
                    NO_MATCHING_ORDER_OR_RECEIPT, invoice.invoice_id,
                    f"no goods receipt for {line.po_id}/{line.line_id}"))
                continue
            if line.unit_price_cents > po_line.unit_price_cents + PRICE_TOLERANCE_CENTS:
                findings.append(Finding(
                    PRICE_ABOVE_ORDER, invoice.invoice_id,
                    f"billed {line.unit_price_cents}c vs ordered "
                    f"{po_line.unit_price_cents}c on {line.po_id}/{line.line_id}"))
            if not is_duplicate:
                cumulative_billed[key] = cumulative_billed.get(key, 0) + line.qty
                if cumulative_billed[key] > received[key]:
                    findings.append(Finding(
                        BILLED_QTY_ABOVE_RECEIVED, invoice.invoice_id,
                        f"cumulative billed {cumulative_billed[key]} exceeds "
                        f"received {received[key]} on "
                        f"{line.po_id}/{line.line_id}"))

        expected_tax = expected_tax_cents(invoice.subtotal_cents,
                                          invoice.tax_rate_bps)
        if abs(invoice.tax_cents - expected_tax) > TAX_TOLERANCE_CENTS:
            findings.append(Finding(
                TAX_RECALCULATION_MISMATCH, invoice.invoice_id,
                f"claimed tax {invoice.tax_cents}c vs recomputed "
                f"{expected_tax}c"))

        matched = not findings
        results.append(InvoiceResult(
            invoice_id=invoice.invoice_id,
            invoice_number=invoice.invoice_number,
            matched=matched,
            findings=tuple(findings),
            total_cents=invoice.total_cents,
            blocked_cents=0 if matched else invoice.total_cents,
        ))
    return VerificationReport(results=tuple(results))


def payment_gate(result: InvoiceResult) -> bool:
    """True if the invoice may be paid, False if the gate blocks it."""
    return result.matched


def compute_metrics(report: VerificationReport,
                    invoices: tuple[Invoice, ...]) -> dict:
    """Verifier precision / recall against planted ground-truth labels."""
    truth = {inv.invoice_id: inv.ground_truth_mismatch for inv in invoices}
    tp = fp = fn = tn = 0
    for result in report.results:
        predicted_mismatch = not result.matched
        actual_mismatch = truth[result.invoice_id]
        if predicted_mismatch and actual_mismatch:
            tp += 1
        elif predicted_mismatch and not actual_mismatch:
            fp += 1
        elif not predicted_mismatch and actual_mismatch:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": precision, "recall": recall,
            "blocked_cents": report.blocked_total_cents}
