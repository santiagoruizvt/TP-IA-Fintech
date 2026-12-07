"""Log de auditoría encadenado por hash, con raíz Merkle por ciclo (Estructuras Blockchain Avanzadas).

- Cada entrada guarda `prev_hash`: alterar una entrada rompe toda la cadena desde ese punto.
- Al cerrar un ciclo se calcula la raíz Merkle de sus entradas: es lo que se "anclaría" on-chain.
- `merkle_proof` permite probar que una entrada pertenece a un ciclo sin revelar el resto.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def _h(data: str | bytes) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def _canon(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)


def merkle_root(leaves: list[str]) -> str:
    if not leaves:
        return GENESIS
    level = list(leaves)
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [_h(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
    return level[0]


def merkle_proof(leaves: list[str], index: int) -> list[tuple[str, str]]:
    """Lista de (hermano, lado) desde la hoja hasta la raíz."""
    proof, level, i = [], list(leaves), index
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        sib = i ^ 1
        proof.append((level[sib], "left" if sib < i else "right"))
        level = [_h(level[j] + level[j + 1]) for j in range(0, len(level), 2)]
        i //= 2
    return proof


def verify_proof(leaf: str, proof: list[tuple[str, str]], root: str) -> bool:
    acc = leaf
    for sib, side in proof:
        acc = _h(sib + acc) if side == "left" else _h(acc + sib)
    return acc == root


class AuditLog:
    def __init__(self) -> None:
        self.entries: list[dict] = []
        self.roots: dict[str, str] = {}

    @property
    def head(self) -> str:
        return self.entries[-1]["entry_hash"] if self.entries else GENESIS

    def append(self, cycle_id: str, phase: str, payload: dict) -> dict:
        payload_hash = _h(_canon(payload))
        seq = len(self.entries)
        prev = self.head
        entry = {
            "seq": seq,
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "cycle_id": cycle_id,
            "phase": phase,
            "payload": payload,
            "payload_hash": payload_hash,
            "prev_hash": prev,
            "entry_hash": _h(f"{seq}|{cycle_id}|{phase}|{payload_hash}|{prev}"),
        }
        self.entries.append(entry)
        return entry

    def cycle_leaves(self, cycle_id: str) -> list[str]:
        return [e["entry_hash"] for e in self.entries if e["cycle_id"] == cycle_id]

    def close_cycle(self, cycle_id: str) -> str:
        root = merkle_root(self.cycle_leaves(cycle_id))
        self.roots[cycle_id] = root
        return root

    def verify(self) -> tuple[bool, int | None]:
        """Recalcula la cadena y las raíces. Devuelve (ok, seq de la primera entrada inválida)."""
        prev = GENESIS
        for e in self.entries:
            ph = _h(_canon(e["payload"]))
            expected = _h(f"{e['seq']}|{e['cycle_id']}|{e['phase']}|{ph}|{prev}")
            if ph != e["payload_hash"] or e["prev_hash"] != prev or e["entry_hash"] != expected:
                return False, e["seq"]
            prev = e["entry_hash"]
        for cid, root in self.roots.items():
            if merkle_root(self.cycle_leaves(cid)) != root:
                return False, None
        return True, None

    def to_jsonl(self, path: Path | str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            for e in self.entries:
                f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
