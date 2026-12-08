"""Load a carrier's rate table, so quotes use the carrier's filed numbers instead of the built-in examples.

A rate table is JSON (or a CSV with columns table,key,value) holding:

    {"carrier": "Example Mutual", "version": "AGT-EO 2027-01",
     "base_rate": 0.011,                      # annual premium as a share of the limit
     "action_factors": {"payments": 1.5, "email": 1.0, ...},
     "guardrail_credits": {"human_approval": 0.25, ...},
     "max_credit": 0.5,                       # most the guardrail credits can take off together
     "deductible_factors": {"1000": 0.93, "5000": 0.84},
     "multi_action_load": 0.1,                # extra per additional action type
     "claims_load": 0.25,                     # extra per prior claim
     "minimum_premium": 300}

Every number is checked (factors > 0, credits between 0 and 1) and an action, guardrail or deductible the table
does not list is refused rather than rated at a default. `rates-check FILE` shows what a table contains.
"""

from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Rates:
    carrier: str
    version: str
    base_rate: float
    action_factors: dict
    guardrail_credits: dict
    max_credit: float
    deductible_factors: dict  # int deductible -> factor
    multi_action_load: float = 0.1
    claims_load: float = 0.25
    minimum_premium: float = 250.0
    illustrative: bool = False
    notes: list = field(default_factory=list)

    @property
    def source(self) -> str:
        if self.illustrative:
            return "built-in illustrative rates, not any carrier's filed rates"
        return f"{self.carrier} rate table {self.version}"


def _num(where: str, v, low: float | None = 0.0, high: float | None = None, strict_low: bool = False) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{where}: {v!r} is not a number") from None
    if (
        not math.isfinite(x)
        or (low is not None and (x <= low if strict_low else x < low))
        or (high is not None and x > high)
    ):
        bounds = f"{'>' if strict_low else '>='} {low}" + (f" and <= {high}" if high is not None else "")
        raise ValueError(f"{where}: {v!r} must be {bounds}")
    return x


def from_dict(doc: dict) -> Rates:
    if not isinstance(doc, dict):
        raise ValueError("a rate table must be a JSON object")
    missing = [
        k
        for k in ("carrier", "version", "base_rate", "action_factors", "guardrail_credits", "deductible_factors")
        if k not in doc
    ]
    if missing:
        raise ValueError(f"the rate table is missing {missing}")
    carrier, version = str(doc["carrier"]).strip(), str(doc["version"]).strip()
    if not carrier or not version:
        raise ValueError("carrier and version must not be empty")
    actions = {str(k): _num(f"action_factors.{k}", v, 0, strict_low=True) for k, v in doc["action_factors"].items()}
    credits = {str(k): _num(f"guardrail_credits.{k}", v, 0, 1) for k, v in doc["guardrail_credits"].items()}
    deductibles = {}
    for k, v in doc["deductible_factors"].items():
        ded = _num(f"deductible_factors key {k}", k, 0)
        if ded != int(ded):
            raise ValueError(f"deductible {k!r} must be a whole amount")
        deductibles[int(ded)] = _num(f"deductible_factors.{k}", v, 0, strict_low=True)
    if not actions or not deductibles:
        raise ValueError("action_factors and deductible_factors need at least one entry")
    return Rates(
        carrier,
        version,
        _num("base_rate", doc["base_rate"], 0, 1, strict_low=True),
        actions,
        credits,
        _num("max_credit", doc.get("max_credit", 0.6), 0, 1),
        deductibles,
        _num("multi_action_load", doc.get("multi_action_load", 0.1), 0, 5),
        _num("claims_load", doc.get("claims_load", 0.25), 0, 10),
        _num("minimum_premium", doc.get("minimum_premium", 250), 0),
    )


def load(path: str) -> Rates:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    if path.lower().endswith(".csv"):
        doc: dict = {"action_factors": {}, "guardrail_credits": {}, "deductible_factors": {}}
        rows = list(csv.DictReader(text.splitlines()))
        if not rows or set(rows[0]) < {"table", "key", "value"}:
            raise ValueError(f"{path}: a CSV rate table needs columns table,key,value")
        for n, r in enumerate(rows, 2):
            table, key, value = ((r.get(c) or "").strip() for c in ("table", "key", "value"))
            if table in doc and isinstance(doc[table], dict):
                doc[table][key] = value
            elif table == "setting":
                doc[key] = value
            else:
                raise ValueError(
                    f"{path} line {n}: table must be setting, action_factors, guardrail_credits or "
                    f"deductible_factors, got {table!r}"
                )
        return from_dict(doc)
    try:
        return from_dict(json.loads(text))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path}: not valid JSON ({e.msg} at line {e.lineno})") from None
