# AquaConta

AquaConta es una aplicación web financiera y contable para una operación piscícola, enfocada en tilapia roja. Tiene frontend, API y base de datos propios; Biofloc ERP es una fuente operativa externa consultada en modo de solo lectura.

## Arquitectura desplegada
- Web: React + TypeScript + Vite, publicada en Render.
- API: FastAPI + SQLAlchemy 2, publicada en Render.
- Base de datos: PostgreSQL en Neon.
- Moneda: COP.
- Zona horaria: America/Bogota.
- Integración Biofloc: sincronización unidireccional de datos operativos; AquaConta no modifica la fuente ni genera asientos automáticamente desde los datos espejados.

## Módulos implementados
- Autenticación JWT y aislamiento de datos por empresa.
- Plan de cuentas piscícola y periodos contables.
- Comprobantes en borrador y contabilización con partida doble.
- Libro mayor, balance de prueba, estado de resultados, balance general y flujo de efectivo con clasificación explícita por actividad. Los comprobantes mixtos o con cuentas sin clasificar permanecen visibles para revisión; la variación se concilia contra los saldos inicial y final de caja/bancos.
- Indicadores de liquidez, endeudamiento y rentabilidad, con advertencias cuando faltan datos.
- Caja y bancos, terceros, adjuntos de comprobantes y movimientos.
- Cuentas por cobrar y pagar, documentos con vencimiento, abonos parciales e historial de aplicaciones.
- Conciliación bancaria mediante movimientos del extracto vinculados a líneas del mayor; el cierre exige coincidencia completa de saldos y movimientos, incluido el saldo inicial del extracto contra el mayor al día anterior al período.
- Obligaciones financieras, tabla de amortización mensual con conversión de tasa efectiva anual a mensual, aplicación de pagos de capital e intereses y cálculo de la porción corriente. La API puede preparar un comprobante borrador de reclasificación entre 2201 y 2103; requiere revisión y contabilización explícita.
- Reversión controlada de comprobantes contabilizados mediante un nuevo asiento de signo contrario y referencia explícita; se bloquea si el comprobante está vinculado a cartera, préstamos o conciliaciones.
- Presupuestos por cuenta contable y, opcionalmente, por ciclo productivo; comparación entre planeado y ejecución contabilizada.
- Integración Biofloc de solo lectura: ciclos, costos, inventario, kardex, biometrías, producción y trazabilidad.
- Distribución manual de gastos generales entre ciclos activos, sin duplicar registros fuente ni generar asientos automáticos.

## Motor financiero piscícola por ciclo y estanque

La vista financiera de cada ciclo separa tres fuentes que no deben sumarse sin conciliación:

1. **Costo operativo Biofloc:** snapshot de costos directos, consumo de inventario, alevinos, alimento e insumos.
2. **Gastos distribuidos:** gastos generales y de estanque asignados manualmente a ciclos compatibles, sin superar el valor del gasto original.
3. **Contabilidad:** costos, costo de ventas, ingresos y pagos que provienen de comprobantes contabilizados y vinculados al ciclo.

La vista ofrece acumulado desde siembra, detalle del mes seleccionado y proyección hasta cosecha. El costo causado y las salidas efectivas de caja/bancos se presentan por separado; los pagos se identifican por movimientos contabilizados en cuentas 1101/1102 vinculados al ciclo. La rentabilidad contable usa ingresos y costos contabilizados; el simulador gerencial de precios usa el costo operativo Biofloc y las distribuciones del ciclo, más presupuesto futuro únicamente cuando su cobertura llega continuamente a la fecha objetivo de cosecha.

El simulador permite introducir kg previstos y comparar precios de COP 9.000, 10.000, 11.000 y 12.000/kg, mostrando ingreso, utilidad/pérdida, margen, precio de equilibrio y retorno sobre costo. Estos resultados son escenarios, no ventas ni utilidades realizadas. El volumen debe ser informado o respaldado por datos de cosecha; no se inventa producción futura.

## Integridad contable y financiera
- Los importes se almacenan en NUMERIC con dos decimales.
- Los comprobantes contabilizados son inmutables; los ajustes deben conservar trazabilidad.
- Los documentos de cartera deben corresponder a comprobantes contabilizados y terceros coincidentes.
- Los abonos no pueden exceder el saldo del documento ni el valor disponible del comprobante.
- Las conciliaciones y aplicaciones de préstamos se vinculan a movimientos contabilizados.
- Las relaciones críticas están aisladas por empresa mediante claves foráneas compuestas.
- Los presupuestos activos quedan congelados; para modificarlos se crea una nueva versión.

## Migraciones Neon
Migraciones aplicadas en producción: 001–024, la versión suplementaria 009a y la 026:
1. Núcleo contable.
2. Integridad contable.
3. Autenticación.
4. Inmutabilidad de asientos contabilizados.
5. Registro de migraciones.
6. Espejos de integración Biofloc.
7. Clasificación de liquidez.
8. Distribución manual de gastos.
9. Idempotencia de eventos por empresa.
10. Documentos de cartera y aplicaciones de pagos.
11. Conciliación bancaria.
12. Integridad por empresa de coincidencias bancarias.
13. Presupuestos financieros.
14. Obligaciones financieras, amortización y aplicaciones de pagos.
15. Referencias explícitas y únicas para reversos contables.
16. Restricción única para impedir reutilizar comprobantes de egreso en aplicaciones de cuotas de préstamos.
17. Eliminación de la restricción redundante de 016, conservando el índice único equivalente creado en 014.
18. Metadatos de soportes adjuntos a comprobantes.
19. Fecha estimada de cosecha del ciclo espejo.
20. Rate limiting de autenticación compartido mediante PostgreSQL.
21. Tombstones para registros Biofloc ausentes de snapshots completos.
22. Metadatos de terceros y referencias externas de comprobantes.
23. Deduplicación de claves foráneas equivalentes a terceros.
24. Clasificación explícita de flujo de efectivo y cuenta de obligaciones financieras corrientes 2103.
26. Gestión segura de usuarios temporales, invitaciones de activación de un solo uso y rol `INTEGRATION_OPERATOR` de privilegios mínimos.

Las migraciones son explícitas; la API no modifica el esquema al iniciar. Revisar y verificar cada migración antes de ejecutarla en un entorno.

## Calidad
- GitHub Actions ejecuta compilación backend, pruebas backend, auditoría de dependencias frontend y build TypeScript/Vite.
- CI de la rama `feature/accounting-foundation`, commit funcional `821582a`: backend **188 pruebas aprobadas** con PostgreSQL efímero y migraciones; frontend build TypeScript/Vite aprobado, `npm audit` con 0 vulnerabilidades y 3 pruebas Playwright aprobadas.
- No se deben crear datos de prueba en la base productiva.
- Las pruebas funcionales autenticadas requieren terceros y comprobantes reales de prueba autorizados.

## Pendientes de validación y entrega
- E2E API y Web ya están LIVE en Render en el commit documental `1b5b146` (código funcional `9396b90`); el health check `/api/v1/health` respondió HTTP 200 después del despliegue. La pantalla de ciclos ya tiene prueba Playwright con respuestas BIOFLOC simuladas; falta revisar la pantalla con el espejo real tras la siguiente sincronización.
- Ejecutar una sincronización normal desde AquaConta después de desplegar el código actualizado. No requiere cambiar credenciales: sirve para inicializar los marcadores de tombstones incorporados después de la última sincronización exitosa y comprobar el estado actual del origen.
- Completar validación autenticada de los módulos de cartera, cuentas por pagar, préstamos, conciliación y cierre con datos de prueba aislados o movimientos reales autorizados. La base actual no contiene terceros, documentos de cartera, préstamos, conciliaciones ni presupuestos.
- Validar el flujo de efectivo con extractos bancarios reales o fixtures completos, especialmente operaciones mixtas y cuentas sin clasificación.
- Mantener bloqueada la reversión directa de comprobantes vinculados a auxiliares hasta definir un proceso trazable de reversión de esos documentos y sus aplicaciones.
- El cierre anual histórico de 2025 ya se valida en E2E; no ejecutar el cierre real de 2026 antes del 31 de diciembre y de completar la revisión de sus saldos.
- Completar la revisión visual/autenticada de todas las pantallas y permisos; Playwright cubre login, panel principal y vista financiera del ciclo con respuestas BIOFLOC simuladas, pero no todos los módulos ni la conexión visual con el espejo real.
- Obtener revisión contable profesional de las políticas de reconocimiento, inventario biológico, costo de ventas, flujo de efectivo y cierre anual antes de certificar los estados.

## Principios
- AquaConta conserva su propia contabilidad y base de datos.
- Biofloc ERP permanece como fuente operativa; su espejo no sustituye la contabilidad.
- No se inventan costos, ingresos, ventas, pagos ni movimientos.
- La partida doble debe estar balanceada antes de contabilizar.
- Los reportes se calculan a partir de comprobantes contabilizados.


### Porción corriente de préstamos

La API expone `GET /api/v1/financial-loans/current-portion?as_of_date=YYYY-MM-DD` para calcular, por préstamo y cuota, el capital pendiente con vencimiento hasta los próximos doce meses (incluye cuotas vencidas no pagadas). El cálculo descuenta las aplicaciones de capital ya registradas y no permite saldos negativos.

El endpoint GET es de consulta y conciliación. Además, `POST /api/v1/financial-loans/current-portion/reclassify?as_of_date=YYYY-MM-DD` prepara un comprobante `DRAFT` trazable entre 2201 y 2103, con período abierto, validación de saldos y referencia idempotente. El borrador no se contabiliza automáticamente: debe revisarse y publicarse desde Comprobantes. No hay préstamos reales en la base actual para validar el flujo operativo completo.

### Períodos y cierre anual

- Los usuarios con rol OWNER, ADMIN o ACCOUNTANT pueden crear períodos mensuales faltantes mediante `POST /api/v1/periods` con `year` y `month`. La creación no genera movimientos contables.
- `GET /api/v1/periods/annual-close-readiness/{year}` valida de forma no destructiva los doce períodos, su estado, los borradores, las cuentas patrimoniales y la existencia de un cierre previo.
- `POST /api/v1/periods/annual-close/{year}` está restringido a OWNER/ADMIN y solo puede ejecutarse después del 31 de diciembre. Exige enero–noviembre cerrados, diciembre abierto, ausencia de borradores, cuentas 3201/3301 activas, imputables y de naturaleza crédito, y ausencia de saldo previo en 3301. Genera un comprobante CLOSING con fecha 31 de diciembre, cancela las cuentas de resultados, traslada utilidad o pérdida a 3201 y cierra diciembre en una sola transacción.
- El cierre evita duplicados mediante la referencia `CIERRE-ANUAL-{year}`; una solicitud repetida después del cierre responde 409. No actualiza comprobantes históricos ni aplica migraciones automáticamente. Los cierres anuales no se revierten con el flujo ordinario de reversos: cualquier corrección requiere procedimiento contable controlado.
