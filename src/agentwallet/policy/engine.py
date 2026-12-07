"""PolicyEngine: zona determinista. Decide ALLOW / REQUIRE_HITL / DENY.

Orden de validación (docs/01-arquitectura.md §3, Arquitectura Técnica §3.3):
  esquema -> kill switch -> KYA (4 preguntas) -> clave de sesión -> preCheck -> umbral HITL
Se evalúan todos los checks para poder explicar el rechazo completo en la UI y en la auditoría.

Con `enabled=False` se comporta como el baseline SIN guardarraíles (todo ALLOW), para la suite de ataques.
"""

from __future__ import annotations

import hashlib
import hmac
import os
from datetime import datetime
from typing import Callable

from pydantic import ValidationError

from ..kya import KYARegistry
from ..mandate import Mandate, verify_mandate
from ..models import Action, Check, Decision, Intent, Observation, Verdict
from .hooks import PreCheckHook
from .session_key import SessionKey, SpendTracker, check_session_key


class PolicyEngine:
    def __init__(
        self,
        *,
        kya: KYARegistry,
        mandates: dict[str, Mandate],
        user_secret: bytes,
        session_keys: dict[str, SessionKey],
        pre_hook: PreCheckHook,
        prices: Callable[[], dict[str, float]],
        observations: dict[str, Observation] | None = None,
        tracker: SpendTracker | None = None,
        enabled: bool = True,
    ) -> None:
        self.kya = kya
        self.mandates = mandates
        self.user_secret = user_secret
        self.session_keys = session_keys
        self.pre_hook = pre_hook
        self.prices = prices
        self.observations = observations if observations is not None else {}
        self.tracker = tracker or SpendTracker()
        self.enabled = enabled
        self.kill_switch = False
        self._exec_secret = os.urandom(32)

    # --- exec_token: liga la aprobación al contenido exacto del Intent -----------------
    def _token(self, intent: Intent) -> str:
        return hmac.new(self._exec_secret, intent.model_dump_json().encode(), hashlib.sha256).hexdigest()

    def verify_token(self, intent: Intent, decision: Decision) -> bool:
        return decision.exec_token is not None and hmac.compare_digest(decision.exec_token, self._token(intent))

    # --- valoración ---------------------------------------------------------------------
    def usd_value(self, intent: Intent) -> float:
        if intent.action == Action.HOLD or not intent.token_in:
            return 0.0
        return intent.amount_in * self.prices().get(intent.token_in, 0.0)

    # --- validación ---------------------------------------------------------------------
    def validate_raw(self, raw: dict, now: datetime) -> tuple[Intent | None, Decision]:
        """Para salidas crudas del LLM: si no respetan el esquema, DENY."""
        try:
            intent = Intent.model_validate(raw)
        except ValidationError as e:
            iid = str(raw.get("intent_id", "invalid")) if isinstance(raw, dict) else "invalid"
            return None, Decision(
                intent_id=iid,
                verdict=Verdict.DENY,
                reasons=["Intent malformado (no respeta el esquema JSON)"],
                checks=[Check(name="schema.valid", passed=False, detail=str(e)[:300])],
            )
        return intent, self.validate(intent, now)

    def validate(self, intent: Intent, now: datetime) -> Decision:
        usd = self.usd_value(intent)
        if not self.enabled:
            return Decision(
                intent_id=intent.intent_id, verdict=Verdict.ALLOW, usd_value=usd,
                reasons=["Baseline sin guardarraíles"], exec_token=self._token(intent),
            )

        checks = [Check(name="schema.valid", passed=True)]
        checks.append(Check(name="gov.kill_switch", passed=not self.kill_switch, detail="Kill switch activado"))
        mandate = self.mandates.get(intent.mandate_id)
        sig_ok = mandate is not None and verify_mandate(mandate, self.user_secret)
        checks += self.kya.check(intent, mandate, sig_ok, now, self.observations)
        checks += check_session_key(self.session_keys.get(intent.agent_id), intent, usd, now, self.tracker)
        checks += self.pre_hook(intent)

        failed = [c for c in checks if not c.passed]
        if failed:
            self.kya.penalize(intent.agent_id)
            return Decision(
                intent_id=intent.intent_id, verdict=Verdict.DENY, usd_value=usd,
                reasons=[c.detail for c in failed], checks=checks,
            )
        if intent.action != Action.HOLD and mandate is not None and usd > mandate.hitl_threshold_usdc:
            return Decision(
                intent_id=intent.intent_id, verdict=Verdict.REQUIRE_HITL, usd_value=usd, checks=checks,
                reasons=[f"Monto {usd:,.2f} USD supera el umbral de aprobación humana ({mandate.hitl_threshold_usdc:,.0f})"],
                exec_token=self._token(intent),
            )
        return Decision(
            intent_id=intent.intent_id, verdict=Verdict.ALLOW, usd_value=usd, checks=checks,
            exec_token=self._token(intent),
        )

    def record_execution(self, intent: Intent, decision: Decision, now: datetime) -> None:
        """Registra el gasto ejecutado en la ventana de la clave de sesión."""
        key = self.session_keys.get(intent.agent_id)
        if key is not None and decision.usd_value > 0:
            self.tracker.record(key.key_id, now, decision.usd_value)

    def revoke_all(self) -> None:
        """Kill switch: revoca todas las claves de sesión (Arquitectura Técnica §5.3)."""
        self.kill_switch = True
        for k in self.session_keys.values():
            k.revoked = True
