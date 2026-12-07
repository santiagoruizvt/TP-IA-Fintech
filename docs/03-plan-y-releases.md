# 03 · Plan comprimido y releases

La hoja de ruta original prevé 14 días. La entrega es el **miércoles 9/12/2026**, así que tenemos **7 días**.
El criterio es mantener todos los **Must** de la tabla de trazabilidad, conservar los **Should** baratos y documentar como trabajo futuro lo que no entra.

## Releases efectivas (actualizado el 07/12)

El trabajo se concentró en el lunes 07/12. Las releases siguen el esquema del repo (`#minor` en el título del PR; el workflow asigna la versión):

| Release | Rama | Contenido |
|---|---|---|
| v0.1.0 | `feat/nucleo-simulado` | Ledger, UserOperation/EntryPoint, AMM, precios reales, mandato firmado |
| v0.2.0 | `feat/gobernanza` | PolicyEngine ternario, claves de sesión, hooks, KYA, `system.py` |
| v0.3.0 | `feat/agente-pipeline` | Percepción, tools tipo MCP, agentes stub/Ollama, pipeline de 4 fases, auditoría Merkle |
| v0.4.0 | `feat/suite-ataques` | 10 ataques + 5 legítimos, baseline y métricas |
| v0.5.0 | `feat/ui-decodificador` | Decodificador semántico y UI Streamlit |
| **v1.0.0** | `docs/informe-entrega` | Informe, README de reproducción y guion de demo (`#major`) |

El resto de este documento es el plan original del 02/12 y se conserva como referencia.

## Qué se simplifica respecto de la hoja de ruta

| Ítem | Hoja de ruta | Prototipo (7 días) | Por qué |
|---|---|---|---|
| Persistencia | SQLite | Memoria + JSON | Menos código, mismo valor demostrativo |
| ERC-4337 | SmartAccount + EntryPoint | Clases Python que imitan `UserOperation` y `validateUserOp` | Se mantiene la fidelidad conceptual |
| Firma del mandato | (no especificada) | HMAC-SHA256 que simula una passkey | Idea tomada de *Arquitectura Técnica* §3.2, con costo mínimo |
| Decisión de gobernanza | Aprueba / rechaza | **ALLOW / REQUIRE_HITL / DENY** | *Arquitectura Técnica* §3.3; da sentido a la UI de aprobación |
| KYA | Registro + 4 preguntas | Registro en dict con las 4 preguntas como checks | Should barato |
| Auditoría Merkle | Log + raíz por ciclo | Igual (unas 60 líneas) | Should barato y vistoso |
| MCP | Wallet como herramientas MCP | Tools con esquema JSON tipo MCP, sin servidor MCP real | El concepto se conserva sin el tooling |
| x402, ERC-7484, Open Finance scopes | Should/Could | **Fuera**, se documentan como trabajo futuro | No entran en 7 días |
| Contrato Solidity | Stretch | **Fuera** | Ídem |
| Test de comprensión con personas | Opcional | Fuera, salvo que sobre tiempo | Ídem |
| Datos de mercado | CSV histórico | CSV diario BTC/ETH (unos 90 días) incluido en el repo | Reproducible y sin claves |

## Releases (SemVer `vX.Y.Z`)

`MINOR` sube con cada hito funcional y `PATCH` con correcciones dentro de un hito. `v1.0.0` es la entrega.

```mermaid
gantt
    title AgentWallet-Sim · 7 días
    dateFormat  YYYY-MM-DD
    axisFormat  %a %d
    section Diseño
    v0.1.0 Diseño y diagramas            :done,    d1, 2026-12-02, 1d
    section Núcleo
    v0.2.0 Ledger + AMM + datos          :         d2, 2026-12-03, 1d
    v0.3.0 Gobernanza (sesión, hooks, engine) : d3, 2026-12-04, 1d
    v0.4.0 Agente + pipeline 4 fases     :crit,    d4, 2026-12-05, 1d
    section Evaluación
    v0.5.0 KYA + auditoría + ataques     :         d5, 2026-12-06, 1d
    v0.6.0 UI + decodificador semántico  :         d6, 2026-12-07, 1d
    section Entrega
    v1.0.0 Informe, demo, limpieza       :         d7, 2026-12-08, 1d
    Entrega                              :milestone, m1, 2026-12-09, 0d
```

| Release | Fecha | Contenido | Criterio de "hecho" |
|---|---|---|---|
| **v0.1.0** | Mié 2/12 | Diagramas, modelo de amenazas, plan, referencias | Docs mergeados |
| **v0.2.0** | Jue 3/12 | `ledger.py`, `market.py` (replay + AMM x·y=k), `data/prices.csv`, scaffolding (pyproject, pytest) | `pytest` verde; el swap muestra slippage medible |
| **v0.3.0** | Vie 4/12 | `mandate.py`, `policy/` (SessionKey, preCheck/postCheck, PolicyEngine ternario) | Tests de cada regla en verde, **incluidos** los escenarios 1 a 5 y 8 como tests unitarios |
| **v0.4.0** | Sáb 5/12 | `agent/` (tools, StubAgent, LLMAgent con Ollama), `pipeline.py` con latencias | **Punto de control:** `python -m agentwallet.pipeline` corre N ciclos de punta a punta en consola |
| **v0.5.0** | Dom 6/12 | `kya.py`, `audit.py` (hash chain + Merkle), `attacks/` (8 escenarios + baseline sin guardarraíles) | Tabla de métricas generada automáticamente |
| **v0.6.0** | Lun 7/12 | `decoder.py`, `ui/app.py` (mandato, políticas, cola HITL, kill switch, log) | Demo navegable: caso feliz y ataque bloqueado |
| **v1.0.0** | Mar 8/12 | Informe (8 a 12 p.), README de reproducción, video o demo ensayada | Todo lo anterior + entrega |

**Punto de control (sábado, v0.4.0):** si el pipeline no corre de punta a punta, se recortan, en este orden, la UI (queda en consola), KYA (queda como chequeo de mandato) y el LLM real (queda StubAgent más un único ejemplo grabado con Ollama).

## Reparto sugerido entre dos personas

Las interfaces de [01-arquitectura.md §4](01-arquitectura.md#contratos-de-interfaz-lo-primero-que-se-codea) permiten trabajar en paralelo desde el jueves:

| | Persona A: "zona determinista" | Persona B: "zona probabilística + presentación" |
|---|---|---|
| Jue | Ledger + UserOperation | Market (CSV + AMM) + datos |
| Vie | SessionKey + hooks + engine | Tools + StubAgent + prompt del LLM |
| Sáb | Pipeline e integración | LLMAgent (Ollama) e integración |
| Dom | Auditoría + KYA | Suite de ataques + métricas |
| Lun | Decodificador semántico | UI Streamlit |
| Mar | Informe: arquitectura, compliance AR | Informe: resultados, demo |

## Preguntas que conviene cerrar con el docente (no bloquean el arranque)

1. ¿Alcanza con simular la cadena (sin testnet)?
2. ¿Se puede usar un LLM local (Ollama) o una API externa?
3. ¿Formato de entrega: repo + informe + demo/video?
4. ¿Qué peso tiene el análisis regulatorio (CNV PSAV, UIF) en el informe?
