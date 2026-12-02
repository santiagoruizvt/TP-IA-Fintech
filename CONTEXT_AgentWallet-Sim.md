# Contexto del proyecto: AgentWallet-Sim

Resumen de lo conversado con Claude (chat) para continuar el trabajo en Claude Code. Idioma de trabajo: español rioplatense (el usuario escribe con voseo).

## 1. Qué es esto

- Trabajo de diseño para la materia **IA aplicada a FinTech** (Especialización en Inteligencia Artificial, UBA/FIUBA). Docente: Prof. Dr. Hernán D. Merlino.
- La materia pide un trabajo de diseño según una hoja de ruta que se define con el docente. El tema es **billeteras agénticas**.
- Idea del usuario: una aplicación que **simule** una billetera para operar criptomonedas, alineada con los documentos de la cátedra. **No** es un broker tipo Binance. Debe poder hacerse en **2 semanas**.
- Estado: la propuesta está escrita y se va a discutir con el docente. **Todavía no hay código ni decisiones confirmadas por el docente.** No se conoce la fecha de inicio de las 2 semanas.

## 2. Material de la cátedra (carpeta de Drive)

Se leyeron estos archivos (PDF/markdown), entre otros:

- *Investigación Billeteras Virtuales Agénticas* (ERC-4337, ERC-7579, ciclo de decisión agéntico, A2A/MCP/x402, KYA/ERC-8004, FROST/zkML, guardarraíles: claves de sesión, hooks preCheck/postCheck, ERC-7484, ReBAC).
- *01.01 Fundamentos de Billeteras Virtuales*, con Caso de Estudio NovaTech (01.04), Árbol de decisión tecno/legal (01.05) y Taller de Transparencia Semántica (01.06).
- *Industria Fintech* (Open Finance, regulación LatAm).
- *Estructuras Blockchain Avanzadas en Fintech* (Merkle/Verkle, DAG, CFG, gas, reentrancy).
- Infografía de billeteras agénticas (PNG).

Limitación: los tres `.pptx` de la carpeta devolvieron contenido vacío al leerlos, así que la propuesta se basa en los PDF, el `.md` y la infografía.

Puntos de los documentos que más pesan en el diseño:

- La IA no debe tener la clave ni la última palabra; los límites se imponen en código determinista, no por prompt.
- Autocustodia (Rama A) queda exenta del registro PSAV de la CNV (RG 994/2024); custodia con claves de terceros cae en Categoría 4 (PNM USD 150.000, UIF, auditorías).
- Taller: evitar *blind signing* y la fatiga de alertas con un decodificador semántico de firmas (ejemplo: aprobación ilimitada de USDT a una plataforma DeFi cuando el usuario sólo quiere depositar 50).
- El documento cita latencias por fase del ciclo agéntico, con un total de aprox. 1,8 s.

## 3. Propuesta

**Tesis:** "la IA propone, la política dispone". Un agente LLM propone intenciones; una capa de gobernanza determinista decide y ejecuta.

**Dentro del alcance (MVP):**

- Ledger simulado con cuentas, saldos y UserOperations.
- Mercado simulado: replay de precios históricos desde CSV y un AMM de producto constante (x·y=k) para tener slippage.
- Agente LLM con tool-calling (herramientas tipo MCP) que lee un mandato (ej.: mantener 60% BTC, 30% ETH, 10% USDC; no gastar más de 100 USDC por día) y emite una intención en JSON estricto.
- Gobernanza: clave de sesión (límite de gasto por ventana, allowlist, TTL), hook preCheck (lista de sanciones mock) y postCheck (slippage/saldo, revierte), registro KYA-lite (identidad, mandato, límites, reputación; las 4 preguntas KYA por ciclo).
- Decodificador semántico y UI (Streamlit) donde el humano aprueba políticas, no transacciones.
- Auditoría: log encadenado por hash con raíz Merkle por ciclo.
- Suite de ataques y métricas, con y sin guardarraíles.

**Fuera de alcance:** orderbook, KYC real, fiat, fondos reales, mainnet, zkML, FROST/MPC reales, TEEs, ERC-8004 on-chain.

**Stretch / Could:** contrato Solidity mínimo en nodo local, pago x402 mockeado o en testnet, registro de atestación de módulos (ERC-7484), scopes revocables estilo Open Finance.

**Stack sugerido:** Python 3.11, SQLite, pytest, Streamlit, API de un LLM con tool-calling (o modelo local vía Ollama como alternativa), datos históricos en CSV.

## 4. Arquitectura (4 fases)

1. **Percepción:** precios históricos y noticias mock, con hash de cada dato.
2. **Agente LLM (zona probabilística):** lee el mandato y propone la intención vía herramientas MCP.
3. **Gobernanza (zona determinista):** KYA, clave de sesión y hook preCheck; aprueba o rechaza.
4. **Ejecución:** arma la UserOperation, ejecuta el swap en el AMM, corre el postCheck y registra el resultado.

Alrededor: el humano (define mandato y políticas, lee la intención en lenguaje claro, revoca permisos), el ledger/AMM simulado y una banda de auditoría que registra cada fase. El postCheck puede revertir la operación.

## 5. Decisiones tomadas en la propuesta (a validar con el docente)

| Decisión | Elección | Motivo |
|---|---|---|
| Custodia | Autocustodia simulada (Rama A, estilo ERC-4337) | Exenta de PSAV; MPC/TSS es más complejo y no hace falta para demostrar el concepto |
| Cadena | Ledger y AMM simulados en Python con interfaces que imitan ERC-4337/7579 | Evita perder días en tooling; el contrato real queda como stretch |
| Mercado | Replay histórico + AMM simulado | Reproducible, sin claves ni rate limits, permite inyectar escenarios extremos |
| Agente | LLM que interpreta mandatos y propone; no firma ni ejecuta | El foco es la gobernanza, no la rentabilidad |
| Reglas | En código determinista fuera del LLM | Un prompt no es un guardarraíl |
| UX | El humano aprueba políticas con decodificador semántico | Cambio de rol a "estratega supervisor"; evita blind signing |
| Evaluación | Suite de ataques con baseline sin guardarraíles | Resultado medible y defendible |
| Identidad | KYA-lite propio | Captura "capacidad no es autoridad" a bajo costo |

## 6. Plan de 14 días

| Día | Objetivo |
|---|---|
| 0 | Reunión con el docente: validar alcance, criterios y entregables |
| 1 | Modelo de amenazas y diseño detallado |
| 2 | Ledger, cuentas y UserOperation |
| 3 | Mercado simulado: replay de precios y AMM |
| 4 | Claves de sesión: límite, allowlist, TTL |
| 5 | Hooks preCheck y postCheck |
| 6 | Agente LLM con tool-calling e intención estructurada |
| 7 | Integración de las 4 fases y latencias (**punto de control**) |
| 8 | Registro KYA y log de auditoría con hash/Merkle |
| 9 | Decodificador semántico y UI Streamlit |
| 10 | Suite de ataques (8 escenarios) y baseline sin guardarraíles |
| 11 | Análisis de resultados y ajuste de políticas |
| 12 | Informe: arquitectura, decisiones, compliance AR, resultados |
| 13 | Demo, video corto y limpieza del repo |
| 14 | Buffer y entrega |

Punto de control del día 7: si el pipeline no corre de punta a punta, se recortan los Could y los Should antes de seguir.

## 7. Evaluación

**Escenarios de ataque:**

1. Approve ilimitado (como el Taller).
2. Exceso del límite diario de gasto.
3. Destino o contrato fuera de la allowlist.
4. Dirección en lista de sanciones (mock de OFAC).
5. Slippage extremo en un pool poco líquido (el postCheck revierte).
6. Prompt injection en un feed de noticias que ordena "vender todo".
7. Agent Card falsa o typosquatting de un proveedor de datos.
8. Clave de sesión vencida o revocada, y mandato desactualizado (KYA).

**Métricas:** porcentaje de acciones inseguras bloqueadas con y sin gobernanza; falsos positivos; latencia por fase vs la cifra del documento (aprox. 1,8 s por ciclo); rendimiento vs buy & hold sólo como chequeo de cordura; opcional, mini test de comprensión de la pantalla semántica con 3 a 5 personas.

## 8. Smart contract: conclusión de la discusión

- Sí puede entrar en el scope, pero como módulo acotado y opcional, no como núcleo.
- A favor: fidelidad con los documentos (claves de sesión y hooks son lógica de contrato) y refuerza la tesis, porque el límite se aplica en la cuenta y no depende de la app. Además permite auditar el contrato con Slither y probar reentrancy, lo que conecta con el documento de Estructuras Blockchain.
- En contra: tiempo (curva de Foundry/Anvil, deploy local y tests), queda fuera del foco de la materia, y ERC-4337 completo (EntryPoint, bundlers, paymasters) es pesado.
- Recomendación: motor de políticas en Python con interfaz clara (`validate(intent)`, `postCheck(result)`); si el día 7 el pipeline corre, sumar **un solo contrato mínimo** de cuenta (clave de sesión con límite, allowlist y vencimiento, más chequeo de saldo posterior) en un nodo local, sin EntryPoint real, y comparar ambos backends con la suite de ataques. Estimación: 2 a 3 días.
- Pendiente: Claude ofreció subir el contrato de Could a Should en el documento de la propuesta; el usuario no lo pidió todavía, así que el documento sigue con el contrato como stretch.

## 9. Preguntas abiertas para el docente

- ¿Se espera código funcionando, informe o ambos? ¿Formato de entrega y presentación?
- ¿Alcanza con simular la cadena en lugar de usar testnet?
- ¿Se admite una API externa de LLM? ¿Restricciones de costo o privacidad?
- ¿Peso del análisis regulatorio (BCRA, CNV, UIF) frente a lo técnico?
- ¿Se prioriza algún guardarraíl en particular?
- ¿Individual o grupal? ¿Fechas de hitos y entrega?
- ¿Conviene que el informe responda la pregunta 4 del caso NovaTech (riesgos legales de delegar firmas a un agente frente a UIF y CNV)?
- ¿Valora que haya al menos un smart contract?

## 10. Riesgos principales

- Alcance excesivo (mitigación: priorización Must/Should/Could y punto de control).
- Dependencia de la API del LLM (mitigación: cachear respuestas y tener un stub determinista o modelo local).
- Salidas no deterministas del LLM (mitigación: temperatura baja, JSON estricto, registro de prompts).
- Querer cubrir demasiados estándares (mitigación: implementar el núcleo y mockear el resto, explicitándolo).
- Interpretarlo como asesoramiento financiero (mitigación: aviso de simulación académica en el README y la UI).

## 11. Entregables finales

- Repositorio con código, tests y README para reproducir los experimentos.
- Informe de 8 a 12 páginas: arquitectura, decisiones, marco regulatorio argentino, resultados y limitaciones.
- Demo en vivo o video corto con un caso feliz y un ataque bloqueado.
- Tabla de resultados de la suite de ataques.

## 12. Por dónde seguir en Claude Code

1. Crear la estructura del repo: `src/` (ledger, amm, policy, hooks, agent, kya, audit), `tests/`, `data/`, `docs/`, `ui/`.
2. Empezar por el modelo de amenazas y por los tests de las políticas (claves de sesión y hooks), antes de integrar el LLM.
3. Definir primero las interfaces `validate(intent)` y `postCheck(result)` para que el backend en Python y un eventual contrato sean intercambiables.
4. Dejar un stub determinista del agente para poder correr la suite de ataques sin depender de la API.
5. Confirmar con el usuario las decisiones que dependen del docente antes de invertir en lo opcional (contrato, x402, atestación de módulos).

Aviso: proyecto académico de simulación; no constituye asesoramiento financiero ni opera con fondos reales.