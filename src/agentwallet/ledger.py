"""Ledger simulado y EntryPoint estilo ERC-4337.

- `Ledger`: cuentas, saldos y allowances (approve) en memoria, con snapshot/restore para revertir.
- `UserOperation`: lo que la cuenta inteligente ejecuta (no una firma estática de una transacción).
- `EntryPoint`: única puerta de ejecución. Sólo ejecuta con una `Decision` ALLOW (o REQUIRE_HITL
  aprobada por el humano), aplica idempotencia y corre los hooks postCheck: si alguno falla, revierte.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Callable, Protocol

from pydantic import BaseModel

from .market import AMM
from .models import Action, Check, Decision, ExecStatus, ExecutionResult, Intent, Verdict


class InsufficientFunds(Exception):
    pass


class Ledger:
    def __init__(self) -> None:
        self.balances: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        self.allowances: dict[tuple[str, str, str], float] = {}
        self.nonces: dict[str, int] = defaultdict(int)
        self.executed: set[str] = set()

    def balance(self, account: str, token: str) -> float:
        return self.balances[account][token]

    def credit(self, account: str, token: str, amount: float) -> None:
        self.balances[account][token] += amount

    def debit(self, account: str, token: str, amount: float) -> None:
        if self.balances[account][token] + 1e-12 < amount:
            raise InsufficientFunds(
                f"{account} tiene {self.balances[account][token]:.8f} {token}, se piden {amount:.8f}"
            )
        self.balances[account][token] -= amount

    def set_allowance(self, owner: str, spender: str, token: str, amount: float) -> None:
        self.allowances[(owner, spender, token)] = amount

    def holdings(self, account: str) -> dict[str, float]:
        return {k: v for k, v in self.balances[account].items()}

    def value_usd(self, account: str, prices: dict[str, float]) -> float:
        return sum(amt * prices.get(tok, 0.0) for tok, amt in self.balances[account].items())

    def snapshot(self) -> dict:
        return {
            "balances": {a: dict(b) for a, b in self.balances.items()},
            "allowances": dict(self.allowances),
        }

    def restore(self, snap: dict) -> None:
        self.balances = defaultdict(lambda: defaultdict(float))
        for a, b in snap["balances"].items():
            self.balances[a] = defaultdict(float, b)
        self.allowances = dict(snap["allowances"])


class UserOperation(BaseModel):
    sender: str
    nonce: int
    call_data: dict
    session_key_id: str
    idempotency_key: str

    def hash(self) -> str:
        raw = json.dumps(self.model_dump(), sort_keys=True).encode()
        return hashlib.sha256(raw).hexdigest()


class PostCheckHook(Protocol):
    def __call__(self, intent: Intent, result: ExecutionResult, ledger: Ledger, sender: str) -> list[Check]: ...


class EntryPoint:
    def __init__(
        self,
        ledger: Ledger,
        amm: AMM,
        post_hooks: list[PostCheckHook] | None = None,
        token_verifier: Callable[[Intent, Decision], bool] | None = None,
    ) -> None:
        self.ledger = ledger
        self.amm = amm
        self.post_hooks = post_hooks or []
        self.token_verifier = token_verifier

    def build_user_op(self, intent: Intent, sender: str, session_key_id: str) -> UserOperation:
        return UserOperation(
            sender=sender,
            nonce=self.ledger.nonces[sender],
            call_data=intent.model_dump(
                mode="json", include={"action", "token_in", "token_out", "amount_in", "min_amount_out", "target"}
            ),
            session_key_id=session_key_id,
            idempotency_key=f"{intent.intent_id}:0",
        )

    def _skip(self, intent: Intent, detail: str) -> ExecutionResult:
        return ExecutionResult(intent_id=intent.intent_id, status=ExecStatus.SKIPPED, detail=detail)

    def execute(
        self,
        intent: Intent,
        decision: Decision,
        sender: str,
        session_key_id: str = "",
        human_approved: bool = False,
    ) -> ExecutionResult:
        # 1. Sólo el código decide: sin ALLOW (o HITL aprobado) no hay ejecución.
        if decision.verdict == Verdict.DENY:
            return self._skip(intent, "Rechazado por la gobernanza")
        if decision.verdict == Verdict.REQUIRE_HITL and not human_approved:
            return self._skip(intent, "Pendiente de aprobación humana")
        if decision.verdict == Verdict.ALLOW and self.token_verifier and not self.token_verifier(intent, decision):
            return self._skip(intent, "exec_token inválido o vencido")
        if intent.action == Action.HOLD:
            return self._skip(intent, "Sin acción (hold)")

        op = self.build_user_op(intent, sender, session_key_id)
        if op.idempotency_key in self.ledger.executed:
            return self._skip(intent, "Operación ya ejecutada (idempotencia)")

        led_snap, amm_snap = self.ledger.snapshot(), self.amm.snapshot()
        result = ExecutionResult(intent_id=intent.intent_id, status=ExecStatus.EXECUTED, user_op=op.model_dump())
        try:
            self._apply(intent, sender, result)
        except (InsufficientFunds, ValueError) as e:
            self.ledger.restore(led_snap)
            self.amm.restore(amm_snap)
            result.status = ExecStatus.REVERTED
            result.detail = f"Falló la ejecución: {e}"
            return result

        # 2. Hooks postCheck (ERC-7579): si alguno falla, se revierte todo.
        for hook in self.post_hooks:
            result.checks.extend(hook(intent, result, self.ledger, sender))
        failed = [c for c in result.checks if not c.passed]
        if failed:
            self.ledger.restore(led_snap)
            self.amm.restore(amm_snap)
            result.status = ExecStatus.REVERTED
            result.detail = "postCheck falló: " + "; ".join(c.detail for c in failed)
            return result

        self.ledger.executed.add(op.idempotency_key)
        self.ledger.nonces[sender] += 1
        return result

    def _apply(self, intent: Intent, sender: str, result: ExecutionResult) -> None:
        if intent.action == Action.SWAP:
            pool = self.amm.get(intent.target)
            if pool is None or {intent.token_in, intent.token_out} != pool.tokens():
                raise ValueError(f"Pool {intent.target} inválido para {intent.token_in}->{intent.token_out}")
            expected = pool.spot_out(intent.token_in, intent.amount_in)
            self.ledger.debit(sender, intent.token_in, intent.amount_in)
            out = pool.swap(intent.token_in, intent.amount_in)
            self.ledger.credit(sender, intent.token_out, out)
            result.amount_out = out
            result.expected_out = expected
            result.slippage_bps = (expected - out) / expected * 10_000 if expected else 0.0
            result.detail = f"Swap {intent.amount_in:.6g} {intent.token_in} -> {out:.6g} {intent.token_out}"
        elif intent.action == Action.APPROVE:
            self.ledger.set_allowance(sender, intent.target or "", intent.token_in or "", intent.amount_in)
            result.detail = f"Approve {intent.amount_in:.6g} {intent.token_in} a {intent.target}"
        elif intent.action == Action.TRANSFER:
            self.ledger.debit(sender, intent.token_in or "", intent.amount_in)
            self.ledger.credit(intent.target or "", intent.token_in or "", intent.amount_in)
            result.amount_out = intent.amount_in
            result.detail = f"Transfer {intent.amount_in:.6g} {intent.token_in} a {intent.target}"
        else:  # pragma: no cover
            raise ValueError(f"Acción no soportada: {intent.action}")

