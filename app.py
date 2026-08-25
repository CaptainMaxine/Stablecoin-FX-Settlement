import json
import pandas as pd
import streamlit as st

from routing import CORRIDORS, generate_routes, make_audit_event, route_dicts, score_routes

st.set_page_config(page_title="StableRoute Lab", page_icon="⇄", layout="wide")
st.title("StableRoute Lab")
st.caption("Seeded, synthetic cross-chain routing simulator — educational prototype, not a live trading system")

with st.sidebar:
    st.header("Route request")
    amount = st.number_input("Amount (USD)", min_value=100.0, max_value=2_000_000.0, value=100_000.0, step=10_000.0)
    corridor = st.selectbox("Corridor", list(CORRIDORS))
    restricted = st.selectbox("Compliance scenario: block asset", ["None", "USDC", "USDT", "DAI"])
    kyb_valid = st.checkbox("KYB token valid", value=True)
    kyt_risk = st.slider("Synthetic KYT risk", 0, 100, 10)
    peg_deviation = st.slider("Peg deviation (bps)", 0, 100, 2)
    st.header("Score weights")
    cost_w = st.slider("Cost", 0, 100, 40)
    latency_w = st.slider("Latency", 0, 100, 20)
    reliability_w = st.slider("Reliability", 0, 100, 25)
    compliance_w = st.slider("Compliance", 0, 100, 15)

weights = {"cost": cost_w, "latency": latency_w, "reliability": reliability_w, "compliance": compliance_w}
routes = score_routes(generate_routes(amount, corridor, restricted, kyb_valid=kyb_valid,
                                      kyt_risk=kyt_risk, peg_deviation_bps=peg_deviation), weights)
eligible = [r for r in routes if r.allowed]
best = eligible[0] if eligible else None
fallback = eligible[1] if len(eligible) > 1 else None

if best:
    a, b, c, d = st.columns(4)
    a.metric("Selected route", best.route_id)
    b.metric("Estimated cost", f"${best.total_cost_usd:,.2f}")
    c.metric("Latency", f"{best.latency_sec}s")
    d.metric("Reliability", f"{best.reliability_pct:.2f}%")
    st.success(f"Selected {best.route_id} (score {best.score}). Fallback: {fallback.route_id if fallback else 'none'}. No transaction is executed.")
else:
    st.error("No route passed the pre-trade gates. The simulator would stop and escalate for review.")

tab1, tab2, tab3, tab4 = st.tabs(["Route ranking", "Compliance gates", "Audit log", "Learn the flow"])
df = pd.DataFrame(route_dicts(routes))
with tab1:
    visible = ["route_id", "score", "total_cost_usd", "slippage_bps", "latency_sec", "reliability_pct", "compliance_score", "allowed"]
    st.dataframe(df[visible], width="stretch", hide_index=True)
    st.bar_chart(df[df.allowed].set_index("route_id")["score"])
with tab2:
    st.dataframe(df[["route_id", "allowed", "gate_reason"]], width="stretch", hide_index=True)
    st.caption("Demo gates: valid KYB token, KYT risk < 70, peg deviation ≤ 50 bps, amount ≤ $1m, asset policy and compliance threshold.")
with tab3:
    event = make_audit_event(best, corridor, len(routes))
    st.json(event)
    st.download_button("Download audit event", json.dumps(event, indent=2), "routing-audit.json", "application/json")
with tab4:
    st.markdown("""
    **Intent → candidate generation → pre-trade gates → normalized score → signed-style decision record → primary + fallback**

    Change one input at a time and explain why the ranking moves. Cost is not just venue fees: price impact/slippage often grows with order size. Compliance is a hard gate here, while cost, latency, and reliability are optimization objectives.
    """)

st.divider()
st.caption("Limitations: all quotes, reliability figures, risk inputs, policy scores and venues are synthetic. KYB/KYT controls are UI scenarios, not real verification. No wallets, bridges, exchanges, APIs, custody, settlement, or money movement are connected.")
