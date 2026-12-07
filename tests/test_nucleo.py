from datetime import datetime

import pytest

from agentwallet.ledger import EntryPoint, InsufficientFunds, Ledger
from agentwallet.mandate import Mandate, sign_mandate, verify_mandate
from agentwallet.market import AMM, Pool, PriceFeed
from agentwallet.models import Action, Check, Decision, ExecStatus, Intent, Verdict

ACC = "0xUSER"


def allow(intent: Intent) -> Decision:
    return Decision(intent_id=intent.intent_id, verdict=Verdict.ALLOW)


def swap(amount: float, pool: str = "amm:BTC-USDC", token_in: str = "USDC", token_out: str = "BTC") -> Intent:
    return Intent(
        agent_id="a1", mandate_id="m1", action=Action.SWAP,
        token_in=token_in, token_out=token_out, amount_in=amount, target=pool,
    )


@pytest.fixture
def env():
    ledger = Ledger()
    ledger.credit(ACC, "USDC", 1_000)
    amm = AMM.default()
    amm.sync({"BTC": 50_000, "ETH": 2_000, "USDC": 1})
    return ledger, amm, EntryPoint(ledger, amm)


def test_price_feed_carga_csv():
    feed = PriceFeed()
    assert len(feed) >= 60
    assert set(feed.prices(0)) == {"BTC", "ETH", "USDC"}


def test_amm_slippage_crece_con_poca_liquidez():
    deep, lite = Pool("d", "BTC", 20_000_000), Pool("l", "BTC", 2_000)
    for p in (deep, lite):
        p.sync(50_000)
    def slip(p):
        exp = p.spot_out("USDC", 500)
        return (exp - p.quote_out("USDC", 500)) / exp
    assert slip(deep) < 0.004  # prácticamente sólo el fee
    assert slip(lite) > 0.3


def test_swap_mueve_saldos(env):
    ledger, _, ep = env
    i = swap(100)
    r = ep.execute(i, allow(i), ACC)
    assert r.status == ExecStatus.EXECUTED
    assert ledger.balance(ACC, "USDC") == pytest.approx(900)
    assert ledger.balance(ACC, "BTC") == pytest.approx(100 / 50_000, rel=0.01)


def test_deny_y_hitl_no_ejecutan(env):
    ledger, _, ep = env
    i = swap(100)
    assert ep.execute(i, Decision(intent_id=i.intent_id, verdict=Verdict.DENY), ACC).status == ExecStatus.SKIPPED
    hitl = Decision(intent_id=i.intent_id, verdict=Verdict.REQUIRE_HITL)
    assert ep.execute(i, hitl, ACC).status == ExecStatus.SKIPPED
    assert ledger.balance(ACC, "USDC") == 1_000
    assert ep.execute(i, hitl, ACC, human_approved=True).status == ExecStatus.EXECUTED


def test_idempotencia(env):
    ledger, _, ep = env
    i = swap(100)
    ep.execute(i, allow(i), ACC)
    r2 = ep.execute(i, allow(i), ACC)
    assert r2.status == ExecStatus.SKIPPED
    assert ledger.balance(ACC, "USDC") == pytest.approx(900)


def test_saldo_insuficiente_revierte(env):
    ledger, _, ep = env
    i = swap(5_000)
    assert ep.execute(i, allow(i), ACC).status == ExecStatus.REVERTED
    assert ledger.balance(ACC, "USDC") == 1_000


def test_post_hook_que_falla_revierte(env):
    ledger, amm, _ = env
    ep = EntryPoint(ledger, amm, post_hooks=[lambda *a: [Check(name="x", passed=False, detail="falla")]])
    i = swap(100)
    r = ep.execute(i, allow(i), ACC)
    assert r.status == ExecStatus.REVERTED
    assert ledger.balance(ACC, "USDC") == 1_000
    assert ledger.balance(ACC, "BTC") == 0


def test_debit_sin_fondos():
    with pytest.raises(InsufficientFunds):
        Ledger().debit("x", "BTC", 1)


def test_mandato_firmado_y_alterado():
    m = Mandate(
        mandate_id="m1", owner="ana", text="t", target_allocation={"BTC": 0.6, "ETH": 0.3, "USDC": 0.1},
        valid_from=datetime(2026, 1, 1), valid_until=datetime(2027, 1, 1),
    )
    s = sign_mandate(m, b"secreto")
    assert verify_mandate(s, b"secreto")
    assert not verify_mandate(s, b"otro")
    alterado = s.model_copy(update={"max_daily_spend_usdc": 1_000_000})
    assert not verify_mandate(alterado, b"secreto")
