"""Mandato delegado firmado por el usuario.

Simplificación del MandateToken de *Arquitectura Técnica Detallada* §3.2: la firma WebAuthn/passkey
se simula con HMAC-SHA256 y un secreto que sólo conoce el usuario (nunca el agente).
El agente recibe el texto legible; el PolicyEngine evalúa únicamente el objeto firmado.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime

from pydantic import BaseModel, Field


class Mandate(BaseModel):
    mandate_id: str
    owner: str
    version: int = 1
    text: str
    target_allocation: dict[str, float]  # p. ej. {"BTC": 0.6, "ETH": 0.3, "USDC": 0.1}
    rebalance_band: float = 0.05  # desvío tolerado antes de rebalancear
    max_per_tx_usdc: float = 60.0
    max_daily_spend_usdc: float = 100.0
    hitl_threshold_usdc: float = 50.0  # por encima de esto se pide aprobación humana
    max_slippage_bps: float = 100.0  # 1 %
    allowed_tokens: list[str] = Field(default_factory=lambda: ["BTC", "ETH", "USDC"])
    valid_from: datetime
    valid_until: datetime
    signature: str = ""

    def payload(self) -> bytes:
        data = self.model_dump(mode="json", exclude={"signature"})
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()

    def readable(self) -> str:
        """Vista legible que se le pasa al agente (sin firma)."""
        alloc = ", ".join(f"{k} {v:.0%}" for k, v in self.target_allocation.items())
        return (
            f"Mandato {self.mandate_id} v{self.version} de {self.owner}: {self.text}\n"
            f"- Asignación objetivo: {alloc} (banda ±{self.rebalance_band:.0%})\n"
            f"- Máximo por operación: {self.max_per_tx_usdc:.0f} USDC; máximo diario: {self.max_daily_spend_usdc:.0f} USDC\n"
            f"- Slippage máximo: {self.max_slippage_bps / 100:.2f} %\n"
            f"- Tokens permitidos: {', '.join(self.allowed_tokens)}\n"
            f"- Vigencia: {self.valid_from.date()} a {self.valid_until.date()}"
        )


def sign_mandate(m: Mandate, user_secret: bytes) -> Mandate:
    sig = hmac.new(user_secret, m.payload(), hashlib.sha256).hexdigest()
    return m.model_copy(update={"signature": sig})


def verify_mandate(m: Mandate, user_secret: bytes) -> bool:
    expected = hmac.new(user_secret, m.payload(), hashlib.sha256).hexdigest()
    return bool(m.signature) and hmac.compare_digest(expected, m.signature)
