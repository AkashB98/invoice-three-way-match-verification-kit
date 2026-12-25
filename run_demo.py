#!/usr/bin/env python3
"""Demo: verify the synthetic dataset and show the payment gate decisions."""
from three_way_match.data import build_dataset
from three_way_match.verifier import compute_metrics, payment_gate, verify


def dollars(cents: int) -> str:
    return f"${cents // 100:,}.{cents % 100:02d}"


def main() -> None:
    ds = build_dataset()
    report = verify(ds)
    metrics = compute_metrics(report, ds.invoices)
    print("Invoice three-way-match verification (synthetic data)")
    print("-" * 72)
    for result in report.results:
        gate = "PAY " if payment_gate(result) else "BLOCK"
        codes = ",".join(sorted({f.code for f in result.findings})) or "-"
        print(f"{gate}  {result.invoice_id}  total={dollars(result.total_cents):>10}"
              f"  findings={codes}")
    print("-" * 72)
    print(f"Verifier precision: {metrics['precision']:.3f}  "
          f"recall: {metrics['recall']:.3f}  "
          f"(TP={metrics['tp']} FP={metrics['fp']} FN={metrics['fn']} "
          f"TN={metrics['tn']})")
    print(f"Dollars blocked by payment gate: {dollars(metrics['blocked_cents'])}")


if __name__ == "__main__":
    main()
