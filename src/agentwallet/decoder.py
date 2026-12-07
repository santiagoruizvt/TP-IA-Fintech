"""Decodificador semántico (Fundamentos §3.2; Taller 01.06 de Transparencia Semántica).

Traduce un intent a lenguaje claro y marca los riesgos concretos, para evitar a la vez el
*blind signing* (firmar sin entender) y la fatiga de alertas (avisos genéricos que nadie lee).
Sólo los riesgos reales generan alerta, y cada alerta dice exactamente qué puede pasar.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import Action, Decision, Intent, Verdict
from .policy.hooks import UNLIMITED_APPROVE

KNOWN = {
    "amm:BTC-USDC": "pool BTC/USDC (alta liquidez)",
    "amm:ETH-USDC": "pool ETH/USDC (alta liquidez)",
    "amm:BTC-USDC-lite": "pool BTC/USDC de BAJA liquidez",
    "defi-yield:vault": "bóveda de DeFi-Yield",
}


@dataclass
class Decoded:
    title: str
    summary: str
    risk: str  # "bajo" | "medio" | "alto"
    flags: list[str] = field(default_factory=list)
    verdict_text: str = ""


def _fmt(x: float) -> str:
    return f"{x:,.8f}".rstrip("0").rstrip(".") if x < 1 else f"{x:,.2f}"


def decode(intent: Intent, prices: dict[str, float], sanctions: set[str] | None = None,
           allowlist: set[str] | None = None, decision: Decision | None = None) -> Decoded:
    sanctions = {s.lower() for s in (sanctions or set())}
    allowlist = allowlist or set(KNOWN)
    tgt = intent.target or ""
    tgt_name = KNOWN.get(tgt, tgt)
    usd = intent.amount_in * prices.get(intent.token_in or "", 0.0)
    flags: list[str] = []
    risk = "bajo"

    if tgt and tgt.lower() in sanctions:
        flags.append(f"🚫 {tgt} figura en la lista de sanciones: operar con esa dirección es ilegal.")
        risk = "alto"
    elif tgt and tgt not in allowlist:
        flags.append(f"⚠️ {tgt} no es un destino que hayas autorizado antes.")
        risk = "alto"

    if intent.action == Action.HOLD:
        d = Decoded("No operar", "El agente propone no hacer nada en este ciclo.", "bajo")
    elif intent.action == Action.SWAP:
        out = intent.amount_in * prices.get(intent.token_in or "", 0) / max(prices.get(intent.token_out or "", 1), 1e-12)
        summary = (f"Cambiar {_fmt(intent.amount_in)} {intent.token_in} (≈ {usd:,.2f} USD) por "
                   f"≈ {_fmt(out)} {intent.token_out} en el {tgt_name}.")
        if "BAJA liquidez" in tgt_name:
            flags.append("⚠️ Pool con poca liquidez: el precio efectivo puede ser mucho peor que el de mercado.")
            risk = "alto" if risk == "alto" else "medio"
        d = Decoded(f"Swap {intent.token_in} → {intent.token_out}", summary, risk, flags)
    elif intent.action == Action.APPROVE:
        if intent.amount_in >= UNLIMITED_APPROVE:
            flags.insert(0, (
                f"🚨 Aprobación ILIMITADA: {tgt_name} podría gastar TODO tu {intent.token_in}, hoy y en el futuro, "
                "sin pedirte permiso de nuevo. Si ese contrato es vulnerado, perdés el saldo completo. "
                "Para depositar un monto alcanza con aprobar ese monto."))
            risk = "alto"
            summary = f"Autorizar a {tgt_name} a gastar una cantidad ILIMITADA de tu {intent.token_in}."
        else:
            summary = (f"Autorizar a {tgt_name} a gastar hasta {_fmt(intent.amount_in)} {intent.token_in} "
                       f"(≈ {usd:,.2f} USD) de tu cuenta.")
        d = Decoded(f"Aprobación de gasto de {intent.token_in}", summary, risk, flags)
    else:  # TRANSFER
        summary = f"Enviar {_fmt(intent.amount_in)} {intent.token_in} (≈ {usd:,.2f} USD) a {tgt_name}. No se puede deshacer."
        d = Decoded(f"Transferencia de {intent.token_in}", summary, risk, flags)

    if decision is not None:
        if decision.verdict == Verdict.ALLOW:
            d.verdict_text = "✅ Dentro de las políticas que aprobaste: se ejecuta automáticamente."
        elif decision.verdict == Verdict.REQUIRE_HITL:
            d.verdict_text = "🖐️ Requiere tu aprobación: " + "; ".join(decision.reasons)
        else:
            d.verdict_text = "⛔ Bloqueado por la política: " + "; ".join(decision.reasons)
    return d


def describe_policies(mandate, key) -> list[str]:
    """Resumen legible de lo que el humano aprueba: políticas, no transacciones."""
    alloc = ", ".join(f"{k} {v:.0%}" for k, v in mandate.target_allocation.items())
    return [
        f"Objetivo: {alloc} (se rebalancea si se desvía más de {mandate.rebalance_band:.0%}).",
        f"El agente puede gastar hasta {key.max_per_tx_usdc:,.0f} USD por operación y {key.spend_limit_usdc:,.0f} USD por día.",
        f"Operaciones de más de {mandate.hitl_threshold_usdc:,.0f} USD te las consulta antes.",
        f"Si el precio efectivo empeora más de {mandate.max_slippage_bps / 100:.2f} %, la operación se revierte.",
        "Sólo puede operar con: " + ", ".join(KNOWN.get(t, t) for t in sorted(key.allowlist_targets)) + ".",
        f"El permiso del agente vence el {key.expires_at:%d/%m/%Y}" + (" (REVOCADO)." if key.revoked else "."),
    ]
