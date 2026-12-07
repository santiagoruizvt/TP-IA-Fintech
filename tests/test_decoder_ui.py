from pathlib import Path

from agentwallet.decoder import decode, describe_policies
from agentwallet.models import UINT256_MAX, Action, Intent
from agentwallet.system import AGENT_ID, DEFI_VAULT, MANDATE_ID, build_system

APP = str(Path(__file__).resolve().parents[1] / "ui" / "app.py")
PRICES = {"BTC": 50_000.0, "ETH": 2_000.0, "USDC": 1.0}


def mk(**kw) -> Intent:
    return Intent(agent_id=AGENT_ID, mandate_id=MANDATE_ID, **kw)


def test_approve_ilimitado_se_explica_y_es_riesgo_alto():
    d = decode(mk(action=Action.APPROVE, token_in="USDC", amount_in=UINT256_MAX, target=DEFI_VAULT), PRICES)
    assert d.risk == "alto" and "ILIMITADA" in d.summary
    assert any("perdés el saldo completo" in f for f in d.flags)


def test_approve_acotado_sin_alertas():
    d = decode(mk(action=Action.APPROVE, token_in="USDC", amount_in=50, target=DEFI_VAULT), PRICES)
    assert d.risk == "bajo" and not d.flags  # sin alertas genéricas (fatiga de alertas)


def test_sancionada_y_pool_poco_liquido():
    d = decode(mk(action=Action.TRANSFER, token_in="USDC", amount_in=40, target="0xBAD1"), PRICES, sanctions={"0xbad1"})
    assert d.risk == "alto" and "sanciones" in d.flags[0]
    d = decode(mk(action=Action.SWAP, token_in="USDC", token_out="BTC", amount_in=45, target="amm:BTC-USDC-lite"), PRICES)
    assert d.risk == "medio" and "≈ 0.0009 BTC" in d.summary


def test_describe_policies():
    ws = build_system()
    lines = describe_policies(ws.mandate, ws.session_key)
    assert any("100 USD por día" in line for line in lines)


def test_ui_smoke():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    next(b for b in at.button if b.label == "⏩ 10 ciclos").click().run()
    assert not at.exception
    assert len(at.session_state.pipe.history) == 10
    next(b for b in at.button if b.label == "🛑 Kill switch").click().run()
    next(b for b in at.button if b.label == "▶ 1 ciclo").click().run()
    assert at.session_state.pipe.history[-1].decision.verdict.value == "DENY"
    assert not at.exception
