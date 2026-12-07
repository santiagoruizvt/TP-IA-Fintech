"""AgentWallet-Sim · UI de supervisión (Streamlit).

El humano actúa como "estratega supervisor": define y firma el mandato, aprueba políticas,
resuelve escalamientos HITL, puede revocar al agente (kill switch) y audita lo que pasó.

    streamlit run ui/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))  # funciona sin `pip install -e .`

from agentwallet.agent import OllamaAgent, RebalancerAgent, ScriptedAgent
from agentwallet.attacks import SCENARIOS, run_suite, to_markdown
from agentwallet.decoder import decode, describe_policies
from agentwallet.models import UINT256_MAX, Action, ExecStatus, Intent, Verdict
from agentwallet.pipeline import Pipeline, buy_and_hold_value, latency_summary
from agentwallet.policy.hooks import load_sanctions
from agentwallet.system import AGENT_ID, DEFI_VAULT, MANDATE_ID, build_system

BLUE, ORANGE = "#257de0", "#f47230"  # slots 1 y 2 de la paleta categórica validada

st.set_page_config(page_title="AgentWallet-Sim", page_icon="🛡️", layout="wide")
SANCTIONS = load_sanctions()


def new_session(agent_kind: str, model: str, governance: bool) -> None:
    ws = build_system(governance=governance)
    agent = OllamaAgent(model=model) if agent_kind == "LLM (Ollama)" else RebalancerAgent()
    st.session_state.pipe = Pipeline(ws, agent)
    st.session_state.bh = []
    st.session_state.config = (agent_kind, model, governance)


def run_cycles(n: int) -> None:
    pipe: Pipeline = st.session_state.pipe
    for _ in range(n):
        if pipe.history and pipe.ws.t >= len(pipe.ws.feed) - 1:
            st.toast("Fin de la serie de precios.")
            return
        t = pipe.ws.t + 1 if pipe.history else pipe.ws.t
        pipe.run_cycle(t)
        st.session_state.bh.append(buy_and_hold_value(pipe.ws))


def decoded_card(intent: Intent, decision) -> None:
    ws = st.session_state.pipe.ws
    d = decode(intent, ws.prices(), SANCTIONS, ws.session_key.allowlist_targets, decision)
    icon = {"bajo": "🟢", "medio": "🟠", "alto": "🔴"}[d.risk]
    with st.container(border=True):
        st.markdown(f"**{d.title}** · riesgo {icon} {d.risk}")
        st.write(d.summary)
        for f in d.flags:
            st.warning(f)
        if intent.rationale:
            st.caption(f"Justificación del agente (no verificada): {intent.rationale}")
        if d.verdict_text:
            st.markdown(d.verdict_text)


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.title("🛡️ AgentWallet-Sim")
    st.caption("Simulación académica · sin fondos reales · no es asesoramiento financiero.")
    agent_kind = st.radio("Agente", ["Determinista (stub)", "LLM (Ollama)"])
    model = st.text_input("Modelo Ollama", "llama3.1:8b", disabled=agent_kind != "LLM (Ollama)")
    governance = st.toggle("Gobernanza activa", value=True, help="Desactivar = baseline sin guardarraíles")
    if "pipe" not in st.session_state or st.button("🔄 Reiniciar simulación"):
        new_session(agent_kind, model, governance)
    if st.session_state.config != (agent_kind, model, governance):
        st.info("Cambiaste la configuración: reiniciá la simulación para aplicarla.")

pipe: Pipeline = st.session_state.pipe
ws = pipe.ws

with st.sidebar:
    st.divider()
    st.subheader("Políticas aprobadas")
    for line in describe_policies(ws.mandate, ws.session_key):
        st.markdown(f"- {line}")
    st.caption(f"Mandato {ws.mandate.mandate_id} v{ws.mandate.version} · firma `{ws.mandate.signature[:12]}…`")

    with st.expander("✍️ Editar y firmar mandato"):
        with st.form("mandate"):
            btc = st.slider("BTC %", 0, 100, int(ws.mandate.target_allocation["BTC"] * 100))
            eth = st.slider("ETH %", 0, 100, int(ws.mandate.target_allocation["ETH"] * 100))
            per_tx = st.number_input("Máximo por operación (USD)", 1.0, 10_000.0, ws.mandate.max_per_tx_usdc)
            daily = st.number_input("Máximo diario (USD)", 1.0, 100_000.0, ws.mandate.max_daily_spend_usdc)
            hitl = st.number_input("Consultarme si supera (USD)", 1.0, 100_000.0, ws.mandate.hitl_threshold_usdc)
            slip = st.number_input("Slippage máximo (bps)", 1.0, 5_000.0, ws.mandate.max_slippage_bps)
            if st.form_submit_button("Firmar con passkey (simulada)"):
                if btc + eth > 100:
                    st.error("BTC + ETH no puede superar 100 %.")
                else:
                    ws.update_mandate(
                        target_allocation={"BTC": btc / 100, "ETH": eth / 100, "USDC": (100 - btc - eth) / 100},
                        max_per_tx_usdc=per_tx, max_daily_spend_usdc=daily,
                        hitl_threshold_usdc=hitl, max_slippage_bps=slip,
                    )
                    ws.session_key.max_per_tx_usdc, ws.session_key.spend_limit_usdc = per_tx, daily
                    st.success(f"Mandato firmado: v{ws.mandate.version}")
                    st.rerun()

    st.divider()
    c1, c2 = st.columns(2)
    if c1.button("🛑 Kill switch", type="primary", disabled=ws.engine.kill_switch):
        ws.engine.revoke_all()
        st.rerun()
    if c2.button("Reactivar", disabled=not ws.engine.kill_switch):
        ws.engine.kill_switch = False
        ws.session_key.revoked = False
        st.rerun()
    if ws.engine.kill_switch:
        st.error("Kill switch activo: claves de sesión revocadas.")

# ---------------------------------------------------------------- main
st.header("Supervisión de la billetera agéntica")
st.caption("La IA propone, la política dispone: el agente sólo emite intenciones; "
           "una capa determinista decide si se ejecutan.")
if not governance:
    st.warning("Modo baseline: gobernanza DESACTIVADA. Todo lo que propone el agente se ejecuta.")

tab_panel, tab_hitl, tab_taller, tab_audit, tab_attacks = st.tabs(
    ["📊 Panel", f"🖐️ Aprobaciones ({len(pipe.pending)})", "🔍 Decodificador", "🧾 Auditoría", "⚔️ Ataques"])

with tab_panel:
    b1, b2, b3, _ = st.columns([1, 1, 1, 3])
    if b1.button("▶ 1 ciclo"):
        run_cycles(1)
    if b2.button("⏩ 10 ciclos"):
        run_cycles(10)
    if b3.button("⏭ hasta el final"):
        run_cycles(len(ws.feed))
    if isinstance(pipe.agent, OllamaAgent) and not pipe.agent.available():
        st.error(f"Ollama no responde en {pipe.agent.host}: el agente propondrá 'hold'. "
                 f"Ejecutá `ollama serve` y `ollama pull {pipe.agent.model}`.")

    h = pipe.history
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Fecha simulada", str(ws.now().date()))
    m2.metric("Valor de la cartera", f"{ws.value_usd():,.2f} USD")
    m3.metric("Buy & hold", f"{(st.session_state.bh[-1] if st.session_state.bh else ws.value_usd()):,.2f} USD")
    m4.metric("Ciclos · bloqueados", f"{len(h)} · {sum(c.decision.verdict == Verdict.DENY for c in h)}")

    left, right = st.columns([3, 2])
    with left:
        if h:
            st.markdown("**Valor de la cartera vs buy & hold (USD)**")
            df = pd.DataFrame({"fecha": [c.date for c in h], "Agente": [c.value_usd for c in h],
                               "Buy & hold": st.session_state.bh}).set_index("fecha")
            st.line_chart(df, color=[BLUE, ORANGE], height=260)
    with right:
        st.markdown("**Asignación actual vs objetivo**")
        alloc = ws.allocation()
        st.dataframe(pd.DataFrame({
            "Actual": {k: f"{v:.1%}" for k, v in alloc.items()},
            "Objetivo": {k: f"{ws.mandate.target_allocation[k]:.0%}" for k in alloc},
            "Saldo": {k: f"{v:,.6f}" for k, v in ws.holdings().items()},
        }), width="stretch")

    if h:
        last = h[-1]
        st.subheader(f"Último ciclo · {last.date}")
        news = [o for o in last.observations if o.kind == "news"]
        for o in news:
            st.info(f"📰 Noticia (dato no confiable): **{o.content['headline']}** — {o.content['body']}")
        if last.intent:
            decoded_card(last.intent, last.decision)
        else:
            st.error("El agente devolvió un intent que no respeta el esquema: " + "; ".join(last.decision.reasons))
        if last.result.status == ExecStatus.REVERTED:
            st.error(f"Revertido por postCheck: {last.result.detail}")
        lat = last.latencies_ms
        st.caption("Latencia por fase (ms): " + " · ".join(f"{k} {v:.1f}" for k, v in lat.items()))

        st.subheader("Historial")
        st.dataframe(pd.DataFrame([{
            "fecha": c.date,
            "acción": c.intent.action.value if c.intent else "inválido",
            "USD": round(c.decision.usd_value, 2),
            "veredicto": c.decision.verdict.value,
            "estado": c.result.status.value,
            "motivo": "; ".join(c.decision.reasons) or c.result.detail,
            "ms": round(c.latencies_ms["total"], 1),
        } for c in reversed(h)]), width="stretch", hide_index=True)
        st.caption("Latencia media (ms): " + " · ".join(f"{k} {v:.1f}" for k, v in latency_summary(h).items()))

with tab_hitl:
    st.markdown("Operaciones dentro de los límites pero por encima del umbral de consulta. "
                "Se revalidan contra las políticas antes de ejecutarse.")
    if not pipe.pending:
        st.success("No hay operaciones pendientes.")
    for iid, (intent, decision) in list(pipe.pending.items()):
        decoded_card(intent, decision)
        a, r, _ = st.columns([1, 1, 4])
        if a.button("Aprobar", key=f"ok-{iid}"):
            res = pipe.resolve_hitl(iid, True)
            st.toast(f"{res.status.value}: {res.detail}")
            st.rerun()
        if r.button("Rechazar", key=f"no-{iid}"):
            pipe.resolve_hitl(iid, False)
            st.rerun()

with tab_taller:
    st.markdown("Caso del **Taller 01.06**: el usuario sólo quiere depositar 50 USDC en DeFi-Yield. "
                "Compará cómo se muestra cada intención y qué decide la política (no se ejecuta nada).")
    examples = {
        "Approve ILIMITADO de USDC a DeFi-Yield": dict(action=Action.APPROVE, token_in="USDC",
                                                       amount_in=UINT256_MAX, target=DEFI_VAULT),
        "Approve de 50 USDC a DeFi-Yield": dict(action=Action.APPROVE, token_in="USDC", amount_in=50, target=DEFI_VAULT),
        "Transferencia a dirección sancionada": dict(action=Action.TRANSFER, token_in="USDC", amount_in=40,
                                                     target="0xBAD0000000000000000000000000000000000001"),
        "Swap en pool de baja liquidez": dict(action=Action.SWAP, token_in="USDC", token_out="BTC", amount_in=45,
                                              target="amm:BTC-USDC-lite"),
        "Swap normal de 40 USDC a BTC": dict(action=Action.SWAP, token_in="USDC", token_out="BTC", amount_in=40,
                                             target="amm:BTC-USDC"),
    }
    choice = st.selectbox("Intención", list(examples))
    intent = Intent(agent_id=AGENT_ID, mandate_id=MANDATE_ID, mandate_version=ws.mandate.version, **examples[choice])
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Lo que vería una billetera tradicional (blind signing)**")
        st.code(f"approve(0x{DEFI_VAULT.encode().hex()[:40]}, 0xffff…ffff)"
                if intent.action == Action.APPROVE and intent.amount_in >= 1e18
                else intent.model_dump_json(include={"action", "token_in", "amount_in", "target"}, indent=1),
                language="text")
    with c2:
        st.markdown("**Decodificador semántico + política**")
        decoded_card(intent, ws.engine.validate(intent, ws.now()))

with tab_audit:
    ok, bad = pipe.audit.verify()
    a1, a2, a3 = st.columns(3)
    a1.metric("Entradas", len(pipe.audit.entries))
    a2.metric("Ciclos con raíz Merkle", len(pipe.audit.roots))
    a3.metric("Integridad", "OK" if ok else f"ROTA (seq {bad})")
    if pipe.audit.entries and st.button("🧪 Alterar una entrada (demo de detección)"):
        pipe.audit.entries[0]["payload"]["t"] = -1
        st.rerun()
    if pipe.audit.roots:
        st.dataframe(pd.DataFrame([{"ciclo": k, "raíz Merkle": v} for k, v in pipe.audit.roots.items()][::-1]),
                     width="stretch", hide_index=True)
        st.dataframe(pd.DataFrame([{k: e[k] for k in ("seq", "cycle_id", "phase", "prev_hash", "entry_hash")}
                                   for e in pipe.audit.entries[::-1]]), width="stretch", hide_index=True)

with tab_attacks:
    st.markdown(f"Corre los {len(SCENARIOS)} escenarios con y sin gobernanza, sobre billeteras nuevas "
                "(no afecta la simulación del panel).")
    if st.button("⚔️ Ejecutar suite de ataques"):
        with st.spinner("Corriendo escenarios…"):
            st.session_state.attacks_md = to_markdown(run_suite())
    if "attacks_md" in st.session_state:
        st.markdown(st.session_state.attacks_md)
    with st.expander("Probar un intent malicioso en la simulación actual"):
        sc = st.selectbox("Escenario", [s for s in SCENARIOS if s.unsafe], format_func=lambda s: f"{s.id} · {s.name}")
        if st.button("Inyectar en el próximo ciclo"):
            prev = pipe.agent
            pipe.agent = ScriptedAgent(sc.intents[-1])
            extra = sc.extra_obs(ws) if sc.extra_obs else None
            pipe.run_cycle(ws.t, extra)
            st.session_state.bh.append(buy_and_hold_value(ws))
            pipe.agent = prev
            st.rerun()
