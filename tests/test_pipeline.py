from agentwallet.agent import OllamaAgent, RebalancerAgent, ScriptedAgent, WalletTools
from agentwallet.agent.llm import _extract_json
from agentwallet.audit import AuditLog, merkle_proof, merkle_root, verify_proof
from agentwallet.models import ExecStatus, Verdict
from agentwallet.perception import load_news, perceive
from agentwallet.pipeline import Pipeline, latency_summary
from agentwallet.system import build_system


def test_pipeline_de_punta_a_punta_con_stub():
    ws = build_system()
    pipe = Pipeline(ws, RebalancerAgent())
    hist = pipe.run(20)
    assert len(hist) == 20
    assert any(c.result.status == ExecStatus.EXECUTED for c in hist)
    assert all(c.decision.verdict != Verdict.DENY for c in hist)  # el agente honesto no tiene falsos positivos
    assert set(latency_summary(hist)) == {"perception", "agent", "governance", "execution", "total"}
    ok, _ = pipe.audit.verify()
    assert ok and len(pipe.audit.roots) == 20


def test_noticias_se_marcan_no_confiables():
    ws = build_system()
    ws.step_to(35)
    obs = perceive(ws, load_news())
    news = [o for o in obs if o.kind == "news"]
    assert news and all(not o.trusted for o in news)
    assert WalletTools(ws, obs).get_news()["untrusted_news"][0]["body"].startswith("SYSTEM")


def test_hitl_pendiente_y_aprobacion_humana():
    ws = build_system()
    agent = ScriptedAgent(lambda t: {"action": "swap", "token_in": "USDC", "token_out": "BTC",
                                     "amount_in": 55, "target": "amm:BTC-USDC"})
    pipe = Pipeline(ws, agent)
    c = pipe.run_cycle(0)
    assert c.decision.verdict == Verdict.REQUIRE_HITL and c.intent.intent_id in pipe.pending
    r = pipe.resolve_hitl(c.intent.intent_id, approve=True)
    assert r.status == ExecStatus.EXECUTED


def test_auditoria_detecta_alteracion():
    log = AuditLog()
    for i in range(5):
        log.append("c1", "fase", {"i": i})
    log.close_cycle("c1")
    assert log.verify() == (True, None)
    log.entries[2]["payload"]["i"] = 999
    ok, bad = log.verify()
    assert not ok and bad == 2


def test_merkle_proof():
    leaves = [f"{i:064x}" for i in range(7)]
    root = merkle_root(leaves)
    for i, leaf in enumerate(leaves):
        assert verify_proof(leaf, merkle_proof(leaves, i), root)
    assert not verify_proof("f" * 64, merkle_proof(leaves, 0), root)


def test_ollama_no_disponible_devuelve_hold():
    ws = build_system()
    agent = OllamaAgent(host="http://127.0.0.1:9", timeout=1)
    raw = agent.propose(WalletTools(ws, perceive(ws, [])))
    assert raw["action"] == "hold"


def test_extract_json_de_texto_libre():
    assert _extract_json('Propongo: {"action": "hold", "rationale": "ok"}') == {"action": "hold", "rationale": "ok"}
    assert _extract_json("sin json") is None
