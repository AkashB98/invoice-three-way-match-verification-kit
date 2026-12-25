# Invoice Three-Way Match Verification Kit

A deterministic verifier that checks every invoice three ways — against its
**purchase order**, its **goods receipt**, and a **recomputed tax** — and
blocks payment on any mismatch. Standard-library-only Python, integer cents
everywhere, no LLM calls: the same input always produces the same verdict.

## Results on the synthetic golden dataset

| Metric | Value |
|---|---|
| Verifier precision | **1.000** (6 TP, 0 FP) |
| Verifier recall | **1.000** (6 TP, 0 FN) |
| Dollars blocked by the payment gate | **$6,242.83** |
| Golden evals | 11 passed, 0 failed |
| Unit tests | 16 passed |

The dataset plants six mismatched invoices that a synthetic
`agent_claimed_matched` flag wrongly marked as matched. The verifier catches
all six, passes all five valid invoices, and the payment gate blocks exactly
the mismatched totals.

## The rules — four, plus one tax rule

1. **PRICE_ABOVE_ORDER** — billed unit price exceeds the PO unit price by
   more than the 2-cent-per-unit tolerance.
2. **BILLED_QTY_ABOVE_RECEIVED** — billed quantity, tracked **cumulatively
   per PO line across invoices** in processing order, exceeds the quantity
   on the goods receipts. This is what catches a stream of individually
   plausible split invoices that together over-bill a partial delivery.
3. **DUPLICATE_INVOICE** — the same `(vendor_id, invoice_number)` is
   submitted twice. A duplicate is flagged and its quantities are *not*
   added to the cumulative billed tally — it is a re-submission, not new
   billing.
4. **NO_MATCHING_ORDER_OR_RECEIPT** — the billed PO or PO line does not
   exist, or no goods receipt exists for that line.
5. **TAX_RECALCULATION_MISMATCH** *(the one tax rule)* — claimed tax differs
   from the tax recomputed from the invoice subtotal and its stated rate
   (integer arithmetic, rounded half-up) by more than 1 cent.

**Payment gate:** an invoice with any finding is blocked; its full total
counts toward dollars blocked. A clean invoice is payable.

## Tricky valid cases that must pass (and do)

- **Partial deliveries** — 30 of 50 ordered units received; billing exactly
  those 30 passes.
- **Split invoices** — 40 + 60 units billed across two invoices against 100
  received passes on both.
- **Within-tolerance prices** — billing 1 cent/unit over the PO price passes
  (tolerance is 2 cents/unit); 3 cents over fails.

## Quick start

```bash
python3 generate_data.py   # writes data/synthetic_dataset.json (byte-stable)
python3 run_demo.py        # per-invoice PAY/BLOCK decisions + headline metrics
python3 run_evals.py       # golden evals: 11 passed, 0 failed
python3 -m unittest discover -s tests -v   # 16 tests
```

No dependencies beyond Python 3.10+ standard library.

## Layout

- `three_way_match/models.py` — frozen dataclasses; all money is integer cents.
- `three_way_match/verifier.py` — the four rules, the tax rule, the payment
  gate, and precision/recall against ground-truth labels.
- `three_way_match/data.py` — the hand-built synthetic dataset: every rule
  planted once, plus the tricky valid cases, each with expected finding codes.
- `generate_data.py` / `run_demo.py` / `run_evals.py` — dataset export,
  demo, and byte-stable golden evals.
- `tests/test_verifier.py` — a test for every rule, the cumulative-quantity
  edge cases, the tolerance boundaries, and the tricky valid cases.

## Honest scope

Synthetic data only — no real purchase orders, receipts, invoices, or
personal data. No LLM calls anywhere in the pipeline; verification is plain
deterministic arithmetic, which is the point: a payment gate should be
auditable and reproducible, not probabilistic. Tolerances (2c/unit on price,
1c on tax) are explicit constants, easy to tune per vendor contract.
