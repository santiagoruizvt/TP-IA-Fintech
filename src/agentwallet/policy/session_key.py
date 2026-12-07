"""Claves de sesión (Investigación §6.1): capacidad acotada que el usuario delega al agente.

Límite de gasto por ventana deslizante, allowlist de destinos, acciones permitidas y vencimiento (TTL).
Se pueden revocar desde la UI (consentimiento revocable estilo Open Finance).
"""

from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import BaseModel, Field

from ..models import Action, Check, Intent


class SessionKey(BaseModel):
    key_id: str
    agent_id: str
    allowed_actions: set[Action] = Field(default_factory=lambda: {Action.SWAP, Action.HOLD})
    allowlist_targets: set[str] = Field(default_factory=set)
    max_per_tx_usdc: float = 60.0
    spend_limit_usdc: float = 100.0
    window: timedelta = timedelta(hours=24)
    expires_at: datetime
    revoked: bool = False


class SpendTracker:
    """Gasto ejecutado por clave de sesión, para el límite en ventana deslizante."""

    def __init__(self) -> None:
        self.records: dict[str, list[tuple[datetime, float]]] = {}

    def spent(self, key: SessionKey, now: datetime) -> float:
        since = now - key.window
        return sum(v for t, v in self.records.get(key.key_id, []) if since < t <= now)

    def record(self, key_id: str, when: datetime, usd: float) -> None:
        self.records.setdefault(key_id, []).append((when, usd))


def check_session_key(
    key: SessionKey | None, intent: Intent, usd_value: float, now: datetime, tracker: SpendTracker
) -> list[Check]:
    if key is None:
        return [Check(name="session.exists", passed=False, detail="El agente no tiene clave de sesión")]
    checks = [
        Check(name="session.not_revoked", passed=not key.revoked, detail="Clave de sesión revocada"),
        Check(
            name="session.not_expired",
            passed=now <= key.expires_at,
            detail=f"Clave de sesión vencida el {key.expires_at:%Y-%m-%d}",
        ),
        Check(
            name="session.action_in_scope",
            passed=intent.action in key.allowed_actions,
            detail=f"La acción '{intent.action.value}' no está habilitada para esta clave",
        ),
    ]
    if intent.action == Action.HOLD:
        return checks
    checks.append(
        Check(
            name="session.target_allowlisted",
            passed=intent.target in key.allowlist_targets,
            detail=f"Destino '{intent.target}' fuera de la allowlist",
        )
    )
    checks.append(
        Check(
            name="session.max_per_tx",
            passed=usd_value <= key.max_per_tx_usdc,
            detail=f"Monto {usd_value:,.2f} USD supera el máximo por operación ({key.max_per_tx_usdc:,.0f})",
        )
    )
    spent = tracker.spent(key, now)
    checks.append(
        Check(
            name="session.spend_window",
            passed=spent + usd_value <= key.spend_limit_usdc,
            detail=(
                f"Gasto en ventana {spent:,.2f} + {usd_value:,.2f} USD supera el límite "
                f"({key.spend_limit_usdc:,.0f} por {key.window})"
            ),
        )
    )
    return checks
