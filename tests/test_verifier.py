"""Tests for every rule plus the tricky valid cases. Stdlib unittest only."""
import unittest

from three_way_match.data import build_dataset
from three_way_match.models import (Dataset, GoodsReceipt, Invoice,
                                    InvoiceLine, PurchaseOrder,
                                    PurchaseOrderLine)
from three_way_match.verifier import (
    BILLED_QTY_ABOVE_RECEIVED, DUPLICATE_INVOICE,
    NO_MATCHING_ORDER_OR_RECEIPT, PRICE_ABOVE_ORDER,
    TAX_RECALCULATION_MISMATCH, compute_metrics, expected_tax_cents,
    payment_gate, verify)

RATE = 825


def tax(subtotal):
    return expected_tax_cents(subtotal, RATE)


def make_invoice(iid, number, lines, mismatch=False, tax_cents=None,
                 vendor="V1"):
    subtotal = sum(q * p for _, _, q, p in lines)
    return Invoice(
        invoice_id=iid, invoice_number=number, vendor_id=vendor,
        lines=tuple(InvoiceLine(po_id=a, line_id=b, qty=q, unit_price_cents=p)
                    for a, b, q, p in lines),
        tax_cents=tax(subtotal) if tax_cents is None else tax_cents,
        tax_rate_bps=RATE, agent_claimed_matched=True,
        ground_truth_mismatch=mismatch)


def base_dataset(invoices):
    po = PurchaseOrder("PO-1", "V1", (
        PurchaseOrderLine("PO-1", "L1", "SKU-A", 100, 5000),
        PurchaseOrderLine("PO-1", "L2", "SKU-B", 50, 12000),
    ))
    po2 = PurchaseOrder("PO-2", "V1", (
        PurchaseOrderLine("PO-2", "L1", "SKU-C", 10, 8000),))
    receipts = (GoodsReceipt("GR-1", "PO-1", "L1", 100),
                GoodsReceipt("GR-2", "PO-1", "L2", 30))  # partial: 30 of 50
    return Dataset(purchase_orders=(po, po2), receipts=receipts,
                   invoices=tuple(invoices))


def codes(result):
    return {f.code for f in result.findings}


class RuleTests(unittest.TestCase):
    def test_price_above_order_flagged(self):
        ds = base_dataset([make_invoice("I1", "I1", [("PO-1", "L1", 1, 5100)],
                                        mismatch=True)])
        r = verify(ds).results[0]
        self.assertEqual(codes(r), {PRICE_ABOVE_ORDER})
        self.assertFalse(payment_gate(r))

    def test_duplicate_invoice_flagged_and_not_double_counted(self):
        inv = [make_invoice("I1", "N1", [("PO-1", "L1", 60, 5000)]),
               make_invoice("I2", "N1", [("PO-1", "L1", 60, 5000)],
                            mismatch=True)]
        results = verify(base_dataset(inv)).results
        self.assertTrue(results[0].matched)
        # Duplicate only: its 60 units must not push cumulative over 100.
        self.assertEqual(codes(results[1]), {DUPLICATE_INVOICE})

    def test_no_matching_order_flagged(self):
        ds = base_dataset([make_invoice("I1", "I1", [("PO-X", "L1", 1, 100)],
                                        mismatch=True)])
        self.assertEqual(codes(verify(ds).results[0]),
                         {NO_MATCHING_ORDER_OR_RECEIPT})

    def test_no_receipt_flagged(self):
        # PO-2 exists but has no goods receipt.
        ds = base_dataset([make_invoice("I1", "I1", [("PO-2", "L1", 1, 8000)],
                                        mismatch=True)])
        self.assertEqual(codes(verify(ds).results[0]),
                         {NO_MATCHING_ORDER_OR_RECEIPT})

    def test_tax_recalculation_flagged(self):
        ds = base_dataset([make_invoice("I1", "I1", [("PO-1", "L1", 1, 5000)],
                                        mismatch=True, tax_cents=9999)])
        self.assertEqual(codes(verify(ds).results[0]),
                         {TAX_RECALCULATION_MISMATCH})

    def test_tax_within_one_cent_passes(self):
        good = tax(5000)
        ds = base_dataset([make_invoice("I1", "I1", [("PO-1", "L1", 1, 5000)],
                                        tax_cents=good + 1)])
        self.assertTrue(verify(ds).results[0].matched)

    def test_tax_rounding_half_up(self):
        self.assertEqual(expected_tax_cents(15000, 825), 1238)  # 1237.5 -> 1238
        self.assertEqual(expected_tax_cents(5000, 825), 413)    # 412.5 -> 413


class CumulativeQuantityTests(unittest.TestCase):
    def test_single_invoice_over_received_flagged(self):
        ds = base_dataset([make_invoice("I1", "I1", [("PO-1", "L2", 31, 12000)],
                                        mismatch=True)])
        self.assertEqual(codes(verify(ds).results[0]),
                         {BILLED_QTY_ABOVE_RECEIVED})

    def test_cumulative_split_invoices_that_overrun_flagged_on_overrun(self):
        inv = [make_invoice("I1", "I1", [("PO-1", "L2", 20, 12000)]),
               make_invoice("I2", "I2", [("PO-1", "L2", 11, 12000)],
                            mismatch=True)]  # cumulative 31 > 30 received
        results = verify(base_dataset(inv)).results
        self.assertTrue(results[0].matched)
        self.assertEqual(codes(results[1]), {BILLED_QTY_ABOVE_RECEIVED})


class TrickyValidTests(unittest.TestCase):
    def test_partial_delivery_billed_only_for_received_passes(self):
        ds = base_dataset([make_invoice("I1", "I1", [("PO-1", "L2", 30, 12000)])])
        self.assertTrue(verify(ds).results[0].matched)

    def test_split_invoices_within_received_pass(self):
        inv = [make_invoice("I1", "I1", [("PO-1", "L1", 40, 5000)]),
               make_invoice("I2", "I2", [("PO-1", "L1", 60, 5000)])]
        results = verify(base_dataset(inv)).results
        self.assertTrue(all(r.matched for r in results))

    def test_within_tolerance_price_passes(self):
        ds = base_dataset([make_invoice("I1", "I1", [("PO-1", "L1", 5, 5002)])])
        self.assertTrue(verify(ds).results[0].matched)

    def test_price_at_tolerance_boundary_plus_one_fails(self):
        ds = base_dataset([make_invoice("I1", "I1", [("PO-1", "L1", 5, 5003)],
                                        mismatch=True)])
        self.assertEqual(codes(verify(ds).results[0]), {PRICE_ABOVE_ORDER})


class DatasetAndMetricsTests(unittest.TestCase):
    def test_golden_dataset_precision_recall_and_blocked(self):
        ds = build_dataset()
        report = verify(ds)
        metrics = compute_metrics(report, ds.invoices)
        self.assertEqual(metrics["precision"], 1.0)
        self.assertEqual(metrics["recall"], 1.0)
        self.assertEqual(metrics["tp"], 6)
        self.assertEqual(metrics["tn"], 5)
        self.assertEqual(metrics["blocked_cents"],
                         sum(i.total_cents for i in ds.invoices
                             if i.ground_truth_mismatch))

    def test_payment_gate_blocks_every_planted_mismatch(self):
        ds = build_dataset()
        report = verify(ds)
        by_id = {inv.invoice_id: inv for inv in ds.invoices}
        for result in report.results:
            self.assertEqual(payment_gate(result),
                             not by_id[result.invoice_id].ground_truth_mismatch)

    def test_all_money_is_integer_cents(self):
        ds = build_dataset()
        for inv in ds.invoices:
            self.assertIsInstance(inv.total_cents, int)
            self.assertIsInstance(inv.tax_cents, int)


if __name__ == "__main__":
    unittest.main()
