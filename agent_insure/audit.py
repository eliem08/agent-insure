"""Insurability audit for teams that build or run AI agents: sold to the builder, no insurance licence needed.

`audit profile.json --out report.html` reads what the agent may do and which controls are in place, and reports:
- an exposure score (0-100) from the actions it can take and the money it can move;
- the missing guardrails, ranked by how much each would lower an indicative premium (priced on the same rate model
  as `quote`, or on a carrier's table with --rates), with the concrete fix for each;
- the operational controls insurers and enterprise buyers ask about (kill switch, incident runbook, scoped keys,
  approval threshold), pass or fail;
- the largest loss one bad run could cause, which is what a buyer's security review will ask first.

It is a readiness report, not insurance and not advice: the figures are indicative and no cover exists until an
insurer issues a policy.

profile.json:
    {"agent": "AP bot", "actions": ["payments", "email"], "spend_limit": 10000, "limit": 250000,
     "guardrails": ["audit_log"], "controls": {"kill_switch": true, "incident_runbook": false,
     "scoped_keys": true, "approval_threshold": 500}, "runs_per_day": 200}
"""

from __future__ import annotations

import html
import json
import math

from .core import DEFAULT_RATES, quote

FIXES = {
    "human_approval": "Require a person to approve payments, deletions and deploys above a threshold.",
    "spend_caps": "Cap what the agent can spend per transaction and per day at the payment provider, not in the prompt.",
    "sandbox": "Run code and data-changing actions in a sandbox or staging copy first.",
    "audit_log": "Keep an append-only log of every tool call, its inputs and the result.",
    "rollback": "Make every write reversible (soft deletes, refundable payments, versioned deploys).",
}
CONTROLS = {
    "kill_switch": ("A kill switch stops every run within a minute", "Add one switch that disables the agent's keys."),
    "incident_runbook": (
        "A written incident runbook, tried at least once",
        "Write who does what when the agent misbehaves, then rehearse it.",
    ),
    "scoped_keys": (
        "Each tool key can do only what the agent needs",
        "Replace admin keys with keys scoped to the agent's tasks.",
    ),
    "approval_threshold": (
        "Payments above a set amount wait for a person",
        "Set an approval threshold below the per-transaction cap.",
    ),
}
HIGH_RISK = {"payments", "trading", "data_delete", "code_deploy"}


def _load(path: str) -> dict:
    with open(path, encoding="utf-8-sig") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict):
        raise ValueError(f"{path}: the profile must be a JSON object")
    for k in ("actions", "spend_limit", "limit"):
        if k not in doc:
            raise ValueError(f"{path}: the profile needs {k!r}")
    if not isinstance(doc["actions"], list) or not doc["actions"]:
        raise ValueError(f"{path}: actions must be a non-empty list")
    return doc


def audit(doc: dict, rates=None) -> dict:
    r = rates or DEFAULT_RATES
    actions = sorted(set(doc["actions"]))
    have = sorted(set(doc.get("guardrails", [])) & set(r.guardrail_credits))
    spend, limit = float(doc["spend_limit"]), float(doc["limit"])
    if not (math.isfinite(spend) and spend >= 0 and math.isfinite(limit) and limit > 0):
        raise ValueError("spend_limit must be >= 0 and limit > 0")
    base = quote(spend, actions, have, limit, rates=r)
    gaps = []
    for g in sorted(set(r.guardrail_credits) - set(have)):
        with_g = quote(spend, actions, [*have, g], limit, rates=r).annual_premium
        gaps.append({"guardrail": g, "saves": round(base.annual_premium - with_g, 2), "fix": FIXES.get(g, "")})
    gaps.sort(key=lambda x: -x["saves"])
    controls = doc.get("controls", {}) or {}
    checks = []
    for key, (label, fix) in CONTROLS.items():
        value = controls.get(key)
        ok = bool(value) and not (key == "approval_threshold" and float(value or 0) > spend > 0)
        checks.append({"control": key, "label": label, "ok": ok, "fix": "" if ok else fix})
    risky = sorted(set(actions) & HIGH_RISK)
    factor = max(r.action_factors.get(a, 1.0) for a in actions)
    exposure = min(100, round(25 * factor * (1 + min(spend / limit, 1)) * (1 - min(len(have) * 0.08, 0.4))))
    runs = int(doc.get("runs_per_day", 0) or 0)
    worst = spend if "payments" in actions or "trading" in actions else 0.0
    return {
        "agent": str(doc.get("agent", "agent"))[:80],
        "actions": actions,
        "high_risk_actions": risky,
        "exposure": exposure,
        "premium": base.annual_premium,
        "rates": r.source,
        "gaps": gaps,
        "checks": checks,
        "worst_single_run": worst,
        "runs_per_day": runs,
        "passed": sum(c["ok"] for c in checks),
    }


def text(a: dict) -> str:
    lines = [
        f"{a['agent']}: exposure {a['exposure']}/100, indicative premium ${a['premium']:,.2f} a year ({a['rates']})"
    ]
    if a["high_risk_actions"]:
        lines.append(f"  high-risk actions: {', '.join(a['high_risk_actions'])}")
    if a["worst_single_run"]:
        lines.append(f"  one bad run can move up to ${a['worst_single_run']:,.0f} (the spend limit)")
    lines.append("  missing guardrails, by what they would save:")
    for g in a["gaps"]:
        lines.append(f"    {g['guardrail']:<15} -${g['saves']:,.2f}/yr  {g['fix']}")
    if not a["gaps"]:
        lines.append("    none")
    lines.append(f"  controls: {a['passed']} of {len(a['checks'])} in place")
    for c in a["checks"]:
        lines.append(f"    [{'x' if c['ok'] else ' '}] {c['label']}" + (f"  -> {c['fix']}" if c["fix"] else ""))
    lines.append("Readiness report: indicative figures, not insurance or advice.")
    return "\n".join(lines)


def page(a: dict) -> str:
    e = html.escape
    gaps = (
        "".join(
            f"<tr><td>{e(g['guardrail'])}</td><td>-${g['saves']:,.2f}</td><td>{e(g['fix'])}</td></tr>"
            for g in a["gaps"]
        )
        or "<tr><td colspan=3>None: every credited guardrail is in place.</td></tr>"
    )
    checks = "".join(
        f"<tr><td>{'Yes' if c['ok'] else '<b>No</b>'}</td><td>{e(c['label'])}</td><td>{e(c['fix'])}</td></tr>"
        for c in a["checks"]
    )
    worst = (
        f"<p>One bad run can move up to <b>${a['worst_single_run']:,.0f}</b>, the agent's spend limit.</p>"
        if a["worst_single_run"]
        else ""
    )
    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Insurability audit: '
        + e(a["agent"])
        + "</title><style>body{font:15px/1.5 system-ui,sans-serif;max-width:760px;margin:28px auto;"
        "padding:0 16px;color:#1d232a}table{border-collapse:collapse;width:100%;margin:8px 0 20px}td,th{border-bottom:"
        "1px solid #d6dbe0;padding:6px;text-align:left;vertical-align:top}.big{font-size:40px;font-weight:700}"
        ".note{color:#5b6670;font-size:13px}</style></head><body>"
        f"<h1>Insurability audit: {e(a['agent'])}</h1><p class=big>{a['exposure']}/100</p>"
        f"<p>Exposure score. Indicative premium <b>${a['premium']:,.2f}</b> a year on {e(a['rates'])}.</p>{worst}"
        f"<h2>Missing guardrails</h2><table><tr><th>Guardrail</th><th>Premium effect</th><th>Fix</th></tr>{gaps}"
        f"</table><h2>Controls buyers and insurers ask about</h2><table><tr><th>In place</th><th>Control</th>"
        f"<th>Fix</th></tr>{checks}</table><p class=note>A readiness report with indicative figures. It is not "
        "insurance, an offer of cover, or legal or risk advice.</p></body></html>"
    )
