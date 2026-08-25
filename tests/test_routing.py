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
