"""Underwriting, policies and claims adjudication for agent E&O cover."""

from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass, field

from .rates import Rates

__all__ = ["ACTION_RISK", "GUARDRAIL_CREDITS", "COVERED_INCIDENTS", "Quote", "Policy", "ClaimResult", "quote", "Book"]

BASE_RATE = 0.012  # annual premium as share of the coverage limit, before modifiers
ACTION_RISK = {
    "read_only": 0.5,
    "email": 1.1,
    "payments": 1.6,
    "code_deploy": 1.5,
    "data_delete": 1.7,
    "trading": 2.0,
    "customer_chat": 1.2,
}
GUARDRAIL_CREDITS = {"human_approval": 0.30, "spend_caps": 0.15, "sandbox": 0.15, "audit_log": 0.10, "rollback": 0.10}
COVERED_INCIDENTS = {
    "wrong_payment",
    "duplicate_payment",
    "data_loss",
    "erroneous_communication",
    "bad_trade",
    "service_outage",
}
EXCLUSIONS = {"intentional_misuse", "known_unpatched_vuln", "fines_penalties"}
DEDUCTIBLE_CREDIT = {0: 1.0, 1000: 0.92, 5000: 0.82, 25000: 0.70}
DEFAULT_RATES = Rates(  # examples for demos and tests; a carrier's own table replaces them (see rates.py)
    "built-in", "illustrative", BASE_RATE, ACTION_RISK, GUARDRAIL_CREDITS, 0.6, DEDUCTIBLE_CREDIT, illustrative=True
)
DISCLAIMER = (
    "Illustration only: not an offer, binder or contract of insurance. Cover exists only when a licensed "
    "insurer issues a policy; its wording, not this output, decides what is covered."
)


@dataclass
class Quote:
    annual_premium: float
    worksheet: dict


def quote(
    spend_limit: float,
    actions: list[str],
    guardrails: list[str],
    limit: float,
    deductible: int = 1000,
    prior_claims: int = 0,
    rates: Rates | None = None,
) -> Quote:
    r = rates or DEFAULT_RATES
    if not (math.isfinite(limit) and limit > 0):
        raise ValueError(f"coverage limit must be a finite number > 0, got {limit!r}")
    if not (math.isfinite(spend_limit) and spend_limit >= 0):
        raise ValueError(f"spend limit must be a finite number >= 0, got {spend_limit!r}")
    if prior_claims < 0:
        raise ValueError("prior_claims cannot be negative")
    actions, guardrails = sorted(set(actions)), sorted(set(guardrails))  # listing a guardrail twice is not 2x credit
    unknown = [a for a in actions if a not in r.action_factors]
    if unknown:
        raise ValueError(f"{r.source} does not rate {unknown}; rated actions: {sorted(r.action_factors)}")
    unrated = [g for g in guardrails if g not in r.guardrail_credits]
    if unrated and not r.illustrative:
        raise ValueError(f"{r.source} gives no credit for {unrated}; credited: {sorted(r.guardrail_credits)}")
    if deductible not in r.deductible_factors:
        raise ValueError(f"deductible must be one of {sorted(r.deductible_factors)} on {r.source}")
    base = limit * r.base_rate
    lowest = min(r.action_factors.values())
    action_mult = (
        max(r.action_factors[a] for a in actions) * (1 + r.multi_action_load * (len(actions) - 1))
        if actions
        else lowest
    )
    authority_mult = 1 + min(spend_limit / limit, 1.0)
    credit = min(sum(r.guardrail_credits.get(g, 0) for g in guardrails), r.max_credit)
    claims_mult = 1 + r.claims_load * prior_claims
    premium = base * action_mult * authority_mult * (1 - credit) * claims_mult * r.deductible_factors[deductible]
    ws = {
        "base (limit x rate)": round(base, 2),
        "action exposure x": round(action_mult, 3),
        "spend authority x": round(authority_mult, 3),
        "guardrail credit -": round(credit, 3),
        "claims history x": claims_mult,
        "deductible x": r.deductible_factors[deductible],
        "rates": r.source,
    }
    return Quote(round(max(premium, r.minimum_premium), 2), ws)


@dataclass
class Policy:
    policy_id: str
    holder: str
    agent: str
    limit: float
    deductible: int
    actions: list
    guardrails: list
    premium: float
    paid_out: float = 0.0
    rates: str = "built-in illustrative rates, not any carrier's filed rates"
    active: bool = True
    claims: list = field(default_factory=list)


@dataclass
class ClaimResult:
    approved: bool
    payout: float
    reasons: list


class Book:
    def __init__(self, path: str | None = None):
        self.path = path
        self.policies: dict[str, Policy] = {}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8-sig") as fh:
                data = json.load(fh)
            if not isinstance(data, list) or not all(isinstance(p, dict) for p in data):
                raise ValueError(f"{path}: expected a JSON list of policies")
            self.policies = {p["policy_id"]: Policy(**p) for p in data}

    def save(self):
        if self.path:
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump([asdict(p) for p in self.policies.values()], fh, indent=2)

    def bind(
        self, holder, agent, spend_limit, actions, guardrails, limit, deductible=1000, prior_claims=0, rates=None
    ) -> Policy:
        q = quote(spend_limit, actions, guardrails, limit, deductible, prior_claims, rates)
        pid = f"POL-{len(self.policies) + 1:04d}"
        self.policies[pid] = Policy(
            pid,
            holder,
            agent,
            limit,
            deductible,
            list(actions),
            list(guardrails),
            q.annual_premium,
            rates=q.worksheet["rates"],
        )
        return self.policies[pid]

    def claim(
        self, policy_id: str, incident: str, loss: float, guardrails_active: list[str], cause: str | None = None
    ) -> ClaimResult:
        if not (math.isfinite(loss) and loss >= 0):
            raise ValueError(f"loss must be a finite number >= 0, got {loss!r}")
        p = self.policies.get(policy_id)
        if not p:
            return ClaimResult(False, 0, ["policy not found"])
        reasons = []
        if not p.active:
            reasons.append("policy inactive")
        if incident not in COVERED_INCIDENTS:
            reasons.append(f"incident type {incident!r} not covered")
        if cause in EXCLUSIONS:
            reasons.append(f"excluded cause: {cause}")
        breached = sorted(set(p.guardrails) - set(guardrails_active))
        if breached:
            reasons.append(f"warranty breach: declared guardrails off at time of loss: {breached}")
        if reasons:
            result = ClaimResult(False, 0, reasons)
        else:
            remaining = p.limit - p.paid_out
            payout = max(0.0, min(loss - p.deductible, remaining))
            notes = [f"loss {loss:,.2f} - deductible {p.deductible:,}"]
            if loss - p.deductible > remaining:
                notes.append(f"capped at remaining aggregate limit {remaining:,.2f}")
            p.paid_out += payout
            result = ClaimResult(payout > 0, round(payout, 2), notes if payout > 0 else ["loss below deductible"])
        p.claims.append({"incident": incident, "loss": loss, "approved": result.approved, "payout": result.payout})
        return result
