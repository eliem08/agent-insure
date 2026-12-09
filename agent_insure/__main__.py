import argparse
import csv
import math
import os
import sys

from .core import ACTION_RISK, DISCLAIMER, GUARDRAIL_CREDITS, Book, quote
from .rates import load as load_rates


def _finite_float(s: str) -> float:
    """argparse type: a float that is not nan/inf, so limits and prices cannot be bypassed."""
    v = float(s)
    if not math.isfinite(v):
        raise argparse.ArgumentTypeError(f"must be a finite number, got {s!r}")
    return v


def _risk_args(p):
    p.add_argument("--spend-limit", type=_finite_float, required=True)
    p.add_argument(
        "--actions",
        nargs="+",
        required=True,
        help=f"built-in: {', '.join(sorted(ACTION_RISK))}; a carrier's --rates table may rate others",
    )
    p.add_argument("--guardrails", nargs="*", default=[], help=f"built-in: {', '.join(sorted(GUARDRAIL_CREDITS))}")
    p.add_argument("--limit", type=_finite_float, required=True, help="coverage limit")
    p.add_argument("--deductible", type=int, default=1000)
    p.add_argument("--prior-claims", type=int, default=0)


def build_parser():
    ap = argparse.ArgumentParser(prog="agent-insure")
    ap.add_argument("--book", default="policies.json")
    ap.add_argument("--rates", help="the carrier's rate table (JSON or CSV); default: built-in illustrative rates")
    sub = ap.add_subparsers(dest="cmd", required=True)
    _risk_args(sub.add_parser("quote"))
    sub.add_parser("rates-check", help="check a carrier rate table and show what it rates").add_argument("table")
    au = sub.add_parser("audit", help="insurability audit for an agent builder: gaps ranked by premium effect")
    au.add_argument("profile", help="JSON: actions, spend_limit, limit, guardrails, controls (see examples)")
    au.add_argument("--out", help="also write the report as a page, e.g. audit.html")
    b = sub.add_parser("bind")
    b.add_argument("--holder", required=True)
    b.add_argument("--agent", required=True)
    _risk_args(b)
    c = sub.add_parser("claim")
    c.add_argument("policy_id")
    c.add_argument("--type", required=True)
    c.add_argument("--loss", type=_finite_float, required=True)
    c.add_argument("--guardrails-active", nargs="*", default=[])
    c.add_argument("--cause")
    return ap


def _run(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)

    if a.cmd == "audit":
        from .audit import _load, audit, page, text

        result = audit(_load(a.profile), load_rates(a.rates) if a.rates else None)
        print(text(result))
        if a.out:
            with open(a.out, "w", encoding="utf-8") as fh:
                fh.write(page(result))
            print(f"wrote {a.out}")
        return 0
    if a.cmd == "rates-check":
        r = load_rates(a.table)
        print(f"{r.source}: base rate {r.base_rate:.4%} of the limit, minimum premium ${r.minimum_premium:,.2f}")
        print("  actions:    " + ", ".join(f"{k} x{v:g}" for k, v in sorted(r.action_factors.items())))
        print(
            "  guardrails: "
            + ", ".join(f"{k} -{v:.0%}" for k, v in sorted(r.guardrail_credits.items()))
            + f" (at most -{r.max_credit:.0%} together)"
        )
        print("  deductibles: " + ", ".join(f"${k:,} x{v:g}" for k, v in sorted(r.deductible_factors.items())))
        return 0
    rates = load_rates(a.rates) if a.rates else None
    if a.cmd == "quote":
        q = quote(a.spend_limit, a.actions, a.guardrails, a.limit, a.deductible, a.prior_claims, rates)
        for k, v in q.worksheet.items():
            print(f"  {k:<22} {v}")
        print(f"Indicative annual premium: ${q.annual_premium:,.2f}  (${q.annual_premium / 12:,.2f}/mo)")
        print(DISCLAIMER)
        return 0
    book = Book(a.book)
    if a.cmd == "bind":
        p = book.bind(
            a.holder, a.agent, a.spend_limit, a.actions, a.guardrails, a.limit, a.deductible, a.prior_claims, rates
        )
        print(f"Recorded {p.policy_id} for {p.holder}/{p.agent}: limit ${p.limit:,.0f}, premium ${p.premium:,.2f}")
        print(f"  rated on {p.rates}")
        print(DISCLAIMER)
    else:
        r = book.claim(a.policy_id, a.type, a.loss, a.guardrails_active, a.cause)
        print(("APPROVED" if r.approved else "DENIED") + f"  payout ${r.payout:,.2f}  (recommendation)")
        for reason in r.reasons:
            print(f"  - {reason}")
        print("A recommendation from the policy rules in this book; the insurer's claims team makes the decision.")
    book.save()
    return 0


def main(argv=None):
    """Run the CLI; a bad input file or argument exits 2 with a one-line error instead of a traceback.

    Set AGENT_ECONOMY_DEBUG=1 to see the full traceback.
    """
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        return _run(argv)
    except (OSError, ValueError, KeyError, csv.Error) as e:
        if os.environ.get("AGENT_ECONOMY_DEBUG"):
            raise
        msg = e.args[0] if isinstance(e, KeyError) and e.args else e
        print(f"error: {msg}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
