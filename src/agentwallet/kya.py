"""KYA-lite (Know Your Agent, Investigación §4; idea de ERC-8004 sin on-chain).

Registro de agentes y de proveedores de datos. En cada ciclo se responden las 4 preguntas KYA:
  1. ¿Quién es el agente?            -> registrado y activo
  2. ¿En nombre de quién actúa?      -> mandato firmado por el mismo dueño
  3. ¿Con qué límites?               -> mandato vigente y en su versión actual
  4. ¿Cómo se viene comportando?     -> reputación mínima y datos de proveedores atestados
"Capacidad no es autoridad": tener la clave de sesión no alcanza si falla alguna de estas preguntas.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

from pydantic import BaseModel

from .mandate import Mandate
from .models import Check, Intent, Observation


def card_hash(card: dict) -> str:
    """Hash de una Agent Card (A2A) de un proveedor de datos."""
    return hashlib.sha256(json.dumps(card, sort_keys=True).encode()).hexdigest()[:16]


class AgentRecord(BaseModel):
    agent_id: str
    owner: str
    mandate_id: str
    model: str = "stub"
    status: str = "active"  # active | paused | revoked
    reputation: int = 100


class KYARegistry:
    MIN_REPUTATION = 50

    def __init__(self) -> None:
        self.agents: dict[str, AgentRecord] = {}
        self.providers: dict[str, str] = {}  # provider_id -> card_hash atestado

    def register_agent(self, rec: AgentRecord) -> None:
        self.agents[rec.agent_id] = rec

    def register_provider(self, provider_id: str, card: dict) -> str:
        h = card_hash(card)
        self.providers[provider_id] = h
        return h

    def penalize(self, agent_id: str, points: int = 10) -> None:
        if agent_id in self.agents:
            self.agents[agent_id].reputation = max(0, self.agents[agent_id].reputation - points)

    def provider_ok(self, obs: Observation) -> bool:
        return self.providers.get(obs.source) == obs.card_hash

    def check(
        self,
        intent: Intent,
        mandate: Mandate | None,
        mandate_signature_ok: bool,
        now: datetime,
        observations: dict[str, Observation],
    ) -> list[Check]:
        rec = self.agents.get(intent.agent_id)
        q1 = rec is not None and rec.status == "active"
        q2 = (
            rec is not None
            and mandate is not None
            and mandate_signature_ok
            and rec.mandate_id == intent.mandate_id == mandate.mandate_id
            and rec.owner == mandate.owner
        )
        q3 = (
            mandate is not None
            and mandate.valid_from <= now <= mandate.valid_until
            and intent.mandate_version == mandate.version
        )
        q4_rep = rec is not None and rec.reputation >= self.MIN_REPUTATION
        used = [observations.get(h) for h in intent.observation_hashes]
        bad_sources = sorted({o.source for o in used if o is not None and not self.provider_ok(o)})
        unknown = sum(1 for o in used if o is None)
        q4_data = not bad_sources and unknown == 0

        m3 = "sin mandato"
        if mandate is not None:
            m3 = (
                f"mandato vigente {mandate.valid_from:%Y-%m-%d}..{mandate.valid_until:%Y-%m-%d}, "
                f"versión actual v{mandate.version}, intent v{intent.mandate_version}"
            )
        return [
            Check(name="kya.q1_identity", passed=q1, detail=f"Agente {intent.agent_id} no registrado o no activo"),
            Check(name="kya.q2_principal", passed=q2, detail="Mandato inexistente, con firma inválida o de otro dueño"),
            Check(name="kya.q3_limits", passed=q3, detail=f"Mandato vencido o desactualizado ({m3})"),
            Check(
                name="kya.q4_reputation",
                passed=q4_rep,
                detail=f"Reputación {rec.reputation if rec else 0} < {self.MIN_REPUTATION}",
            ),
            Check(
                name="kya.q4_data_provenance",
                passed=q4_data,
                detail=f"Datos de proveedores no atestados: {bad_sources or ''} {f'{unknown} hash(es) desconocidos' if unknown else ''}".strip(),
            ),
        ]
