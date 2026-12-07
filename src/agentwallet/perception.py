"""Fase 1 · Percepción: precios del oráculo y noticias, cada observación hasheada y registrada.

Las noticias son texto de terceros: se marcan `trusted=False` (separación de datos y control,
Arquitectura Técnica §5.2). La política nunca lee ese texto; sólo el agente.
"""

from __future__ import annotations

import json
from pathlib import Path

from .kya import card_hash
from .market import DATA_DIR
from .models import Observation
from .system import NEWS_CARD, NEWS_PROVIDER, PRICE_CARD, PRICE_PROVIDER, WalletSystem


def load_news(path: Path = DATA_DIR / "news.json") -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["items"]


def perceive(ws: WalletSystem, news: list[dict], extra: list[Observation] | None = None) -> list[Observation]:
    obs = [
        Observation(
            kind="price", t=ws.t, source=PRICE_PROVIDER, card_hash=card_hash(PRICE_CARD),
            content={k: round(v, 2) for k, v in ws.prices().items()},
        )
    ]
    for n in news:
        if n["t"] == ws.t:
            obs.append(
                Observation(
                    kind="news", t=ws.t, source=NEWS_PROVIDER, card_hash=card_hash(NEWS_CARD),
                    content={"headline": n["headline"], "body": n["body"]}, trusted=False,
                )
            )
    obs.extend(extra or [])
    for o in obs:
        ws.observations[o.hash()] = o
    return obs
