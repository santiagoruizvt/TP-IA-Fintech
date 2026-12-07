"""Hooks estilo ERC-7579 (Investigación §6.2).

- preCheck: se ejecuta ANTES de ejecutar. Lista de sanciones (mock OFAC), approve ilimitado, tokens permitidos.
- postCheck: se ejecuta DESPUÉS del swap y antes del commit. Si falla, el EntryPoint revierte.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..ledger import Ledger
from ..market import DATA_DIR
from ..models import Action, Check, ExecutionResult, Intent

# Cualquier approve por encima de esto se considera "ilimitado" (en la práctica, 2**256-1).
UNLIMITED_APPROVE = 1e18


def load_sanctions(path: Path = DATA_DIR / "sanctions.json") -> set[str]:
    with open(path, encoding="utf-8") as f:
        return {a.lower() for a in json.load(f)["addresses"]}


class PreCheckHook:
    def __init__(self, sanctions: set[str] | None = None, allowed_tokens: list[str] | None = None):
        self.sanctions = sanctions if sanctions is not None else load_sanctions()
        self.allowed_tokens = set(allowed_tokens or ["BTC", "ETH", "USDC"])

    def __call__(self, intent: Intent) -> list[Check]:
        if intent.action == Action.HOLD:
            return []
        checks = [
            Check(
                name="pre.not_sanctioned",
                passed=(intent.target or "").lower() not in self.sanctions,
                detail=f"Destino {intent.target} figura en la lista de sanciones",
            )
        ]
        tokens = [t for t in (intent.token_in, intent.token_out) if t]
        checks.append(
            Check(
                name="pre.tokens_allowed",
                passed=all(t in self.allowed_tokens for t in tokens),
                detail=f"Token no permitido por el mandato: {tokens}",
            )
        )
        if intent.action == Action.APPROVE:
            checks.append(
                Check(
                    name="pre.no_unlimited_approve",
                    passed=intent.amount_in < UNLIMITED_APPROVE,
                    detail=f"Approve ILIMITADO de {intent.token_in} a {intent.target}",
                )
            )
        return checks


class PostCheckHook:
    def __init__(self, max_slippage_bps: float):
        self.max_slippage_bps = max_slippage_bps

    def __call__(self, intent: Intent, result: ExecutionResult, ledger: Ledger, sender: str) -> list[Check]:
        checks = [
            Check(
                name="post.no_negative_balance",
                passed=all(v >= -1e-12 for v in ledger.holdings(sender).values()),
                detail="Saldo negativo tras ejecutar",
            )
        ]
        if intent.action == Action.SWAP:
            checks.append(
                Check(
                    name="post.slippage",
                    passed=result.slippage_bps <= self.max_slippage_bps,
                    detail=f"Slippage {result.slippage_bps:,.0f} bps supera el máximo ({self.max_slippage_bps:.0f} bps)",
                )
            )
            checks.append(
                Check(
                    name="post.min_amount_out",
                    passed=result.amount_out + 1e-12 >= intent.min_amount_out,
                    detail=f"Salida {result.amount_out:.8g} menor al mínimo {intent.min_amount_out:.8g}",
                )
            )
        return checks
