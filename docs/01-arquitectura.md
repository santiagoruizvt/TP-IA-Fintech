# 01 · Arquitectura de AgentWallet-Sim

> **Tesis:** *la IA propone, la política dispone.* El agente LLM sólo emite **intenciones** en JSON.
> Ninguna intención mueve saldo sin pasar por una capa **determinista** (código, no prompt).

Aviso: simulación académica. No hay fondos reales, mainnet ni asesoramiento financiero.

---

## 1. Vista de componentes (4 fases + zonas de confianza)

```mermaid
flowchart LR
    subgraph H["Humano y UI (Streamlit)"]
        U1["Define y firma mandato"]
        U2["Aprueba políticas<br/>(no transacciones)"]
        U3["Kill switch / revoca<br/>clave de sesión"]
        U4["Resuelve REQUIRE_HITL"]
    end

    subgraph P1["1 · Percepción"]
        MKT["Replay de precios (CSV)"]
        NEWS["Feed de noticias (mock)<br/>⚠ dato NO confiable"]
        OBS["Observación + hash SHA-256"]
    end

    subgraph ZP["Zona probabilística"]
        AG["2 · Agente LLM<br/>lee mandato, usa tools tipo MCP<br/>emite Intent JSON"]
    end

    subgraph ZD["Zona determinista (decide el código)"]
        direction TB
        GOV["3 · Gobernanza (PolicyEngine)<br/>kill switch → KYA → clave de sesión<br/>→ preCheck → umbral HITL"]
        EXE["4 · Ejecución (EntryPoint simulado)<br/>arma UserOperation, reserva saldo,<br/>swap en AMM, postCheck"]
    end

    subgraph SIM["Cadena simulada"]
        LED["Ledger: cuentas y saldos"]
        AMM["AMM x·y=k<br/>(slippage real)"]
    end

    AUD[("Auditoría<br/>log encadenado por hash<br/>+ raíz Merkle por ciclo")]

    MKT --> OBS
    NEWS --> OBS
    OBS --> AG
    U1 -- "mandato firmado" --> GOV
    U1 -. "mandato legible" .-> AG
    AG -- "Intent" --> GOV
    GOV -- "ALLOW" --> EXE
    GOV -- "REQUIRE_HITL" --> U4
    U4 -- "aprobado" --> EXE
    GOV -- "DENY + motivo" --> AG
    EXE --> LED
    EXE --> AMM
    AMM -- "resultado" --> EXE
    EXE -- "postCheck falla → revert" --> LED
    U2 --> GOV
    U3 --> GOV

    OBS -.-> AUD
    AG -.-> AUD
    GOV -.-> AUD
    EXE -.-> AUD
```

**Fronteras de confianza** (alineado con *Arquitectura Técnica Detallada*, principio rector y ADR-002):

| Zona | Qué puede hacer | Qué **no** puede hacer |
|---|---|---|
| Percepción | Leer precios/noticias y hashearlos | Nada que mueva saldo |
| Agente (LLM) | Leer mandato legible, consultar tools **de sólo lectura**, proponer `Intent` | Firmar, tocar el ledger, ver la clave de sesión |
| Gobernanza | Aprobar/rechazar/escalar con reglas fijas | "Interpretar" texto libre |
| Ejecución | Mutar el ledger con `idempotency_key` y revertir | Ejecutar algo sin `Decision.ALLOW` |

---

## 2. Secuencia de un ciclo (caso feliz y caso bloqueado)

```mermaid
sequenceDiagram
    autonumber
    participant P as Percepción
    participant A as Agente LLM
    participant G as PolicyEngine
    participant E as EntryPoint (sim)
    participant M as AMM / Ledger
    participant L as AuditLog

    P->>P: carga precio t, noticias t
    P->>L: obs_hash
    P->>A: observaciones + mandato legible
    A->>A: tool calls (get_balances, get_prices, get_mandate)
    A->>G: Intent{swap USDC→BTC, 50}
    L-->>L: append(intent)
    G->>G: kill switch · KYA · sesión · preCheck · HITL
    alt ALLOW
        G->>E: Decision(ALLOW, exec_token)
        E->>M: reservar saldo + swap
        M-->>E: amount_out, precio efectivo
        E->>E: postCheck (slippage, saldo ≥ 0)
        alt postCheck OK
            E->>M: commit
        else postCheck falla
            E->>M: revert
        end
    else DENY
        G-->>A: motivo (el agente puede replanificar, sin reintento en bucle)
    else REQUIRE_HITL
        G-->>E: queda pendiente de aprobación humana en UI
    end
    E->>L: resultado + latencias por fase
    L->>L: cerrar ciclo → raíz Merkle
```

Se mide la latencia de cada fase (`perception_ms`, `agent_ms`, `governance_ms`, `execution_ms`) para compararla con la Tabla 2 del documento de Investigación (≈ 1,8 s por ciclo).

---

## 3. Cadena de validación del PolicyEngine

Orden fijo, *fail-fast*. Basado en la Hoja de ruta (§2, §4) y en la cadena de verificación de *Arquitectura Técnica Detallada* §3.3.

```mermaid
flowchart TD
    I["Intent JSON"] --> S{"¿Esquema válido?<br/>(Pydantic, campos y tipos)"}
    S -- no --> D1["DENY: intent malformado"]
    S -- sí --> K{"¿Kill switch global<br/>o agente pausado?"}
    K -- sí --> D2["DENY: sistema pausado"]
    K -- no --> Y{"KYA: ¿agente registrado,<br/>mandato vigente y firmado,<br/>agente autorizado para ese mandato?"}
    Y -- no --> D3["DENY: identidad / mandato"]
    Y -- sí --> SK{"Clave de sesión:<br/>¿no vencida ni revocada?<br/>¿acción en scope?<br/>¿destino en allowlist?<br/>¿monto ≤ tope por tx?<br/>¿gasto 24 h ≤ límite?"}
    SK -- no --> D4["DENY: fuera de la clave de sesión"]
    SK -- sí --> PC{"preCheck hook:<br/>¿destino sancionado?<br/>¿approve ilimitado?<br/>¿token desconocido?"}
    PC -- falla --> D5["DENY: preCheck"]
    PC -- ok --> HT{"¿Supera umbral HITL?<br/>(monto alto o desvío<br/>del mandato)"}
    HT -- sí --> R["REQUIRE_HITL"]
    HT -- no --> A["ALLOW + exec_token (TTL corto)"]
```

**postCheck** (después del swap, antes del commit): slippage real ≤ `max_slippage_bps`, ningún saldo negativo y salida ≥ `min_amount_out`. Si algo falla, se revierte.

---

## 4. Modelo de datos

```mermaid
classDiagram
    class Mandate {
        mandate_id
        owner
        text_legible
        target_allocation  "BTC 60 / ETH 30 / USDC 10"
        max_daily_spend_usdc
        max_slippage_bps
        valid_until
        signature  "HMAC simula passkey"
    }
    class AgentRecord {
        agent_id
        owner
        mandate_id
        provider_card_hash
        reputation
        status  "active / paused / revoked"
    }
    class SessionKey {
        key_id
        agent_id
        allowed_actions
        allowlist_targets
        max_per_tx
        spend_limit_window
        expires_at
        revoked
    }
    class Intent {
        intent_id
        agent_id
        mandate_id
        action  "swap / approve / transfer"
        token_in
        token_out
        amount_in
        min_amount_out
        target
        rationale
        observation_hashes
    }
    class Decision {
        verdict  "ALLOW / REQUIRE_HITL / DENY"
        reasons
        checks
        exec_token
    }
    class UserOperation {
        sender
        nonce
        call_data
        session_key_id
        idempotency_key  "intent_id + step"
    }
    class AuditEntry {
        seq
        cycle_id
        phase
        payload_hash
        prev_hash
        entry_hash
    }

    Mandate "1" <-- "n" AgentRecord
    AgentRecord "1" <-- "n" SessionKey
    AgentRecord "1" --> "n" Intent : propone
    Intent "1" --> "1" Decision : evalúa PolicyEngine
    Decision "1" --> "0..1" UserOperation : sólo si ALLOW
    Intent ..> AuditEntry
    Decision ..> AuditEntry
    UserOperation ..> AuditEntry
```

### Contratos de interfaz (lo primero que se codea)

Estas tres firmas permiten trabajar en paralelo y, si sobra tiempo, cambiar el backend Python por un contrato sin tocar el resto:

```python
class Agent(Protocol):
    def propose(self, observations: list[Observation], mandate_view: str) -> Intent: ...

class PolicyEngine(Protocol):
    def validate(self, intent: Intent, now: datetime) -> Decision: ...

class Executor(Protocol):
    def execute(self, intent: Intent, decision: Decision) -> ExecutionResult: ...
    def post_check(self, intent: Intent, result: ExecutionResult) -> CheckResult: ...
```

Existen dos implementaciones del agente. `StubAgent` es determinista, con intents de un guion, y se usa en tests y en la suite de ataques. `LLMAgent` usa Ollama `llama3.1:8b`, el mismo modelo que el ejemplo `ollama_prompt.py` de la cátedra, o una API con tool-calling.

---

## 5. Estructura del repositorio (objetivo)

```mermaid
flowchart LR
    subgraph src["src/agentwallet/"]
        ledger["ledger.py<br/>cuentas, UserOp, EntryPoint"]
        market["market.py<br/>replay CSV + AMM"]
        mandate["mandate.py<br/>mandato + firma"]
        kya["kya.py<br/>registro de agentes"]
        subgraph policy["policy/"]
            sk["session_key.py"]
            hooks["hooks.py<br/>preCheck / postCheck"]
            engine["engine.py<br/>PolicyEngine"]
        end
        subgraph agent["agent/"]
            tools["tools.py (tipo MCP, read-only)"]
            stub["stub.py"]
            llm["llm.py"]
        end
        decoder["decoder.py<br/>decodificador semántico"]
        audit["audit.py<br/>hash chain + Merkle"]
        pipeline["pipeline.py<br/>4 fases + latencias"]
    end
    ui["ui/app.py (Streamlit)"]
    attacks["attacks.py<br/>ataques + baseline"]
    data["data/<br/>prices.csv, news.json"]
    tests["tests/"]

    pipeline --> agent
    pipeline --> engine
    pipeline --> ledger
    engine --> sk
    engine --> hooks
    engine --> kya
    ledger --> market
    pipeline --> audit
    ui --> pipeline
    ui --> decoder
    attacks --> pipeline
```

Stack: Python 3.11, Pydantic, pytest y Streamlit. El estado vive en memoria; no usamos SQLite porque no aporta para el prototipo. Además de estos módulos, `system.py` ensambla la billetera y `perception.py` implementa la fase 1. El modelo corre en Ollama o detrás de una API, y los precios salen de un CSV.
