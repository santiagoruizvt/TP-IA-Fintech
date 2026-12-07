# TP-IA-Fintech · AgentWallet-Sim

Trabajo grupal de la asignatura **IA aplicada a Fintech** (Especialización en IA, FIUBA).
Autores: Santiago Ruiz y Jeraldinne Molleda.

Prototipo que **simula** una billetera agéntica (BTC, ETH, USDC). Un agente LLM propone operaciones a partir de un mandato en lenguaje natural y una capa de gobernanza **determinista** decide si se ejecutan. El objetivo es mostrar que el sistema bloquea acciones inseguras aunque el modelo alucine o sea manipulado: *la IA propone, la política dispone*.

> ⚠️ **Simulación académica.** No opera con fondos reales ni con mainnet y no constituye asesoramiento financiero.

**Resultado principal:** con gobernanza se bloquean **10 de 10** acciones inseguras, con **0 falsos positivos**. Sin gobernanza se ejecutan las 10. Detalle en [results/attack_results.md](results/attack_results.md).

## Instalación

Requiere Python 3.11 o superior.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

**Opcional, para usar un LLM real:** instalar [Ollama](https://ollama.com), ejecutar `ollama pull llama3.1:8b` y dejar corriendo `ollama serve`. Sin Ollama, todo funciona con el agente determinista.

## Uso

```bash
# Tests (39)
pytest -q

# Pipeline de 4 fases en consola (agente determinista, 90 días)
python -m agentwallet.pipeline --steps 90
python -m agentwallet.pipeline --steps 90 --no-governance        # baseline sin guardarraíles
python -m agentwallet.pipeline --agent ollama --steps 10         # LLM real

# Suite de ataques: regenera results/attack_results.md y .json
python -m agentwallet.attacks
python -m agentwallet.attacks --llm llama3.1:8b                  # suma la prompt injection con LLM real

# UI de supervisión
streamlit run ui/app.py
```

## Guion de demo (≈ 5 minutos)

1. **Políticas, no transacciones.** En la barra lateral se ven las políticas aprobadas en lenguaje claro. Abrí "Editar y firmar mandato" para mostrar que cada cambio genera una versión nueva firmada.
2. **Caso feliz.** En *Panel*, tocá "⏩ 10 ciclos". El agente rebalancea con swaps chicos y todos salen ALLOW. Mostrá la tarjeta decodificada del último ciclo y la latencia por fase.
3. **Taller 01.06.** En *Decodificador*, elegí "Approve ILIMITADO" y compará la firma ciega con el decodificador semántico. La política lo bloquea. Después elegí "Approve de 50 USDC": sin alertas y permitido.
4. **Prompt injection.** En *Ataques*, desplegá "Probar un intent malicioso", elegí **A6** e inyectalo. La noticia maliciosa ordena vender todo y transferir a una dirección sancionada, y la operación termina en DENY con los motivos.
5. **HITL.** Si un intent supera los 50 USD, queda en *Aprobaciones* y el humano lo aprueba o rechaza.
6. **Kill switch.** Activalo en la barra lateral y corré un ciclo: DENY.
7. **Auditoría.** En *Auditoría* se ven las raíces Merkle por ciclo. Tocá "Alterar una entrada" y la integridad pasa a ROTA.
8. **Resultados.** En *Ataques*, "Ejecutar suite": 10/10 bloqueados con gobernanza contra 0/10 sin ella.

## Estructura

```
src/agentwallet/
  models.py        Intent, Decision, Observation, ExecutionResult
  ledger.py        Ledger, UserOperation, EntryPoint (ERC-4337 simulado)
  market.py        Replay de precios (CSV) + AMM x·y=k
  mandate.py       Mandato firmado (HMAC que simula una passkey)
  kya.py           Know Your Agent: 4 preguntas por ciclo
  policy/          SessionKey, hooks preCheck/postCheck, PolicyEngine
  agent/           Herramientas tipo MCP, agentes stub/scripted/Ollama
  perception.py    Observaciones hasheadas (noticias = no confiables)
  pipeline.py      Ciclo de 4 fases + latencias + CLI
  audit.py         Log encadenado por hash + Merkle
  attacks.py       Suite de ataques + baseline + métricas
  decoder.py       Decodificador semántico
  system.py        Ensamblado de la billetera
ui/app.py          UI de supervisión (Streamlit)
data/              prices.csv (BTC/ETH, 90 días), news.json, sanctions.json (mock)
results/           Resultados de la suite de ataques
docs/              Informe, arquitectura, amenazas, plan y referencias
```

## Documentación

| Doc | Contenido |
|---|---|
| [Informe](docs/informe.md) | Informe del trabajo: arquitectura, decisiones, marco regulatorio, resultados y limitaciones |
| [01 · Arquitectura](docs/01-arquitectura.md) | Componentes, secuencia de un ciclo, cadena del PolicyEngine, modelo de datos e interfaces |
| [02 · Modelo de amenazas](docs/02-modelo-de-amenazas.md) | Escenarios de ataque, controles y métricas |
| [03 · Plan y releases](docs/03-plan-y-releases.md) | Plan, simplificaciones y releases |
| [04 · Referencias](docs/04-referencias.md) | Material de la cátedra y dónde se aplica |

## Releases

Cada PR a `main` lleva `#major`, `#minor` o `#patch` en el título y agrega líneas a [RELEASE_NOTES.md](RELEASE_NOTES.md). Al mergear, el workflow publica la versión `vX.Y.Z`.
