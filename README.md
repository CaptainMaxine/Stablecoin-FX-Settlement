# StableRoute Lab

A zero-cost, local learning MVP that ranks **synthetic** stablecoin settlement routes. It is designed to help explain routing, execution quality, controls, resilience, and auditability in an interview. It does not trade or move money.

The MVP intentionally focuses on one `USD → BRL` corridor, matching the pilot proposed in the technical design. Live mode uses four public sources without paid services or secrets; every missing or unimplemented input remains visibly modeled or synthetic.

## Truth boundary

### Historical work we can safely claim from the available record

The two supplied PDFs are **design and planning documents**, not evidence of a deployed product. They propose an autonomous cross-chain FX routing layer spanning stablecoins, venues/bridges, custody or EMI off-ramps, and monitoring. The technical design specifies a control-plane/data-plane separation, pre-trade KYB/KYC and jurisdiction gates, KYT/manual review, exposure limits, policy-versioned audit evidence, SLO-guarded failover, a peg-deviation kill switch, reconciliation, and corridor KPIs. The business outline proposes target customers, pricing, market sizing, competitors, cost assumptions, and a go-to-market plan.

Those documents use forward-looking language such as “solution,” “roadmap,” “90 days,” and “180 days.” Treat all such items as **proposed design**, not completed implementation or validated business results. Figures including 50-80% savings, sub-10-second latency, 99%+ success, market sizes, and competitor claims have not been validated by this MVP.

### Newly built in this repository

- A deterministic Python route generator using synthetic venue/bridge data
- Optional live adapters for BCB PTAX, Coinbase public order books, Curve 3pool, and Circle CCTP fees/status
- Hard pre-trade gates for amount, asset policy, synthetic KYB/KYT, and peg-deviation scenarios
- A configurable weighted score for cost, latency, reliability, and compliance
- Primary and fallback route selection
- A Streamlit ranking dashboard and downloadable audit event
- Unit tests for determinism, gating, scoring, and the no-route case

### Explicitly not implemented

Executable liquidity guarantees, wallet signing, chain/RPC calls, authenticated trading, actual KYC/KYB/KYT or sanctions screening, exposure aggregation, signed policy instructions, custody, EMI/off-ramp integration, transaction execution, settlement finality, reconciliation, SLO monitoring, database persistence, authentication, production security, and predictive/ML/AI agents. Account-level exchange fees, Brazil off-ramp pricing, route latency/reliability, and price impact remain absent or modeled.

## Live data and provenance

| Adapter | Endpoint/use | What it does not prove |
|---|---|---|
| Banco Central do Brasil PTAX | Latest observation from the PTAX OData period endpoint | Reference BRL/USD rate, not an executable customer FX quote |
| Coinbase Exchange | Public L2 `USDT-USD` and `USDT-USDC` books | USD→USDC is a derived two-leg estimate; account-specific taker fees and atomic execution are excluded |
| Curve | Public Ethereum 3pool balances, TVL, and `usdPrice` fields | Price impact remains a model; API liquidity is not guaranteed executable liquidity |
| Circle CCTP | Ethereum-domain-0 → Base-domain-6 fee endpoint; optional message lookup | A fee/status response does not execute or guarantee a transfer |

The app caches live snapshots for 60 seconds. Each source fails independently. If one is unavailable, the affected fields fall back to deterministic local inputs and the Live Data tab reports the failure. Route rows display `data_quality` and `source_note` so hybrid results cannot be mistaken for fully live quotes.

## Run locally

Requires Python 3.10+.

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
streamlit run app.py
```

Then open the local address printed in the terminal (normally `http://localhost:8501`). Run checks with:

```bash
python3 -m pytest -q
```

If `pytest` is not installed: `python3 -m pip install pytest`.

## Five-minute demo script

1. Enter `$100,000` and choose `USD → BRL`, the pilot corridor proposed in the technical design.
2. Explain that route candidates combine an asset, liquidity venue, and bridge.
3. Show that USDT fails the illustrative compliance threshold: a hard gate removes it before optimization.
4. Increase the cost weight and observe the ranking; then increase latency weight and compare.
5. Block the winning asset to simulate a policy change. The fallback becomes primary.
6. Expire KYB, raise KYT risk to 70, or push peg deviation above 50 bps; all routes stop.
7. Set amount above `$1m`; all routes stop rather than silently bypassing a control.
8. Download the audit event and explain why reproducibility and decision lineage matter.
9. Open **Live data** and identify which fields are live, derived, modeled, or synthetic.

## Learn each module

| Module | What to understand | Useful interview language |
|---|---|---|
| `generate_routes` | Fragmented liquidity; a route is a chain of execution and settlement choices | “The prototype generates comparable synthetic candidates; production quotes would need freshness and size validation.” |
| Slippage model | Larger size consumes more available depth; quoted fee is not total execution cost | “I distinguish explicit fees from market impact.” |
| Compliance gates | KYB/KYT and jurisdiction rules are policy constraints; real checks require authoritative providers | “A cheap prohibited route is not a candidate.” |
| `score_routes` | Multi-objective optimization and normalization | “Weights express policy; normalization makes different units comparable, but requires governance.” |
| Fallback | Operational resilience and degraded-mode behavior | “I retain the next eligible route, but production failover must revalidate price and controls.” |
| Audit event | Explainability, surveillance, reconciliation, incident review | “Every decision needs inputs, policy version, candidates, rejection reasons, and outcome.” |

## Interview questions and concise answers

**What is routing?**  
Selecting an eligible execution/settlement path among alternatives. The best route depends on more than headline fees: expected slippage, latency, reliability, capacity, counterparty/venue constraints, and compliance all matter.

**Why are compliance checks gates instead of score components?**  
Because a prohibited route cannot become acceptable merely by being cheaper. I gate first, then optimize among eligible choices. The numeric compliance score here is illustrative; real controls would use explicit policies and verified data.

**What is slippage?**  
The difference between the expected and realized execution price. It tends to worsen with size relative to available depth and during volatility or stale quotes.

**Why keep a fallback route?**  
The primary venue or bridge may fail or its quote may expire. A fallback reduces recovery time, but it must be re-quoted and re-checked before execution.

**How is this related to market infrastructure?**  
Both routing systems and exchanges turn intent into controlled execution. They require eligibility checks, deterministic decision rules, observable state, failure handling, and an audit trail. This demo is not an exchange or matching engine.

**What would productionization require?**  
Authenticated data sources, quote timestamps and expiry, executable liquidity, policy/version management, KYC/sanctions providers, key management, idempotency, retries, state persistence, reconciliation, monitoring, security review, and legal/compliance approval.

**Why not call the score AI?**  
It is a transparent weighted rule, not machine learning. Calling it an agent would overstate the implementation. A production agent could orchestrate tools, but controls and determinism would still be essential.

**What is the control plane versus the data plane?**  
The design separates policy and authorization from fund movement. This MVP implements only a toy decision/control layer. There is no data plane: it cannot execute, settle, or reconcile a transaction.

**Are the business-plan savings and KPI targets proven?**  
No. They are assumptions and targets from the planning documents. The simulator does not validate market size, cost reduction, latency, success rate, regulatory readiness, or customer demand.

**What did you personally do?**  
Use the honest answer below; then be ready to open `routing.py` and explain one gate, one scoring choice, and one limitation.

## Honest project description

> The original project was a technical and business design exercise for a governed cross-chain FX routing agent. I explored route optimization, control-plane policies, compliance gates, reliability, auditability, KPIs, and a possible business model. I did not build or validate the production system then. To refresh the concepts, I recently built a small local prototype with synthetic data. It generates stablecoin route candidates, simulates a subset of pre-trade controls, ranks eligible routes, preserves a fallback, and emits an audit event. It is not connected to live venues, identity providers, banks, or blockchains.

Resume-safe wording for the new work:

> Rebuilt a local educational prototype of a previously designed cross-chain routing concept, using deterministic synthetic data to demonstrate pre-trade controls, multi-factor route scoring, fallback selection, and audit logging; clearly documented production gaps and limitations.

Do not merge this new bullet into the dates or scope of the historical project in a way that implies the prototype existed then.

## Suggested two-hour study loop

- 25 min: run five scenarios and predict the result before clicking.
- 25 min: read `routing.py` and explain the data flow aloud.
- 25 min: answer the eight questions above without notes.
- 25 min: identify three production risks and propose controls.
- 20 min: rehearse the five-minute demo and the truth-boundary statement.
