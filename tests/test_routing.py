from data_sources import parse_cctp_fees, parse_curve_3pool, sweep_buy_base, sweep_sell_base
from routing import generate_routes, score_routes


def test_generation_is_deterministic():
    assert generate_routes(100_000, "USD → BRL") == generate_routes(100_000, "USD → BRL")


def test_compliance_gate_blocks_usdt_and_policy_asset():
    routes = generate_routes(10_000, "USD → BRL", "DAI")
    assert all(not r.allowed for r in routes if r.asset in {"USDT", "DAI"})
    assert any(r.allowed for r in routes if r.asset == "USDC")


def test_scoring_never_selects_blocked_route():
    routes = score_routes(generate_routes(10_000, "USD → BRL"), {"cost": 40, "latency": 20, "reliability": 25, "compliance": 15})
    assert routes[0].allowed
    assert all(r.score == 0 for r in routes if not r.allowed)


def test_amount_limit_can_stop_every_route():
    routes = generate_routes(1_500_000, "USD → BRL")
    assert not any(r.allowed for r in routes)


def test_control_plane_scenarios_stop_execution():
    assert not any(r.allowed for r in generate_routes(10_000, "USD → BRL", kyb_valid=False))
    assert not any(r.allowed for r in generate_routes(10_000, "USD → BRL", kyt_risk=70))
    assert not any(r.allowed for r in generate_routes(10_000, "USD → BRL", peg_deviation_bps=51))


def test_order_book_sweeps_multiple_levels():
    bought = sweep_buy_base([["1.00", "50"], ["1.01", "100"]], 100)
    assert round(bought["base_amount"], 4) == round(50 + 50 / 1.01, 4)
    sold = sweep_sell_base([["1.00", "50"], ["0.99", "100"]], 100)
    assert sold["quote_amount"] == 99.5


def test_circle_fee_parser():
    parsed = parse_cctp_fees([{"finalityThreshold": 1000, "minimumFee": 1},
                              {"finalityThreshold": 2000, "minimumFee": 0}])
    assert parsed["fast_fee_bps"] == 1
    assert parsed["standard_fee_bps"] == 0


def test_curve_3pool_parser():
    payload = {"data": {"poolData": [{"address": "0xbEbc44782C7dB0a1A60Cb6fe97d0b483032FF1C7",
        "name": "3pool", "usdTotal": 3_000_000, "coins": [
            {"symbol": "USDC", "decimals": "6", "poolBalance": "1000000000", "usdPrice": 1.0}]}]}}
    parsed = parse_curve_3pool(payload)
    assert parsed["assets"]["USDC"]["balance_tokens"] == 1000
