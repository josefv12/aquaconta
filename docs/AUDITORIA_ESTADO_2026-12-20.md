# Auditoría de estado — 2026-12-20

## Alcance revisado
Revisión de solo lectura del repositorio `josefv12/aquaconta` (rama `main`) y del proyecto Neon `aquaconta`, rama `main`. No se ejecutaron escrituras ni cambios en la base de datos.

## Hallazgo prioritario: deriva entre Git y Neon
- El repositorio contiene únicamente `backend/migrations/001_initial_core.sql`.
- Neon registra como aplicadas las migraciones `001` a `015`.
- La base de datos contiene 25 tablas públicas.
- Por tanto, el historial SQL versionado no permite reproducir el esquema actual desde cero. No crear una migración `016` ni reconstruir las migraciones ausentes a partir de suposiciones.
- Antes de nuevas migraciones, recuperar y versionar fielmente el SQL original de las migraciones `002`–`015`, verificando su orden y comportamiento en una rama de desarrollo.

## Migraciones registradas en Neon
| Versión | Nombre |
|---|---|
| 001 | initial_accounting_core |
| 002 | accounting_integrity |
| 003 | authentication |
| 004 | posted_entry_immutability |
| 005 | migration_tracking |
| 006 | biofloc_integration_mirrors |
| 007 | account_liquidity_classification |
| 008 | manual_expense_allocations |
| 009 | scope_voucher_source_events_by_business |
| 010 | financial_documents_and_applications |
| 011 | bank_reconciliations |
| 012 | bank_reconciliation_tenant_integrity |
| 013 | financial_budgets |
| 014 | financial_loans_and_schedule |
| 015 | voucher_reversals |

## Estado observado de datos
- Biofloc: 706 registros espejo en `biofloc_source_records`, distribuidos entre movimientos de inventario (340), aplicaciones Biofloc (260), alimentaciones (67), biometrías (12), mortalidades (3), compras (3), acondicionamientos (4), productos (8), categorías de gasto (8) y lotes (1).
- Ciclos: 1 ciclo espejo activo.
- La última sincronización completa registrada (19-dic-2026) terminó en `SUCCEEDED`, con 707 registros leídos y escritos. Hubo intentos anteriores fallidos por timeout y por HTTP 403 del rol de integración; la sincronización posterior exitosa indica que esos errores no describen el último estado.
- Contabilidad: existe 1 comprobante contabilizado de prueba, con asiento balanceado de 1.000 COP.
- Tesorería, cartera, conciliaciones bancarias, presupuestos y préstamos: tablas creadas, sin registros en la consulta de auditoría.
- Los datos de movimientos de inventario incluyen `costo_unitario` y `costo_total`; las aplicaciones y alimentaciones no traen importes en el registro espejo. El costo debe conservar la fuente de costo promedio ponderado móvil de Biofloc y evitar valorar dos veces una misma salida.

## Estado del código
- Backend: FastAPI expone la ruta de salud; aún no implementa persistencia, autenticación ni módulos financieros funcionales.
- Frontend: dashboard de presentación con indicadores en cero y aviso explícito de que aún no consume datos reales.
- README reconoce que no existe todavía una conexión activa a Biofloc ni motor contable completo.

## Reglas que deben mantenerse
1. Biofloc es fuente operativa; AquaConta consume y conserva espejos de solo lectura.
2. Cada hecho económico se reconoce una sola vez. Compra, consumo, cosecha, venta y recaudo son eventos distintos.
3. El costo de inventario procede del costo promedio ponderado móvil de Biofloc. No recalcularlo con una fórmula paralela sin conciliación.
4. No inferir contado, crédito, vencimientos ni pagos desde Biofloc cuando esos datos no existen allí. Se registran en AquaConta como hechos financieros separados.
5. Los gastos generales se registran una vez y se distribuyen con trazabilidad entre ciclos.
6. Los comprobantes contabilizados se corrigen mediante reversos o ajustes; nunca se editan directamente.
7. Mantener idempotencia por sistema y evento de origen, con alcance por empresa.

## Siguiente secuencia técnica
1. Recuperar/versionar las migraciones 002–015 originales y contrastarlas con `pg_constraint`, índices, triggers y funciones existentes en Neon.
2. Añadir pruebas de integridad para partida doble, periodos cerrados, inmutabilidad y reversos.
3. Implementar persistencia y servicios financieros del backend sobre el esquema existente, sin volver a crear tablas.
4. Formalizar el contrato de sincronización Biofloc y validar importes, cantidades, identificadores y costo promedio.
5. Conectar el dashboard únicamente a endpoints reales; mantener estados vacíos cuando no existan movimientos.

## Precaución
Este documento registra observaciones del 20-dic-2026. No sustituye el SQL fuente de las migraciones ni autoriza cambios en producción. La base Neon no fue modificada durante esta auditoría.
