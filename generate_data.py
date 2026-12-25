#!/usr/bin/env python3
"""Write the synthetic dataset to data/synthetic_dataset.json.

Deterministic: the dataset is fixed in three_way_match/data.py and the JSON
is dumped with sorted keys, so re-running produces byte-identical output.
"""
import json
from pathlib import Path

from three_way_match.data import build_dataset


def main() -> None:
    ds = build_dataset()
    payload = {
        "purchase_orders": [
            {"po_id": po.po_id, "vendor_id": po.vendor_id,
             "lines": [{"po_id": l.po_id, "line_id": l.line_id, "sku": l.sku,
                        "ordered_qty": l.ordered_qty,
                        "unit_price_cents": l.unit_price_cents}
                       for l in po.lines]}
            for po in ds.purchase_orders],
        "receipts": [
            {"receipt_id": r.receipt_id, "po_id": r.po_id,
             "line_id": r.line_id, "received_qty": r.received_qty}
            for r in ds.receipts],
        "invoices": [
            {"invoice_id": inv.invoice_id,
             "invoice_number": inv.invoice_number,
             "vendor_id": inv.vendor_id,
             "lines": [{"po_id": l.po_id, "line_id": l.line_id,
                        "qty": l.qty,
                        "unit_price_cents": l.unit_price_cents}
                       for l in inv.lines],
             "tax_cents": inv.tax_cents, "tax_rate_bps": inv.tax_rate_bps,
             "agent_claimed_matched": inv.agent_claimed_matched,
             "ground_truth_mismatch": inv.ground_truth_mismatch}
            for inv in ds.invoices],
    }
    out = Path(__file__).parent / "data" / "synthetic_dataset.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n",
                   encoding="utf-8")
    print(f"wrote {out} ({len(ds.invoices)} invoices, "
          f"{len(ds.purchase_orders)} purchase orders, "
          f"{len(ds.receipts)} receipts)")


if __name__ == "__main__":
    main()
