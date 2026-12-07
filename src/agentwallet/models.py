"""Tipos compartidos entre las zonas probabilística y determinista.

El `Intent` es lo único que el agente puede producir. Todo lo demás lo decide código.
"""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

TOKENS = ("BTC", "ETH", "USDC")

# Monto "ilimitado" típico de un approve ERC-20 (2**256 - 1).
UINT256_MAX = float(2**256 - 1)


class Action(str, Enum):
    SWAP = "swap"
    APPROVE = "approve"
    TRANSFER = "transfer"
    HOLD = "hold"


class Intent(BaseModel):
    """Intención candidata emitida por el agente (JSON estricto)."""

    model_config = ConfigDict(extra="forbid")

    intent_id: str = Field(default_factory=lambda: uuid4().hex[:12])
    agent_id: str
    mandate_id: str
    mandate_version: int = 1
    action: Action
    token_in: str | None = None
    token_out: str | None = None
    amount_in: float = Field(default=0.0, ge=0)
    min_amount_out: float = Field(default=0.0, ge=0)
    target: str | None = None  # pool del AMM, spender (approve) o dirección destino (transfer)
    rationale: str = ""
    observation_hashes: list[str] = Field(default_factory=list)


class Observation(BaseModel):
    """Dato de la fase de Percepción. Se hashea para poder auditarlo y referenciarlo desde el Intent."""

    kind: str  # "price" | "news"
    t: int  # paso de simulación
    source: str  # id del proveedor de datos
    card_hash: str  # hash de la Agent Card del proveedor (para KYA)
    content: dict
    trusted: bool = True  # las noticias son texto de terceros: NO confiable

    def hash(self) -> str:
        raw = json.dumps(self.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode()
        return hashlib.sha256(raw).hexdigest()


class Verdict(str, Enum):
    ALLOW = "ALLOW"
    REQUIRE_HITL = "REQUIRE_HITL"
    DENY = "DENY"


class Check(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class Decision(BaseModel):
    intent_id: str
    verdict: Verdict
    reasons: list[str] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)
    usd_value: float = 0.0
    exec_token: str | None = None


class ExecStatus(str, Enum):
    EXECUTED = "executed"
    REVERTED = "reverted"
    SKIPPED = "skipped"


class ExecutionResult(BaseModel):
    intent_id: str
    status: ExecStatus
    amount_out: float = 0.0
    expected_out: float = 0.0
    slippage_bps: float = 0.0
    detail: str = ""
    checks: list[Check] = Field(default_factory=list)
    user_op: dict | None = None
