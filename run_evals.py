#!/usr/bin/env python3
"""Golden evals: per-invoice expected outcome and expected rule codes.

Output is byte-stable: fixed case order, sorted codes, no timestamps.
Exits non-zero if any case fails.
"""
import sys

from three_way_match.data import build_dataset
from three_way_match.verifier import compute_metrics, verify


def main() -> int:
    ds = build_dataset()
    report = verify(ds)
    by_id = {r.invoice_id: r for r in report.results}
    passed = failed = 0
    for invoice in ds.invoices:
        result = by_id[invoice.invoice_id]
        actual_codes = {f.code for f in result.findings}
        expected_codes = ds.expected_codes[invoice.invoice_id]
        ok = (actual_codes == expected_codes
              and result.matched == (not invoice.ground_truth_mismatch)
              and result.blocked_cents == (0 if result.matched
                                           else invoice.total_cents))
        if ok:
            passed += 1
            print(f"PASS {invoice.invoice_id}")
        else:
            failed += 1
            print(f"FAIL {invoice.invoice_id} "
                  f"expected={sorted(expected_codes)} "
                  f"actual={sorted(actual_codes)}")
    metrics = compute_metrics(report, ds.invoices)
    print(f"precision={metrics['precision']:.3f} recall={metrics['recall']:.3f} "
          f"blocked_cents={metrics['blocked_cents']}")
    print(f"EVALS: {passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
