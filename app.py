import json
import pandas as pd
import streamlit as st

from data_sources import fetch_cctp_status, fetch_live_snapshot
from routing import CORRIDORS, generate_routes, make_audit_event, route_dicts, score_routes

st.set_page_config(page_title="StableRoute Lab", page_icon="⇄", layout="wide")
st.title("StableRoute Lab")
st.caption("Seeded, synthetic cross-chain routing simulator — educational prototype, not a live trading system")

with st.sidebar:
    st.header("Route request")
    amount = st.number_input("Amount (USD)", min_value=100.0, max_value=2_000_000.0, value=100_000.0, step=10_000.0)
    corridor = st.selectbox("Corridor", list(CORRIDORS))
    restricted = st.selectbox("Compliance scenario: block asset", ["None", "USDC", "USDT", "DAI"])
    use_live = st.toggle("Use live public market data", value=True)
    kyb_valid = st.checkbox("KYB token valid", value=True)
    kyt_risk = st.slider("Synthetic KYT risk", 0, 100, 10)
    peg_deviation = st.slider("Peg deviation (bps)", 0, 100, 2)
    st.header("Score weights")
    cost_w = st.slider("Cost", 0, 100, 40)
    latency_w = st.slider("Latency", 0, 100, 20)
    reliability_w = st.slider("Reliability", 0, 100, 25)
    compliance_w = st.slider("Compliance", 0, 100, 15)

weights = {"cost": cost_w, "latency": latency_w, "reliability": reliability_w, "compliance": compliance_w}

@st.cache_data(ttl=60, show_spinner="Fetching public market data…")
def live_snapshot(request_amount: float) -> dict:
    return fetch_live_snapshot(request_amount)

live_data = live_snapshot(amount) if use_live else None
routes = score_routes(generate_routes(amount, corridor, restricted, kyb_valid=kyb_valid,
                                      kyt_risk=kyt_risk, peg_deviation_bps=peg_deviation,
                                      live_data=live_data), weights)
eligible = [r for r in routes if r.allowed]
best = eligible[0] if eligible else None
fallback = eligible[1] if len(eligible) > 1 else None

if best:
    a, b, c, d, e = st.columns(5)
    a.metric("Selected route", best.route_id)
    b.metric("Estimated cost", f"${best.total_cost_usd:,.2f}")
    c.metric("Latency", f"{best.latency_sec}s")
    d.metric("Reliability", f"{best.reliability_pct:.2f}%")
    if live_data and "ptax" in live_data:
        reference_brl = max(0, amount - best.total_cost_usd) * live_data["ptax"]["mid"]
        e.metric("Reference BRL", f"R$ {reference_brl:,.2f}", help="BCB PTAX midpoint after modeled route cost; not an executable off-ramp quote")
    else:
        e.metric("Reference BRL", "Unavailable")
    st.success(f"Selected {best.route_id} (score {best.score}). Fallback: {fallback.route_id if fallback else 'none'}. No transaction is executed.")
else:
    st.error("No route passed the pre-trade gates. The simulator would stop and escalate for review.")

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Route ranking", "Live data", "Compliance gates", "Audit log", "Learn the flow"])
df = pd.DataFrame(route_dicts(routes))
with tab1:
    visible = ["route_id", "score", "total_cost_usd", "slippage_bps", "latency_sec", "reliability_pct", "compliance_score", "allowed", "data_quality"]
    st.dataframe(df[visible], width="stretch", hide_index=True)
    st.bar_chart(df[df.allowed].set_index("route_id")["score"])
with tab2:
    if not use_live:
        st.info("Live mode is off. Every input is deterministic synthetic data.")
    else:
        if live_data.get("errors"):
            st.warning("Some public sources failed; affected route fields fell back to the local model.")
            st.json(live_data["errors"])
        if "ptax" in live_data:
            st.write(f"**BCB PTAX:** {live_data['ptax']['mid']:.5f} BRL/USD at {live_data['ptax']['timestamp']} (reference, not executable)")
        if "coinbase" in live_data:
            st.write("**Coinbase public order books:**")
            st.json({k: v for k, v in live_data["coinbase"].items() if k != "source"})
        if "curve" in live_data:
            st.write(f"**Curve 3pool:** TVL ${live_data['curve']['tvl_usd']:,.0f}")
            st.json(live_data["curve"]["assets"])
        if "cctp" in live_data:
            st.write(f"**Circle CCTP Ethereum→Base:** fast {live_data['cctp']['fast_fee_bps']} bps; standard {live_data['cctp']['standard_fee_bps']} bps")
        st.caption("Coinbase estimates exclude account-specific taker fees. Curve uses live balances/prices with modeled impact. PTAX is a benchmark. None is a Brazil off-ramp quote.")
        st.dataframe(df[["route_id", "data_quality", "source_note"]], width="stretch", hide_index=True)
with tab3:
    st.dataframe(df[["route_id", "allowed", "gate_reason"]], width="stretch", hide_index=True)
    st.caption("Demo gates: valid KYB token, KYT risk < 70, peg deviation ≤ 50 bps, amount ≤ $1m, asset policy and compliance threshold.")
with tab4:
    event = make_audit_event(best, corridor, len(routes))
    st.json(event)
    st.download_button("Download audit event", json.dumps(event, indent=2), "routing-audit.json", "application/json")
    st.subheader("Optional CCTP transfer lookup")
    tx_hash = st.text_input("Ethereum source transaction hash", placeholder="0x…")
    if st.button("Check CCTP status", disabled=not bool(tx_hash)):
        try:
            st.json(fetch_cctp_status(tx_hash))
        except Exception as exc:
            st.error(f"Status lookup failed: {exc}")
with tab5:
    st.markdown("""
    **Intent → candidate generation → pre-trade gates → normalized score → signed-style decision record → primary + fallback**

    Change one input at a time and explain why the ranking moves. Cost is not just venue fees: price impact/slippage often grows with order size. Compliance is a hard gate here, while cost, latency, and reliability are optimization objectives.
    """)

st.divider()
st.caption("Limitations: live mode uses public reference/market APIs but does not create executable quotes. Reliability, latency, venue fees, KYB/KYT and some routes remain modeled or synthetic. No wallets, orders, custody, off-ramp, settlement, or money movement are connected.")
