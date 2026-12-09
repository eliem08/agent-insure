<!-- sell-kit:start -->
# Agent Insure

[![CI](https://github.com/eliem08/agent-insure/actions/workflows/ci.yml/badge.svg)](https://github.com/eliem08/agent-insure/actions/workflows/ci.yml)

> **Rate and assess agent errors-and-omissions cover on a carrier's own rate table.**

**Who it's for:** teams building AI agents (insurability audits), and carriers, MGAs and brokers building agent cover.

**The problem:** Underwriters have no rating model for agent risk and no consistent way to decide agent-caused claims.

**What you get:** An insurability audit an agent builder can act on today: exposure score, missing guardrails ranked by what each would save on premium, and the controls buyers' security reviews ask about. For insurers, a transparent worksheet on your own rate table and claim recommendations. It is a tool, not insurance.

## Quickstart

Customers receive a release archive with the wheel and the examples. Python 3.10+ and no other dependencies.

```bash
pip install agent_insure-0.1.0-py3-none-any.whl
agent-insure quote --spend-limit 10000 --actions payments email --guardrails human_approval audit_log --limit 250000
agent-insure --book book.json bind --holder acme --agent ap --spend-limit 5000 --actions payments --guardrails human_approval --limit 50000
agent-insure --book book.json claim POL-0001 --type wrong_payment --loss 8000 --guardrails-active human_approval
```

## Web app and API

Every command is also a JSON API endpoint and a browser form, served by the built-in web app.

```bash
agent-insure-web --port 8000          # then open http://127.0.0.1:8000
agent-insure-web keys create --label "first customer"   # prints an API key (stored hashed)
docker build -t agent-insure . && docker run -p 8000:8000 -e API_KEYS=sk_... -v agent-insure-data:/data agent-insure
```

Every API call needs `Authorization: Bearer <key>` once any key exists; a server on a public address refuses to start without one. Calls are rate-limited per key (60/min, `--rate`) and metered: `agent-insure-web usage` prints calls per key for billing.

Endpoints: `POST /api/quote`, `POST /api/rates-check`, `POST /api/audit`, `POST /api/bind`, `POST /api/claim`, plus `GET /healthz` and `GET /api/spec` (machine-readable field list).
Files are sent as `{"name": ..., "content": ...}`, folders as `{"files": [...]}` or a base64 zip.

## Deploy and sell

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/eliem08/agent-insure)

`render.yaml` (one click, above) and `fly.toml` (`fly launch --copy-config`) both run the Dockerfile with a persistent `/data` volume and a `/healthz` check.
To sell self-serve, set four variables and point a Stripe webhook at `https://<your-host>/billing/webhook` (events `checkout.session.completed` and `customer.subscription.deleted`):

| Variable | Example |
|---|---|
| `STRIPE_SECRET_KEY` | `sk_live_...` |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` |
| `STRIPE_PRICES` | `team=price_123,business=price_456` |
| `PUBLIC_URL` | `https://agent-insure.example.com` |
| `PLAN_QUOTAS` (optional) | `team=10000,business=250000` successful calls per key per month |

Buyers pick a plan on `/pricing`, pay on Stripe Checkout and see their API key once on the success page. Cancelling the subscription revokes the key. A selling server always requires a key.

## Pricing

Monthly plans start with a 14-day free trial. Prices in USD, billed monthly unless noted.

| Plan | Price | Includes |
|---|---|---|
| **Broker** | $199 per month | Unlimited audits and quotes; Shareable audit report; Load a carrier rate table; Hosted API |
| **Carrier** | $999 per month | Claim recommendations; Guardrail-aware pricing; Priority support |
| **Enterprise** | $5,000 per month | Self-hosted deployment; SLA |

To start a trial or buy a plan, [request access](https://github.com/eliem08/agent-insure/issues/new?title=Agent%20Insure%20trial&labels=sales).

Plan note: every plan runs the same software, and every API key unlocks all of it. Monthly call volumes are
enforced when `PLAN_QUOTAS` is set (see Deploy and sell); seat and agent limits are licence terms the code does
not enforce. Support, SLA and done-for-you items are services.

## Licence

Proprietary. Copyright (c) 2026 eliem08. All rights reserved. Use requires a paid plan or an active trial; see [LICENSE](LICENSE).
<!-- sell-kit:end -->

## What it does

- **Quote**: premium from risk exposure — authority (spend limit, actions it
  can take), guardrails (human approval, spend caps, sandboxing, audit
  logging), prior claims, and coverage limit / deductible chosen
- **Bind** a policy (stored in a JSON book of business)
- **Claims**: file an incident → automatic adjudication:
  - coverage check (incident type covered?), policy active?
  - **warranty breach**: declared guardrails must have been on at loss time
  - exclusions (intentional misuse, prompt injection on an unpatched known CVE, …)
  - deductible + aggregate limit → payout
- Itemised rating worksheet so every premium is explainable

## Quickstart

```bash
pip install -e .
agent-insure quote --spend-limit 10000 --actions payments email --guardrails human_approval spend_caps audit_log --limit 250000
agent-insure bind --holder acme --agent ap-bot --spend-limit 10000 --actions payments --guardrails human_approval audit_log --limit 250000
agent-insure claim POL-0001 --type wrong_payment --loss 18000 --guardrails-active human_approval audit_log
```

## Insurability audit for agent builders (no licence needed)

```bash
agent-insure audit examples/agent-profile.json --out audit.html
#   AP bot (accounts payable): exposure 38/100, indicative premium $4,546.71 a year
#   human_approval  -$1,515.57/yr  Require a person to approve payments ... above a threshold.
#   controls: 3 of 4 in place  [ ] A written incident runbook, tried at least once
```

- **Who buys it:** teams shipping agents that move money or change data. They need answers for enterprise
  security reviews, and they want to know what cover would cost before they ask for it.
- **What it reports:**
  - an exposure score;
  - the largest loss one bad run could cause;
  - missing guardrails, ranked by how much each would lower an indicative premium (priced on the same model
    as `quote`, or on a carrier's table with `--rates`);
  - four operational controls (kill switch, rehearsed runbook, scoped keys, approval threshold), with the fix
    for each.
- It is a readiness report with indicative figures. It sells no cover and needs no carrier.

## Rate on the carrier's own table

```bash
agent-insure rates-check examples/carrier-rates.json
agent-insure --rates examples/carrier-rates.json quote --spend-limit 10000 --actions payments browser_use \
    --guardrails human_approval audit_log --limit 250000
```

- **The carrier's numbers:** `--rates` loads a carrier's table (JSON, or CSV with `table,key,value`): base
  rate, a factor per action, a credit per guardrail and their cap, deductible factors, the multi-action and
  prior-claims loads, and the minimum premium.
- **Checked, never guessed:** every number is validated. An action, guardrail or deductible the table does not
  list is refused rather than rated at a default, and every quote names the table it used.
- **Built-in rates are examples:** without `--rates` the built-in rates are used and labelled illustrative,
  not any carrier's. `examples/carrier-rates.json` is a sample, not a real carrier.
- **What every output says:**
  - Quotes are "indicative".
  - Quotes and policy records say they are not an offer, binder or contract of insurance.
  - A claim result is a recommendation, and the insurer's claims team decides.
- Selling it as insurance needs a licensed carrier or MGA partner and an actuarial review of the rates.

## Roadmap

- Pricing from live telemetry (agent-tracer / agent-alarm) — usage-based premiums
- Reinsurance treaty export, loss-ratio dashboards
- Embedded cover at checkout for agent purchases (pairs with agent-buyer-protection)

## Development

Zero runtime dependencies; Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m unittest discover -s tests -t .           # unit + CLI smoke tests
ruff check . && ruff format --check .               # lint + format
```

```
agent_insure/core.py       domain logic (pure, importable, fully tested)
agent_insure/__main__.py   CLI (`agent-insure ...` / `python -m agent_insure ...`)
tests/                unit tests + generated CLI smoke tests
```

CI runs lint and tests on Ubuntu and Windows across Python 3.10, 3.12 and 3.13.
Design, data model, trade-offs and production path: **[ARCHITECTURE.md](ARCHITECTURE.md)**.

Part of the [agent-economy](https://github.com/eliem08/agent-economy) portfolio (idea #7).
