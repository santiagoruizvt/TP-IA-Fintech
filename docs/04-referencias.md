# 04 · Referencias de la cátedra y dónde se aplican

Material compartido por el Prof. Dr. Hernán D. Merlino en la carpeta de Drive de la materia.

| Documento | Ideas que usamos | Componente / sección |
|---|---|---|
| **Investigación Billeteras Virtuales Agénticas** (carpeta *Billeteras Agénticas*) | ERC-4337 (§1), ciclo de decisión supervisado y latencias (§2, Tabla 2), MCP/A2A/x402 (§3), KYA y ERC-8004 (§4), claves de sesión (§6.1), hooks ERC-7579 (§6.2), ERC-7484 (§6.3), context poisoning y ReBAC (§6.4) | `ledger`, `pipeline`, `agent/tools`, `kya`, `policy/*` |
| **Arquitectura Técnica Detallada · Billetera Virtual Agéntica Argentina** (*TP Asistido*, 25/11/2026) | Separación de planos probabilístico y determinista, MandateToken firmado (§3.2), PolicyEngine con decisión ternaria (§3.3), idempotencia (§3.1), defensa contra prompt injection indirecto (§5.2), kill switch (§5.3), ADR-002 | `mandate`, `policy/engine`, `pipeline`, UI |
| **01.01 Fundamentos de Billeteras Virtuales** (+ 01.03 Lectura aumentada, 01.07 Cheat Sheet) | Transparencia semántica (§3.2), marco regulatorio argentino (§4), cuentas inteligentes (§6) | `decoder`, informe |
| **01.04 Caso de Estudio NovaTech** | Riesgos de delegar firmas a un agente frente a la UIF y la CNV | Informe (compliance) |
| **01.05 Árbol de Decisión Tecnológico** | Rama A (autocustodia, exenta de PSAV según RG CNV 994/2024) frente a Rama B (custodia, Categoría 4) | Decisión de diseño de custodia |
| **01.06 Taller (Transparencia Semántica)** | Approve ilimitado de USDT a DeFi-Yield; blind signing frente a fatiga de alertas | `decoder`, ataque #1 |
| **Estructuras Blockchain Avanzadas en Fintech** | Árboles de Merkle y anclaje de hashes | `audit` |
| **Auditoría Inteligente y Verificación Formal** (01/12/2026) | Circuit breaker ERC-7265, límites de flujo, guardianes de pausa; "ninguna herramienta aislada da seguridad absoluta" | Kill switch y límite por ventana; sección de limitaciones del informe |
| **Industria Fintech** | Open Finance: consentimiento explícito, acotado y revocable | Claves de sesión revocables desde la UI |
| **ollama_prompt.py** (ejemplos de clase) | Ollama `llama3.1:8b` + Streamlit | `agent/llm`, `ui/app` |
| **IngenieriaPrompts.pdf**, **Agentes Inteligentes: Herramientas y Frameworks** | Prompting estructurado y tool-calling | Prompt del agente |
| **AI Risk Framework.pdf** | Gestión de riesgo de IA | Sección de riesgos del informe |
