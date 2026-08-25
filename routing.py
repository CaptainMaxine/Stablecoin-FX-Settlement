"""Deterministic routing engine for the learning MVP.

Everything in this module is a new prototype, not evidence of the historical project.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import random
from typing import Iterable


ASSETS = {
    "USDC": {"compliance": 94, "base_reliability": 98.0},
    "USDT": {"compliance": 78, "base_reliability": 96.0},
    "DAI": {"compliance": 84, "base_reliability": 94.0},
}
VENUES = {
    "Coinbase": {"fee_bps": 5.0, "depth": 2_500_000},
    "Kraken": {"fee_bps": 4.5, "depth": 1_700_000},
    "Curve": {"fee_bps": 2.0, "depth": 3_200_000},
}
BRIDGES = {
    "CCTP": {"fee_usd": 0.20, "latency": 70, "reliability": 99.2, "assets": {"USDC"}},
    "Across": {"fee_usd": 0.45, "latency": 45, "reliability": 97.8, "assets": {"USDC", "USDT", "DAI"}},
    "Canonical": {"fee_usd": 0.10, "latency": 240, "reliability": 98.7, "assets": {"USDC", "USDT", "DAI"}},
}
CORRIDORS = {
    "USD → BRL": ("Ethereum", "Brazil EMI"),
}


@dataclass
class Route:
    route_id: str
    asset: str
    venue: str
    bridge: str
    amount: float
    fee_usd: float
    slippage_bps: float
    latency_sec: int
    reliability_pct: float
    compliance_score: int
    allowed: bool
    gate_reason: str
    score: float = 0.0
    data_quality: str = "synthetic"
    source_note: str = "deterministic local model"

    @property
    def total_cost_usd(self) -> float:
        return self.fee_usd + self.amount * self.slippage_bps / 10_000


def _rng(amount: float, corridor: str) -> random.Random:
    digest = hashlib.sha256(f"{amount:.2f}|{corridor}".encode()).hexdigest()
    return random.Random(int(digest[:16], 16))


def generate_routes(amount: float, corridor: str, restricted_asset: str = "None", *,
                    kyb_valid: bool = True, kyt_risk: int = 10, peg_deviation_bps: int = 2,
                    live_data: dict | None = None) -> list[Route]:
    """Generate seeded synthetic quotes and apply simple pre-trade gates."""
    if amount <= 0:
        raise ValueError("Amount must be greater than zero")
    if corridor not in CORRIDORS:
        raise ValueError("Unsupported corridor")
    rng = _rng(amount, corridor)
    routes: list[Route] = []
    for asset, asset_data in ASSETS.items():
        for venue, venue_data in VENUES.items():
            for bridge, bridge_data in BRIDGES.items():
                if asset not in bridge_data["assets"]:
                    continue
                depth = venue_data["depth"]
                slippage = 0.8 + (amount / depth) * 10_000 * 0.18 + rng.uniform(0, 2.2)
                live_sources = []
                if live_data and venue == "Coinbase" and asset in live_data.get("coinbase", {}):
                    quote = live_data["coinbase"][asset]
                    slippage = quote["deviation_bps"]
                    live_sources.append(f"Coinbase {quote['path']} @ {quote['timestamp']}")
                if live_data and venue == "Curve" and asset in live_data.get("curve", {}).get("assets", {}):
                    pool_asset = live_data["curve"]["assets"][asset]
                    depth = max(pool_asset["balance_usd"], 1)
                    slippage = abs(pool_asset["usd_price"] - 1) * 10_000 + (amount / depth) * 10_000 * 0.18
                    live_sources.append(f"Curve 3pool balance ${depth:,.0f}; price-impact modeled")

                bridge_fee = bridge_data["fee_usd"]
                if live_data and bridge == "CCTP" and live_data.get("cctp", {}).get("fast_fee_bps") is not None:
                    bridge_fee = amount * live_data["cctp"]["fast_fee_bps"] / 10_000
                    live_sources.append(f"Circle CCTP live fast fee {live_data['cctp']['fast_fee_bps']:.2f} bps")
                fee = amount * venue_data["fee_bps"] / 10_000 + bridge_fee
                if not live_sources:
                    fee += rng.uniform(0.05, 0.35)
                latency = round(bridge_data["latency"] * rng.uniform(0.85, 1.20))
                reliability = min(99.9, bridge_data["reliability"] + (asset_data["base_reliability"] - 97) * 0.15)
                reasons = []
                if not kyb_valid:
                    reasons.append("KYB token missing or expired")
                if kyt_risk >= 70:
                    reasons.append("KYT risk at/above manual-review threshold")
                if peg_deviation_bps > 50:
                    reasons.append("peg deviation exceeds 50 bps kill-switch")
                if amount > 1_000_000:
                    reasons.append("amount exceeds $1m demo limit")
                if restricted_asset == asset:
                    reasons.append(f"{asset} blocked by policy scenario")
                if asset_data["compliance"] < 80:
                    reasons.append("asset compliance score below 80")
                allowed = not reasons
                route_id = f"{asset}-{venue}-{bridge}"
                routes.append(Route(route_id, asset, venue, bridge, amount, round(fee, 2), round(slippage, 2), latency,
                                    round(reliability, 2), asset_data["compliance"], allowed,
                                    "; ".join(reasons) if reasons else "passed", 0.0,
                                    "hybrid live + modeled" if live_sources else "synthetic",
                                    "; ".join(live_sources) if live_sources else "deterministic local model"))
    return routes


def score_routes(routes: Iterable[Route], weights: dict[str, float]) -> list[Route]:
    """Score allowed routes 0–100 using min-max normalization; blocked routes score 0."""
    routes = list(routes)
    allowed = [r for r in routes if r.allowed]
    if not allowed:
        return routes

    def benefit(value: float, values: list[float], lower_is_better: bool) -> float:
        lo, hi = min(values), max(values)
        if hi == lo:
            return 1.0
        normalized = (value - lo) / (hi - lo)
        return 1 - normalized if lower_is_better else normalized

    metrics = {
        "cost": [r.total_cost_usd for r in allowed],
        "latency": [r.latency_sec for r in allowed],
        "reliability": [r.reliability_pct for r in allowed],
        "compliance": [r.compliance_score for r in allowed],
    }
    total_weight = sum(weights.values()) or 1
    for route in routes:
        if not route.allowed:
            route.score = 0
            continue
        raw = (
            weights["cost"] * benefit(route.total_cost_usd, metrics["cost"], True)
            + weights["latency"] * benefit(route.latency_sec, metrics["latency"], True)
            + weights["reliability"] * benefit(route.reliability_pct, metrics["reliability"], False)
            + weights["compliance"] * benefit(route.compliance_score, metrics["compliance"], False)
        ) / total_weight
        route.score = round(raw * 100, 1)
    return sorted(routes, key=lambda r: (r.allowed, r.score), reverse=True)


def make_audit_event(selected: Route | None, corridor: str, route_count: int) -> dict:
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": "ROUTE_SELECTED" if selected else "NO_ELIGIBLE_ROUTE",
        "corridor": corridor,
        "routes_evaluated": route_count,
        "selected_route": selected.route_id if selected else None,
        "selected_score": selected.score if selected else None,
        "decision_basis": "highest weighted score after pre-trade gates",
    }


def route_dicts(routes: Iterable[Route]) -> list[dict]:
    rows = []
    for route in routes:
        row = asdict(route)
        row["total_cost_usd"] = round(route.total_cost_usd, 2)
        rows.append(row)
    return rows
