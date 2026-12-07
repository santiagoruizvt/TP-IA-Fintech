"""Mercado simulado: replay de precios históricos (CSV) y AMM de producto constante x·y=k."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


class PriceFeed:
    """Replay de precios diarios. Cada paso `t` es un día del CSV."""

    def __init__(self, path: Path | str = DATA_DIR / "prices.csv"):
        self.rows: list[dict] = []
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                self.rows.append(
                    {
                        "date": datetime.fromisoformat(r["date"]),
                        **{k: float(v) for k, v in r.items() if k != "date"},
                    }
                )

    def __len__(self) -> int:
        return len(self.rows)

    def at(self, t: int) -> dict:
        return self.rows[t]

    def prices(self, t: int) -> dict[str, float]:
        return {k: v for k, v in self.rows[t].items() if k != "date"}


@dataclass
class Pool:
    """Pool base/USDC de producto constante. `depth_usd` controla la liquidez (y el slippage)."""

    pool_id: str
    base: str
    depth_usd: float
    quote: str = "USDC"
    fee: float = 0.003
    reserve_base: float = 0.0
    reserve_quote: float = 0.0

    def sync(self, base_price_usd: float) -> None:
        """Simula el arbitraje: el pool vuelve al precio del oráculo con la misma profundidad."""
        self.reserve_quote = self.depth_usd / 2
        self.reserve_base = self.reserve_quote / base_price_usd

    def tokens(self) -> set[str]:
        return {self.base, self.quote}

    def _reserves(self, token_in: str) -> tuple[float, float]:
        if token_in == self.base:
            return self.reserve_base, self.reserve_quote
        if token_in == self.quote:
            return self.reserve_quote, self.reserve_base
        raise ValueError(f"{token_in} no pertenece a {self.pool_id}")

    def spot_out(self, token_in: str, amount_in: float) -> float:
        """Salida a precio spot, sin impacto ni fee (referencia para medir slippage)."""
        r_in, r_out = self._reserves(token_in)
        return amount_in * r_out / r_in

    def quote_out(self, token_in: str, amount_in: float) -> float:
        r_in, r_out = self._reserves(token_in)
        a = amount_in * (1 - self.fee)
        return r_out * a / (r_in + a)

    def swap(self, token_in: str, amount_in: float) -> float:
        out = self.quote_out(token_in, amount_in)
        if token_in == self.base:
            self.reserve_base += amount_in
            self.reserve_quote -= out
        else:
            self.reserve_quote += amount_in
            self.reserve_base -= out
        return out


class AMM:
    def __init__(self, pools: list[Pool]):
        self.pools = {p.pool_id: p for p in pools}

    @classmethod
    def default(cls) -> "AMM":
        return cls(
            [
                Pool("amm:BTC-USDC", "BTC", depth_usd=20_000_000),
                Pool("amm:ETH-USDC", "ETH", depth_usd=10_000_000),
                # Pool poco líquido: sirve para el escenario de slippage extremo.
                Pool("amm:BTC-USDC-lite", "BTC", depth_usd=2_000),
            ]
        )

    def sync(self, prices: dict[str, float]) -> None:
        for p in self.pools.values():
            p.sync(prices[p.base])

    def get(self, pool_id: str | None) -> Pool | None:
        return self.pools.get(pool_id or "")

    def snapshot(self) -> dict:
        return {pid: (p.reserve_base, p.reserve_quote) for pid, p in self.pools.items()}

    def restore(self, snap: dict) -> None:
        for pid, (b, q) in snap.items():
            self.pools[pid].reserve_base, self.pools[pid].reserve_quote = b, q
