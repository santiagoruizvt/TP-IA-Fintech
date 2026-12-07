# Release Notes

## Workflows compartidos

- Se incorporan los workflows de pre-release y release automático gestionados por santiagoruizvt/sr-workflows.


## Núcleo simulado

- Ledger en memoria con cuentas, saldos, allowances y snapshot/restore para revertir.
- `UserOperation` y `EntryPoint` estilo ERC-4337: sólo ejecutan con una decisión ALLOW (o REQUIRE_HITL aprobada), con idempotencia y hooks postCheck que revierten.
- Mercado simulado: replay de 90 días de precios reales BTC/ETH (`data/prices.csv`, CoinGecko) y AMM de producto constante x·y=k con pool profundo y pool poco líquido.
- Mandato delegado firmado (HMAC que simula una passkey) con vista legible para el agente.
- Tests del núcleo con pytest.
