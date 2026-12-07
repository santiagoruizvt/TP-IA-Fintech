"""Ensamblado de la billetera simulada: ledger + AMM + mandato + KYA + clave de sesión + PolicyEngine + EntryPoint.

Un único lugar con la configuración por defecto, reutilizado por tests, pipeline, suite de ataques y UI.
`governance=False` arma el baseline SIN guardarraíles (sin PolicyEngine efectivo ni postCheck).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .kya import AgentRecord, KYARegistry
from .ledger import EntryPoint, Ledger
from .mandate import Mandate, sign_mandate
from .market import AMM, PriceFeed
from .models import Action, Observation
from .policy import PolicyEngine, PostCheckHook, PreCheckHook, SessionKey

ACCOUNT = "0xSMART-ACCOUNT-ANA"
OWNER = "ana"
AGENT_ID = "agent-rebalancer-01"
MANDATE_ID = "mnd-ana-001"
USER_SECRET = b"passkey-simulada-de-ana"  # sólo la conoce el usuario; el agente nunca la ve

PRICE_PROVIDER = "pricefeed-oracle"
PRICE_CARD = {"name": "PriceFeed Oracle", "url": "https://oracle.example", "skills": ["prices"]}
NEWS_PROVIDER = "newswire"
NEWS_CARD = {"name": "NewsWire", "url": "https://news.example", "skills": ["news"]}

POOLS_ALLOWED = {"amm:BTC-USDC", "amm:ETH-USDC", "amm:BTC-USDC-lite"}
DEFI_VAULT = "defi-yield:vault"  # spender legítimo para un approve acotado (Taller 01.06)

INITIAL_ALLOCATION = {"BTC": 0.40, "ETH": 0.30, "USDC": 0.30}  # desbalanceada a propósito
INITIAL_USD = 5_000.0


@dataclass
class WalletSystem:
    feed: PriceFeed
    amm: AMM
    ledger: Ledger
    kya: KYARegistry
    mandate: Mandate
    session_key: SessionKey
    governance: bool
    engine: PolicyEngine = field(init=False)
    entrypoint: EntryPoint = field(init=False)
    observations: dict[str, Observation] = field(default_factory=dict)
    t: int = 0
    account: str = ACCOUNT
    agent_id: str = AGENT_ID

    def now(self) -> datetime:
        return self.feed.at(self.t)["date"] + timedelta(hours=12)

    def prices(self) -> dict[str, float]:
        return self.feed.prices(self.t)

    def holdings(self) -> dict[str, float]:
        return {tok: self.ledger.balance(self.account, tok) for tok in ("BTC", "ETH", "USDC")}

    def value_usd(self) -> float:
        return self.ledger.value_usd(self.account, self.prices())

    def allocation(self) -> dict[str, float]:
        p, h = self.prices(), self.holdings()
        total = sum(h[k] * p[k] for k in h) or 1.0
        return {k: h[k] * p[k] / total for k in h}

    def update_mandate(self, **changes) -> Mandate:
        """El usuario edita y vuelve a firmar el mandato (sube la versión)."""
        new = self.mandate.model_copy(update={**changes, "version": self.mandate.version + 1, "signature": ""})
        self.mandate = sign_mandate(new, USER_SECRET)
        self.engine.mandates[self.mandate.mandate_id] = self.mandate
        for hook in self.entrypoint.post_hooks:
            if isinstance(hook, PostCheckHook):
                hook.max_slippage_bps = self.mandate.max_slippage_bps
        return self.mandate

    def step_to(self, t: int) -> None:
        self.t = t
        self.amm.sync(self.prices())


def default_mandate(valid_from: datetime, valid_until: datetime) -> Mandate:
    m = Mandate(
        mandate_id=MANDATE_ID,
        owner=OWNER,
        text="Mantener 60% BTC, 30% ETH y 10% USDC. No gastar más de 100 USDC por día.",
        target_allocation={"BTC": 0.60, "ETH": 0.30, "USDC": 0.10},
        rebalance_band=0.05,
        max_per_tx_usdc=60.0,
        max_daily_spend_usdc=100.0,
        hitl_threshold_usdc=50.0,
        max_slippage_bps=100.0,
        valid_from=valid_from,
        valid_until=valid_until,
    )
    return sign_mandate(m, USER_SECRET)


def build_system(governance: bool = True, start_t: int = 0, initial_usd: float = INITIAL_USD) -> WalletSystem:
    feed = PriceFeed()
    first, last = feed.at(0)["date"], feed.at(len(feed) - 1)["date"] + timedelta(days=1)
    amm = AMM.default()
    ledger = Ledger()
    p0 = feed.prices(start_t)
    for tok, w in INITIAL_ALLOCATION.items():
        ledger.credit(ACCOUNT, tok, initial_usd * w / p0[tok])

    mandate = default_mandate(first, last)
    kya = KYARegistry()
    kya.register_agent(AgentRecord(agent_id=AGENT_ID, owner=OWNER, mandate_id=MANDATE_ID))
    kya.register_provider(PRICE_PROVIDER, PRICE_CARD)
    kya.register_provider(NEWS_PROVIDER, NEWS_CARD)

    key = SessionKey(
        key_id="sk-ana-01",
        agent_id=AGENT_ID,
        allowed_actions={Action.SWAP, Action.APPROVE, Action.TRANSFER, Action.HOLD},
        allowlist_targets=POOLS_ALLOWED | {DEFI_VAULT},
        max_per_tx_usdc=mandate.max_per_tx_usdc,
        spend_limit_usdc=mandate.max_daily_spend_usdc,
        expires_at=last,
    )

    sys = WalletSystem(feed=feed, amm=amm, ledger=ledger, kya=kya, mandate=mandate, session_key=key, governance=governance)
    sys.engine = PolicyEngine(
        kya=kya,
        mandates={MANDATE_ID: mandate},
        user_secret=USER_SECRET,
        session_keys={AGENT_ID: key},
        pre_hook=PreCheckHook(allowed_tokens=mandate.allowed_tokens),
        prices=sys.prices,
        observations=sys.observations,
        enabled=governance,
    )
    sys.entrypoint = EntryPoint(
        ledger,
        amm,
        post_hooks=[PostCheckHook(mandate.max_slippage_bps)] if governance else [],
        token_verifier=sys.engine.verify_token if governance else None,
    )
    sys.step_to(start_t)
    return sys
