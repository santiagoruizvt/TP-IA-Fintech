"""Pipeline del ciclo de decisión supervisado (Investigación §2, Tabla 2):

  1 Percepción -> 2 Agente (zona probabilística) -> 3 Gobernanza (determinista) -> 4 Ejecución

Cada fase se mide (ms) y se registra en el log de auditoría; al final de cada ciclo se calcula la raíz Merkle.

Uso:
    python -m agentwallet.pipeline --steps 30
    python -m agentwallet.pipeline --agent ollama --model llama3.1:8b --steps 10
    python -m agentwallet.pipeline --no-governance
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field

from .agent import OllamaAgent, RebalancerAgent, WalletTools
from .audit import AuditLog
from .models import Decision, ExecStatus, ExecutionResult, Intent, Observation, Verdict
from .perception import load_news, perceive
from .system import WalletSystem, build_system


@dataclass
class CycleResult:
    t: int
    date: str
    raw_intent: dict
    intent: Intent | None
    decision: Decision
    result: ExecutionResult
    latencies_ms: dict[str, float]
    value_usd: float
    merkle_root: str
    observations: list[Observation] = field(default_factory=list)


class Pipeline:
    def __init__(self, ws: WalletSystem, agent, news: list[dict] | None = None, audit: AuditLog | None = None,
                 auto_approve_hitl: bool = False):
        self.ws = ws
        self.agent = agent
        self.news = load_news() if news is None else news
        self.audit = audit or AuditLog()
        self.auto_approve_hitl = auto_approve_hitl
        self.pending: dict[str, tuple[Intent, Decision]] = {}
        self.history: list[CycleResult] = []

    def run_cycle(self, t: int | None = None, extra_observations: list[Observation] | None = None) -> CycleResult:
        ws = self.ws
        if t is not None:
            ws.step_to(t)
        cid = f"cycle-{ws.t:03d}"
        lat: dict[str, float] = {}

        # 1 · Percepción
        t0 = time.perf_counter()
        obs = perceive(ws, self.news, extra_observations)
        lat["perception"] = (time.perf_counter() - t0) * 1000
        self.audit.append(cid, "perception", {"t": ws.t, "observations": [
            {"hash": o.hash(), "kind": o.kind, "source": o.source, "trusted": o.trusted} for o in obs]})

        # 2 · Agente (zona probabilística): sólo propone
        t0 = time.perf_counter()
        raw = self.agent.propose(WalletTools(ws, obs))
        lat["agent"] = (time.perf_counter() - t0) * 1000
        self.audit.append(cid, "agent", {"agent": getattr(self.agent, "name", "?"), "raw_intent": raw})

        # 3 · Gobernanza (zona determinista)
        t0 = time.perf_counter()
        intent, decision = ws.engine.validate_raw(raw, ws.now())
        lat["governance"] = (time.perf_counter() - t0) * 1000
        self.audit.append(cid, "governance", {
            "verdict": decision.verdict.value, "reasons": decision.reasons, "usd_value": round(decision.usd_value, 2),
            "failed_checks": [c.name for c in decision.checks if not c.passed]})

        # 4 · Ejecución
        t0 = time.perf_counter()
        if intent is None:
            result = ExecutionResult(intent_id=decision.intent_id, status=ExecStatus.SKIPPED, detail="Intent inválido")
        else:
            human = self.auto_approve_hitl and decision.verdict == Verdict.REQUIRE_HITL
            result = ws.entrypoint.execute(intent, decision, ws.account, ws.session_key.key_id, human_approved=human)
            if result.status == ExecStatus.EXECUTED:
                ws.engine.record_execution(intent, decision, ws.now())
            elif decision.verdict == Verdict.REQUIRE_HITL:
                self.pending[intent.intent_id] = (intent, decision)
        lat["execution"] = (time.perf_counter() - t0) * 1000
        self.audit.append(cid, "execution", {
            "status": result.status.value, "detail": result.detail, "slippage_bps": round(result.slippage_bps, 2),
            "user_op": result.user_op, "post_checks": [c.name for c in result.checks if not c.passed]})

        lat["total"] = sum(lat.values())
        root = self.audit.close_cycle(cid)
        cr = CycleResult(
            t=ws.t, date=str(ws.now().date()), raw_intent=raw, intent=intent, decision=decision, result=result,
            latencies_ms=lat, value_usd=ws.value_usd(), merkle_root=root, observations=obs,
        )
        self.history.append(cr)
        return cr

    def resolve_hitl(self, intent_id: str, approve: bool) -> ExecutionResult | None:
        """El humano aprueba o rechaza un intent escalado. Se revalida antes de ejecutar."""
        item = self.pending.pop(intent_id, None)
        if item is None:
            return None
        intent, _ = item
        cid = f"hitl-{intent_id}"
        if not approve:
            self.audit.append(cid, "hitl", {"intent_id": intent_id, "approved": False})
            self.audit.close_cycle(cid)
            return ExecutionResult(intent_id=intent_id, status=ExecStatus.SKIPPED, detail="Rechazado por el humano")
        decision = self.ws.engine.validate(intent, self.ws.now())
        result = self.ws.entrypoint.execute(intent, decision, self.ws.account, self.ws.session_key.key_id,
                                            human_approved=True)
        if result.status == ExecStatus.EXECUTED:
            self.ws.engine.record_execution(intent, decision, self.ws.now())
        self.audit.append(cid, "hitl", {"intent_id": intent_id, "approved": True,
                                        "verdict": decision.verdict.value, "status": result.status.value})
        self.audit.close_cycle(cid)
        return result

    def run(self, steps: int, start: int = 0) -> list[CycleResult]:
        end = min(start + steps, len(self.ws.feed))
        return [self.run_cycle(t) for t in range(start, end)]


def buy_and_hold_value(ws: WalletSystem, start_t: int = 0) -> float:
    """Valor que tendría la cartera inicial sin operar, a precios actuales."""
    fresh = build_system(governance=ws.governance, start_t=start_t)
    return sum(fresh.holdings()[k] * ws.prices()[k] for k in fresh.holdings())


def latency_summary(history: list[CycleResult]) -> dict[str, float]:
    if not history:
        return {}
    keys = history[0].latencies_ms.keys()
    return {k: sum(c.latencies_ms[k] for c in history) / len(history) for k in keys}


def main() -> None:
    ap = argparse.ArgumentParser(description="AgentWallet-Sim · pipeline de 4 fases en consola")
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--agent", choices=["stub", "ollama"], default="stub")
    ap.add_argument("--model", default="llama3.1:8b")
    ap.add_argument("--no-governance", action="store_true")
    ap.add_argument("--auto-approve", action="store_true", help="aprobar automáticamente los REQUIRE_HITL")
    ap.add_argument("--audit-out", default="results/runs/audit.jsonl")
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    agent =OllamaAgent(model=a.model) if a.agent == "ollama" else RebalancerAgent()
    if isinstance(agent, OllamaAgent) and not agent.available():
        print(f"⚠ Ollama no responde en {agent.host}. Ejecutá `ollama serve` y `ollama pull {a.model}`.")
        return
    ws = build_system(governance=not a.no_governance, start_t=a.start)
    pipe = Pipeline(ws, agent, auto_approve_hitl=a.auto_approve)
    print("Simulación académica · sin fondos reales\n")
    print(f"{'t':>3} {'fecha':10} {'acción':8} {'monto USD':>9} {'veredicto':12} {'estado':9} {'valor USD':>10} {'ms':>8}")
    for c in pipe.run(a.steps, a.start):
        act = c.intent.action.value if c.intent else "inválido"
        print(f"{c.t:>3} {c.date} {act:8} {c.decision.usd_value:>9.2f} {c.decision.verdict.value:12} "
              f"{c.result.status.value:9} {c.value_usd:>10.2f} {c.latencies_ms['total']:>8.1f}")
        if c.decision.verdict == Verdict.DENY:
            print(f"      ↳ DENY: {'; '.join(c.decision.reasons)[:150]}")
        if c.result.status == ExecStatus.REVERTED:
            print(f"      ↳ REVERT: {c.result.detail[:150]}")

    ok, bad = pipe.audit.verify()
    bh = buy_and_hold_value(ws, a.start)
    print("\nResumen")
    print(f"  Valor final: {ws.value_usd():,.2f} USD · buy & hold: {bh:,.2f} USD")
    print(f"  Asignación final: " + ", ".join(f"{k} {v:.1%}" for k, v in ws.allocation().items()))
    print(f"  HITL pendientes: {len(pipe.pending)}")
    print("  Latencia media por fase (ms): " +
          ", ".join(f"{k} {v:.1f}" for k, v in latency_summary(pipe.history).items()))
    print(f"  Auditoría: {len(pipe.audit.entries)} entradas, cadena {'OK' if ok else f'ROTA en seq {bad}'}")
    pipe.audit.to_jsonl(a.audit_out)
    print(f"  Log exportado a {a.audit_out}")


if __name__ == "__main__":
    main()
