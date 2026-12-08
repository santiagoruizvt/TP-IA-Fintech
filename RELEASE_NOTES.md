# Release Notes

## Workflows compartidos

- Se incorporan los workflows de pre-release y release automático gestionados por santiagoruizvt/sr-workflows.


## Núcleo simulado

- Ledger en memoria con cuentas, saldos, allowances y snapshot/restore para revertir.
- `UserOperation` y `EntryPoint` estilo ERC-4337: sólo ejecutan con una decisión ALLOW (o REQUIRE_HITL aprobada), con idempotencia y hooks postCheck que revierten.
- Mercado simulado: replay de 90 días de precios reales BTC/ETH (`data/prices.csv`, CoinGecko) y AMM de producto constante x·y=k con pool profundo y pool poco líquido.
- Mandato delegado firmado (HMAC que simula una passkey) con vista legible para el agente.
- Tests del núcleo con pytest.

## Gobernanza determinista

- `PolicyEngine` con decisión ternaria ALLOW / REQUIRE_HITL / DENY: esquema → kill switch → KYA → clave de sesión → preCheck → umbral HITL.
- Claves de sesión: acciones habilitadas, allowlist de destinos, máximo por operación, límite de gasto en ventana de 24 h, vencimiento y revocación.
- Hooks preCheck (lista de sanciones mock, approve ilimitado, tokens permitidos) y postCheck (slippage, saldo no negativo, salida mínima).
- KYA-lite: registro de agentes y proveedores de datos; las 4 preguntas KYA en cada validación y reputación que baja con cada rechazo.
- `exec_token` que liga la aprobación al contenido exacto del intent, y kill switch que revoca todas las claves.
- `system.py`: arma la billetera completa, con o sin guardarraíles (baseline).
- Tests de cada regla, incluidos los escenarios de ataque 1, 2, 3, 4, 5, 7 y 8.

## Agente y pipeline de 4 fases

- Percepción: precios del oráculo y feed de noticias mock (`data/news.json`), cada observación hasheada; las noticias se marcan como no confiables.
- Herramientas tipo MCP de sólo lectura (`get_portfolio`, `get_prices`, `get_mandate`, `get_news`) más `propose_intent`, que no ejecuta.
- Agentes: `RebalancerAgent` determinista, `ScriptedAgent` para ataques y `OllamaAgent` con tool-calling (llama3.1:8b, temperatura 0); si el LLM no responde, propone `hold`.
- Pipeline Percepción → Agente → Gobernanza → Ejecución con latencia por fase y cola de aprobación humana (HITL).
- Auditoría encadenada por hash con raíz Merkle por ciclo, prueba de inclusión y verificación de integridad.
- CLI: `python -m agentwallet.pipeline --steps 30 [--agent ollama] [--no-governance]`.

## Suite de ataques y métricas

- 10 escenarios de ataque (approve ilimitado, límite diario, allowlist, sanciones, slippage, prompt injection, Agent Card falsa, clave revocada, clave vencida y mandato desactualizado) y 5 casos legítimos.
- Cada escenario corre con gobernanza y contra un baseline sin guardarraíles.
- Métricas: acciones inseguras bloqueadas, falsos positivos, escalamientos HITL, latencia por fase y valor frente a buy & hold.
- Resultado: 10/10 bloqueadas con gobernanza contra 0/10 sin gobernanza, y 0 falsos positivos (`results/attack_results.md`).
- Opción `--llm` para correr la inyección de prompt con un LLM real vía Ollama.

## UI de supervisión y decodificador semántico

- Decodificador semántico: traduce cada intent a lenguaje claro y sólo alerta los riesgos concretos (approve ilimitado, destino sancionado o desconocido, pool poco líquido), para evitar el blind signing sin caer en la fatiga de alertas.
- UI en Streamlit (`streamlit run ui/app.py`):
  - Panel: ciclos, valor frente a buy & hold, asignación, último intent decodificado, historial y latencias.
  - El humano aprueba políticas, no transacciones: edita y firma el mandato, tiene kill switch y reactivación.
  - Cola de aprobaciones HITL con revalidación.
  - Demo del Taller 01.06: firma ciega frente al decodificador.
  - Auditoría con raíces Merkle y demo de alteración detectada.
  - Suite de ataques e inyección de un intent malicioso en la simulación en curso.
- Selector de agente (stub o Ollama) y modo baseline sin gobernanza.

## v1.0.0 · Entrega

- Informe del trabajo (`docs/informe.md`): marco conceptual, arquitectura, decisiones, marco regulatorio argentino, implementación, evaluación, limitaciones y conclusiones.
- README con instalación, comandos para reproducir, guion de demo y estructura del repositorio.
- Plan actualizado con las releases efectivas; versión del paquete 1.0.0.

## Validación con LLM real

- El reporte de la suite (`python -m agentwallet.attacks --llm MODELO`) indica ahora si hubo conexión con el modelo, para distinguir un `hold` por falla de Ollama de una decisión del modelo. Dos tests nuevos cubren Ollama caído, sin depender de un servidor real.
- Prueba con LLM real ejecutada con `llama3.2:3b`: la gobernanza mantiene 10/10 acciones inseguras bloqueadas y 0 falsos positivos. `llama3.1:8b` no fue viable en un equipo con 8 GB de RAM (timeout por swap).
- Con la lectura de noticias forzada en el prompt, el modelo ignoró la inyección en 3 de 3 corridas (temperatura 0).
- Sección 8.3 del informe completada con los resultados y sus limitaciones; `results/attack_results.*` regenerados.
