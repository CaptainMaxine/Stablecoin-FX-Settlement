"""Public-data adapters used by the educational routing MVP.

These adapters retrieve market/reference data only. They do not authenticate a
user, place orders, move funds, or provide an executable FX/off-ramp quote.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


USER_AGENT = "StableRoute-Lab/1.0 educational prototype"
CURVE_3POOL = "0xbEbc44782C7dB0a1A60Cb6fe97d0b483032FF1C7".lower()


def _get_json(url: str, timeout: float = 8.0) -> Any:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def sweep_buy_base(asks: list[list[str]], quote_amount: float) -> dict:
    """Spend quote currency across asks and return acquired base and VWAP."""
    remaining = quote_amount
    acquired = 0.0
    best = float(asks[0][0]) if asks else 0.0
    for level in asks:
        price, available = float(level[0]), float(level[1])
        spend = min(remaining, price * available)
        acquired += spend / price
        remaining -= spend
        if remaining <= 1e-8:
            break
    if remaining > 1e-6 or not acquired:
        raise ValueError("insufficient ask depth")
    vwap = quote_amount / acquired
    return {"base_amount": acquired, "vwap": vwap, "best_price": best,
            "impact_bps": max(0.0, (vwap / best - 1) * 10_000)}


def sweep_sell_base(bids: list[list[str]], base_amount: float) -> dict:
    """Sell base currency across bids and return acquired quote and VWAP."""
    remaining = base_amount
    received = 0.0
    best = float(bids[0][0]) if bids else 0.0
    for level in bids:
        price, available = float(level[0]), float(level[1])
        sold = min(remaining, available)
        received += sold * price
        remaining -= sold
        if remaining <= 1e-8:
            break
    if remaining > 1e-6 or not received:
        raise ValueError("insufficient bid depth")
    vwap = received / base_amount
    return {"quote_amount": received, "vwap": vwap, "best_price": best,
            "impact_bps": max(0.0, (1 - vwap / best) * 10_000)}


def fetch_bcb_ptax(now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    start = (now - timedelta(days=10)).strftime("%m-%d-%Y")
    end = now.strftime("%m-%d-%Y")
    base = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
            "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)")
    query = urlencode({
        "@dataInicial": f"'{start}'",
        "@dataFinalCotacao": f"'{end}'",
        "$format": "json",
        "$select": "cotacaoCompra,cotacaoVenda,dataHoraCotacao",
    })
    rows = _get_json(f"{base}?{query}").get("value", [])
    if not rows:
        raise ValueError("BCB returned no PTAX observations")
    latest = rows[-1]
    buy, sell = float(latest["cotacaoCompra"]), float(latest["cotacaoVenda"])
    return {"buy": buy, "sell": sell, "mid": (buy + sell) / 2,
            "timestamp": latest["dataHoraCotacao"], "source": "BCB PTAX"}


def fetch_coinbase_quotes(amount_usd: float) -> dict:
    """Build direct USDT and two-leg USD→USDT→USDC public-book estimates."""
    endpoint = "https://api.exchange.coinbase.com/products/{}/book?level=2"
    usdt_usd = _get_json(endpoint.format("USDT-USD"))
    usdt_usdc = _get_json(endpoint.format("USDT-USDC"))

    usdt_leg = sweep_buy_base(usdt_usd["asks"], amount_usd)
    usdt_amount = usdt_leg["base_amount"]
    usdc_leg = sweep_sell_base(usdt_usdc["bids"], usdt_amount)
    usdc_amount = usdc_leg["quote_amount"]

    def quote(output: float, impact: float, timestamp: str, path: str) -> dict:
        effective_price = amount_usd / output
        return {
            "output_amount": output,
            "effective_price_usd": effective_price,
            "deviation_bps": abs(effective_price - 1.0) * 10_000,
            "book_impact_bps": impact,
            "timestamp": timestamp,
            "path": path,
        }

    return {
        "USDT": quote(usdt_amount, usdt_leg["impact_bps"], usdt_usd.get("time", "unknown"), "USDT-USD"),
        "USDC": quote(usdc_amount, usdt_leg["impact_bps"] + usdc_leg["impact_bps"],
                      min(usdt_usd.get("time", "unknown"), usdt_usdc.get("time", "unknown")),
                      "USD→USDT→USDC (two public books)"),
        "source": "Coinbase Exchange public L2 books",
    }


def parse_curve_3pool(payload: dict) -> dict:
    pools = payload.get("data", {}).get("poolData", [])
    pool = next((p for p in pools if str(p.get("address", "")).lower() == CURVE_3POOL), None)
    if not pool:
        raise ValueError("Curve 3pool not found")
    assets = {}
    for coin in pool.get("coins", []):
        symbol = coin.get("symbol")
        if symbol not in {"USDC", "USDT", "DAI"}:
            continue
        decimals = int(coin["decimals"])
        balance = int(coin["poolBalance"]) / (10 ** decimals)
        price = float(coin.get("usdPrice") or 1.0)
        assets[symbol] = {"usd_price": price, "balance_tokens": balance, "balance_usd": balance * price}
    return {"pool_name": pool.get("name", "Curve 3pool"), "pool_address": pool["address"],
            "tvl_usd": float(pool.get("usdTotal") or 0), "assets": assets,
            "source": "Curve public API"}


def fetch_curve_3pool() -> dict:
    return parse_curve_3pool(_get_json("https://api.curve.finance/v1/getPools/all/ethereum", timeout=15))


def parse_cctp_fees(payload: list[dict]) -> dict:
    by_finality = {int(row["finalityThreshold"]): float(row["minimumFee"]) for row in payload}
    return {"fast_fee_bps": by_finality.get(1000), "standard_fee_bps": by_finality.get(2000),
            "source": "Circle CCTP fee API", "route": "Ethereum domain 0 → Base domain 6"}


def fetch_cctp_fees() -> dict:
    return parse_cctp_fees(_get_json("https://iris-api.circle.com/v2/burn/USDC/fees/0/6"))


def fetch_cctp_status(transaction_hash: str, source_domain: int = 0) -> dict:
    tx = transaction_hash.strip()
    if len(tx) != 66 or not tx.startswith("0x"):
        raise ValueError("Transaction hash must be 0x followed by 64 hex characters")
    int(tx[2:], 16)
    query = urlencode({"transactionHash": tx})
    return _get_json(f"https://iris-api.circle.com/v2/messages/{source_domain}?{query}")


def fetch_live_snapshot(amount_usd: float) -> dict:
    snapshot: dict[str, Any] = {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "errors": {}}
    for key, loader in (
        ("ptax", fetch_bcb_ptax),
        ("coinbase", lambda: fetch_coinbase_quotes(amount_usd)),
        ("curve", fetch_curve_3pool),
        ("cctp", fetch_cctp_fees),
    ):
        try:
            snapshot[key] = loader()
        except Exception as exc:  # each source fails independently; UI exposes the fallback
            snapshot["errors"][key] = f"{type(exc).__name__}: {exc}"
    return snapshot
