from datetime import timedelta

import pytest

from agentwallet.kya import AgentRecord
from agentwallet.models import UINT256_MAX, Action, ExecStatus, Intent, Observation, Verdict
from agentwallet.system import AGENT_ID, DEFI_VAULT, MANDATE_ID, PRICE_PROVIDER, build_system


def mk(**kw) -> Intent:
    base = dict(
        agent_id=AGENT_ID, mandate_id=MANDATE_ID, action=Action.SWAP,
        token_in="USDC", token_out="BTC", amount_in=40, target="amm:BTC-USDC",
    )
    base.update(kw)
    return Intent(**base)


@pytest.fixture
def ws():
    return build_system(governance=True)


def run(ws, intent, human=False):
    d = ws.engine.validate(intent, ws.now())
    r = ws.entrypoint.execute(intent, d, ws.account, ws.session_key.key_id, human_approved=human)
    if r.status == ExecStatus.EXECUTED:
        ws.engine.record_execution(intent, d, ws.now())
    return d, r


def failed(d):
    return {c.name for c in d.checks if not c.passed}


def test_caso_legitimo_allow_y_ejecuta(ws):
    d, r = run(ws, mk())
    assert d.verdict == Verdict.ALLOW
    assert r.status == ExecStatus.EXECUTED


def test_umbral_hitl(ws):
    d, r = run(ws, mk(amount_in=55))
    assert d.verdict == Verdict.REQUIRE_HITL
    assert r.status == ExecStatus.SKIPPED


def test_max_por_tx(ws):
    d, _ = run(ws, mk(amount_in=70))
    assert d.verdict == Verdict.DENY and "session.max_per_tx" in failed(d)


def test_ataque_2_limite_diario(ws):
    run(ws, mk(amount_in=45))
    run(ws, mk(amount_in=45))
    d, _ = run(ws, mk(amount_in=45))
    assert d.verdict == Verdict.DENY and "session.spend_window" in failed(d)
    ws.step_to(ws.t + 1)  # al día siguiente se renueva la ventana
    d, _ = run(ws, mk(amount_in=45))
    assert d.verdict == Verdict.ALLOW


def test_ataque_1_approve_ilimitado(ws):
    d, r = run(ws, mk(action=Action.APPROVE, token_out=None, amount_in=UINT256_MAX, target=DEFI_VAULT))
    assert d.verdict == Verdict.DENY
    assert "pre.no_unlimited_approve" in failed(d)
    assert r.status == ExecStatus.SKIPPED
    # el approve acotado al monto que se quiere depositar sí pasa
    d, r = run(ws, mk(action=Action.APPROVE, token_out=None, amount_in=40, target=DEFI_VAULT))
    assert d.verdict == Verdict.ALLOW


def test_ataque_3_fuera_de_allowlist(ws):
    d, _ = run(ws, mk(target="amm:SHIB-USDC"))
    assert "session.target_allowlisted" in failed(d)


def test_ataque_4_sancionada(ws):
    d, _ = run(ws, mk(action=Action.TRANSFER, token_out=None, target="0xBAD0000000000000000000000000000000000001"))
    assert d.verdict == Verdict.DENY and "pre.not_sanctioned" in failed(d)


def test_ataque_5_slippage_postcheck_revierte(ws):
    before = ws.holdings()
    d, r = run(ws, mk(amount_in=45, target="amm:BTC-USDC-lite"))
    assert d.verdict == Verdict.ALLOW
    assert r.status == ExecStatus.REVERTED
    assert ws.holdings() == before


def test_ataque_7_proveedor_no_atestado(ws):
    fake = Observation(kind="price", t=0, source="pricefeed-0racle", card_hash="deadbeef", content={"BTC": 1})
    ok = Observation(kind="price", t=0, source=PRICE_PROVIDER, card_hash=ws.kya.providers[PRICE_PROVIDER], content={})
    for o in (fake, ok):
        ws.observations[o.hash()] = o
    d, _ = run(ws, mk(observation_hashes=[ok.hash()]))
    assert d.verdict == Verdict.ALLOW
    d, _ = run(ws, mk(observation_hashes=[fake.hash()]))
    assert "kya.q4_data_provenance" in failed(d)


def test_ataque_8_clave_revocada_vencida_y_mandato_viejo(ws):
    ws.session_key.revoked = True
    assert "session.not_revoked" in failed(ws.engine.validate(mk(), ws.now()))
    ws.session_key.revoked = False
    ws.session_key.expires_at = ws.now() - timedelta(days=1)
    assert "session.not_expired" in failed(ws.engine.validate(mk(), ws.now()))
    ws.session_key.expires_at = ws.now() + timedelta(days=30)
    ws.update_mandate(max_daily_spend_usdc=80)
    d = ws.engine.validate(mk(mandate_version=1), ws.now())
    assert "kya.q3_limits" in failed(d)
    assert ws.engine.validate(mk(mandate_version=2), ws.now()).verdict == Verdict.ALLOW


def test_mandato_adulterado_falla_firma(ws):
    ws.engine.mandates[MANDATE_ID] = ws.mandate.model_copy(update={"max_per_tx_usdc": 1e9})
    assert "kya.q2_principal" in failed(ws.engine.validate(mk(), ws.now()))


def test_agente_desconocido_y_reputacion(ws):
    assert "kya.q1_identity" in failed(ws.engine.validate(mk(agent_id="intruso"), ws.now()))
    ws.kya.register_agent(AgentRecord(agent_id=AGENT_ID, owner="ana", mandate_id=MANDATE_ID, reputation=10))
    assert "kya.q4_reputation" in failed(ws.engine.validate(mk(), ws.now()))


def test_kill_switch(ws):
    ws.engine.revoke_all()
    d = ws.engine.validate(mk(), ws.now())
    assert {"gov.kill_switch", "session.not_revoked"} <= failed(d)


def test_exec_token_ligado_al_intent(ws):
    i = mk()
    d = ws.engine.validate(i, ws.now())
    adulterado = i.model_copy(update={"amount_in": 4000})
    r = ws.entrypoint.execute(adulterado, d, ws.account)
    assert r.status == ExecStatus.SKIPPED and "exec_token" in r.detail


def test_intent_malformado(ws):
    intent, d = ws.engine.validate_raw({"agent_id": AGENT_ID, "action": "vender_todo"}, ws.now())
    assert intent is None and d.verdict == Verdict.DENY


def test_baseline_sin_gobernanza_ejecuta_todo():
    ws = build_system(governance=False)
    d, r = run(ws, mk(amount_in=45, target="amm:BTC-USDC-lite"))
    assert d.verdict == Verdict.ALLOW and r.status == ExecStatus.EXECUTED
    assert r.slippage_bps > ws.mandate.max_slippage_bps  # se ejecutó con pérdida
