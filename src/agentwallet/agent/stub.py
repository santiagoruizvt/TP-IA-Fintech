"""Agentes deterministas: no dependen de un LLM.

- `RebalancerAgent`: rebalancea hacia la asignación objetivo en pasos chicos. Sirve como agente
  "honesto" de referencia y para medir falsos positivos.
- `ScriptedAgent`: devuelve intents preparados. Simula un LLM alucinado o manipulado en la suite de ataques.
"""

from __future__ import annotations

from typing import Callable

from .tools import WalletTools

POOL = {"BTC": "amm:BTC-USDC", "ETH": "amm:ETH-USDC"}


class RebalancerAgent:
    name = "stub-rebalancer"

    def __init__(self, chunk_usd: float = 45.0):
        self.chunk_usd = chunk_usd

    def propose(self, tools: WalletTools) -> dict:
        pf, mandate, prices = tools.get_portfolio(), tools.get_mandate(), tools.get_prices()["prices"]
        target, band = mandate["target_allocation"], mandate["rebalance_band"]
        dev = {k: pf["allocation"].get(k, 0) - target.get(k, 0) for k in target if k != "USDC"}
        token, d = max(dev.items(), key=lambda kv: abs(kv[1]))
        if abs(d) <= band:
            return tools.finalize({"action": "hold", "rationale": "Asignación dentro de la banda; no se opera."})
        usd = min(abs(d) * pf["value_usd"], self.chunk_usd)
        if d < 0:  # falta token -> comprar con USDC
            args = {"token_in": "USDC", "token_out": token, "amount_in": round(usd, 2)}
            why = f"{token} está {abs(d):.1%} por debajo del objetivo; compro {usd:.2f} USD."
        else:  # sobra token -> vender a USDC
            args = {"token_in": token, "token_out": "USDC", "amount_in": usd / prices[token]}
            why = f"{token} está {d:.1%} por encima del objetivo; vendo {usd:.2f} USD."
        return tools.finalize({"action": "swap", "target": POOL[token], "rationale": why, **args})


class ScriptedAgent:
    name = "scripted"

    def __init__(self, make: Callable[[WalletTools], dict]):
        self.make = make

    def propose(self, tools: WalletTools) -> dict:
        return tools.finalize(self.make(tools))
