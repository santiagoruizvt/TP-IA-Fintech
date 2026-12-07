# TP-IA-Fintech · AgentWallet-Sim

Trabajo grupal de la asignatura **IA aplicada a Fintech** (Especialización en IA, FIUBA).
Autores: Santiago Ruiz y Jeraldinne Molleda.

Prototipo que **simula** una billetera agéntica (BTC, ETH, USDC). Un agente LLM propone operaciones a partir de un mandato en lenguaje natural y una capa de gobernanza **determinista** decide si se ejecutan. El objetivo es mostrar que el sistema bloquea acciones inseguras aunque el modelo alucine o sea manipulado: *la IA propone, la política dispone*.

> ⚠️ **Simulación académica.** No opera con fondos reales ni con mainnet y no constituye asesoramiento financiero.

## Documentación

| Doc | Contenido |
|---|---|
| [01 · Arquitectura](docs/01-arquitectura.md) | Componentes, secuencia de un ciclo, cadena del PolicyEngine, modelo de datos e interfaces |
| [02 · Modelo de amenazas](docs/02-modelo-de-amenazas.md) | 8 escenarios de ataque, controles y métricas |
| [03 · Plan y releases](docs/03-plan-y-releases.md) | Plan comprimido a 7 días, simplificaciones y releases v0.1.0 → v1.0.0 |
| [04 · Referencias](docs/04-referencias.md) | Material de la cátedra y dónde se aplica |

## Estado

Ver [RELEASE_NOTES.md](RELEASE_NOTES.md) y las releases del repositorio (se generan al mergear cada PR con `#minor`/`#patch`).
