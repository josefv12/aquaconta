# Integración BIOFLOC ERP ↔ AquaConta

## Propósito y dirección de datos

La integración es unidireccional:

- BIOFLOC ERP es el sistema de registro operativo.
- AquaConta consulta BIOFLOC por HTTP y conserva espejos locales para análisis financiero.
- AquaConta no crea, modifica ni elimina datos en BIOFLOC.
- La sincronización no genera comprobantes ni asientos contables. Un costo operativo sincronizado no equivale automáticamente a un gasto contable pagado.

## Autenticación

AquaConta usa una cuenta técnica de BIOFLOC con rol `INTEGRACION_AQUACONTA`. En BIOFLOC, el backend provisiona ese usuario al iniciar cuando están configuradas `AQUACONTA_INTEGRATION_EMAIL`, `AQUACONTA_INTEGRATION_NAME` y `AQUACONTA_INTEGRATION_PASSWORD`; exige una contraseña de al menos 32 caracteres. El rol debe permanecer limitado a consultas.

AquaConta requiere `BIOFLOC_BASE_URL`, `BIOFLOC_INTEGRATION_EMAIL`, `BIOFLOC_INTEGRATION_PASSWORD` y opcionalmente `BIOFLOC_TIMEOUT_SECONDS`. Nunca registrar valores de credenciales en el repositorio, logs, respuestas de API ni documentación.

Producción y pruebas deben usar cuentas y entornos separados. No copiar credenciales operativas de producción a staging. Para validar el recorrido real en staging se requiere una instancia/dataset BIOFLOC de pruebas y su propia cuenta técnica.

## Recursos consultados

La sincronización completa consulta estos recursos de solo lectura:

| Recurso | Endpoint |
|---|---|
| Lotes/ciclos | `GET /api/v1/lotes/` |
| Costos por lote | `GET /api/v1/lotes/{id}/costos` |
| Productos/unidades | `GET /api/v1/productos/stock` |
| Biometrías | `GET /api/v1/biometrias/` |
| Mortalidades | `GET /api/v1/mortalidades/` |
| Compras | `GET /api/v1/compras/` |
| Aplicaciones Biofloc | `GET /api/v1/aplicaciones-biofloc/` |
| Alimentaciones | `GET /api/v1/alimentaciones/` |
| Acondicionamientos | `GET /api/v1/acondicionamientos-biofloc-estanque/lote/{id}` |
| Kardex/movimientos | `GET /api/v1/movimientos-inventario/` |
| Categorías de gasto | `GET /api/v1/categorias-gasto/` |
| Gastos | `GET /api/v1/gastos/` |
| Cosechas | `GET /api/v1/cosechas/` |
| Ventas | `GET /api/v1/ventas/` |

Los endpoints de lista inspeccionados en BIOFLOC devuelven listas completas y no exponen paginación. La integración valida el tipo de respuesta, la forma de cada fila y la unicidad de los identificadores antes de aceptar un snapshot.

## Secuencia de sincronización

1. Crear una ejecución `RUNNING` en `integration_sync_runs`.
2. Adquirir un advisory lock por empresa para impedir ejecuciones completas simultáneas.
3. Autenticar contra BIOFLOC.
4. Leer todos los recursos operativos y los resúmenes de costo por lote antes de abrir la transacción de escritura del espejo.
5. Rechazar respuestas incompletas, mal formadas o con identificadores duplicados. Un resumen de costos inválido no se omite silenciosamente.
6. Upsert de ciclos y registros fuente usando claves únicas por empresa, entidad e identificador.
7. Marcar `last_seen_sync_run_id` y limpiar `source_missing_since` en filas que reaparecen.
8. Solo después de recibir y validar todos los snapshots completos, marcar como ausentes los registros que no llegaron en esta ejecución. No borrar filas históricas ni asignaciones.
9. Upsert de snapshots de costo por ciclo.
10. Marcar la ejecución `SUCCEEDED`, confirmar la transacción y liberar el lock.

Si falla una lectura remota o la validación, no se publica una sincronización exitosa ni se aplican tombstones. Se registra una ejecución `FAILED` con un resumen de error sanitizado.

## Idempotencia e integridad

- Los espejos se identifican por `(business_id, source_entity, source_id)`.
- Los ciclos usan un UUID determinista derivado del identificador del lote fuente.
- Los snapshots de costos se identifican por `(business_id, source_cycle_id)`.
- Repetir una sincronización actualiza las filas existentes; no duplica registros.
- Un registro ausente se marca como `source_missing_since`; nunca se elimina físicamente por una sincronización.
- Los gastos directos asociados a lote no se pueden distribuir otra vez.
- Las distribuciones manuales de gastos generales/de estanque no pueden superar el valor original.
- La sincronización no crea asientos contables.

## Endpoints de AquaConta

- `GET /api/v1/integrations/biofloc/status`: configuración, última ejecución, ciclos, snapshots y recuentos por entidad.
- `POST /api/v1/integrations/biofloc/sync`: sincronización completa; requiere OWNER, ADMIN o ACCOUNTANT.
- `GET /api/v1/integrations/biofloc/expenses`: gastos espejo y estado de distribución.
- `GET /api/v1/integrations/biofloc/inventory`: resumen de inventario espejo.
- `GET /api/v1/integrations/biofloc/inventory/valuation`: valoración informativa por promedio ponderado móvil.
- `GET /api/v1/integrations/biofloc/cycles/{id}/financial?month=YYYY-MM`: acumulado, mensual y proyección del ciclo.

## Criterios de aceptación de Fase 1 — estado revisado 20/12/2026

- [x] Cuenta técnica de solo lectura contemplada en BIOFLOC.
- [x] Contrato de recursos y rutas verificado contra el código de BIOFLOC.
- [x] Espejos, claves únicas e idempotencia por empresa/entidad/ID.
- [x] Tombstones implementados para snapshots completos; no se borran registros históricos.
- [x] Bloqueo distribuido por empresa para sincronizaciones simultáneas.
- [x] Lecturas HTTP y snapshots de costo antes de la transacción de escritura.
- [x] Validación estricta de listas, filas e identificadores duplicados.
- [x] Error remoto no publica éxito ni aplica tombstones.
- [x] La conexión existente ya ha completado 10 sincronizaciones autenticadas exitosas; la más reciente fue el 19/12/2026 a las 19:56 UTC. No es necesario crear otra infraestructura ni cambiar credenciales para mantener esa conexión.
- [x] Conciliación de los datos espejo disponibles: 706 registros, 1 ciclo y 1 snapshot de costos; no hay claves duplicadas.
- [x] Conciliación del costo directo del ciclo: COP 1.088.187,90 en el snapshot y el mismo importe en 332 salidas de inventario asociadas al ciclo.
- [x] Repeticiones históricas exitosas con conteos estables y claves únicas; no se observan duplicados.

### Pendientes concretos — revisión 21/12/2026
- [x] Ejecutar sincronización completa posterior a la migración 021 en la base principal de AquaConta.
- [x] Verificar que los 706 registros espejo tengan `last_seen_sync_run_id` y que no haya filas marcadas como ausentes.
- [x] Confirmar ejecuciones posteriores a la migración con estado `SUCCEEDED`; las últimas tres registradas finalizaron correctamente el 20/12/2026.
- [x] Prueba Playwright autenticada de la vista financiera del ciclo con respuestas BIOFLOC simuladas: verifica selección del ciclo activo, fecha de cosecha de origen y separación de costos operativos/contables.
- [ ] Verificar que el contador `records_read` de la versión desplegada coincida con las 706 filas fuente. La base conserva 706 filas espejo, mientras que las últimas ejecuciones registran 707 lecturas y 707 escrituras. El código de la rama actual cuenta cada fila una sola vez y tiene prueba unitaria, pero el servicio principal sigue desplegado desde el commit anterior a la corrección.
- [ ] Revisar visualmente la pantalla con el espejo real. La prueba E2E actual usa fixtures y el servicio E2E no tiene las credenciales de integración Biofloc; no se debe copiar credenciales productivas a ese entorno.

### Semántica de los contadores
`records_read` debe contar cada fila fuente una sola vez. `records_written` cuenta filas espejo más snapshots de costo. El estado observado en la base principal al 21/12/2026 es 706 filas espejo y 1 snapshot de costos, mientras que las últimas ejecuciones registran `records_read=707` y `records_written=707`. La diferencia de una lectura debe resolverse desplegando y verificando la versión actual que calcula el conteo desde las entidades validadas. No se debe alterar el historial para hacer coincidir artificialmente los números.

No se deben cambiar credenciales, URLs ni bases productivas para esta validación. Una sincronización normal desde AquaConta consulta BIOFLOC en solo lectura y actualiza exclusivamente los espejos y el historial de sincronización de AquaConta.

## Validación de datos espejo — 21/12/2026

La revisión de solo lectura de la rama principal Neon de AquaConta encontró:

- 706 registros espejo en 10 entidades: acondicionamientos, alimentación, aplicaciones Biofloc, biometrías, categorías de gasto, compras, lotes, mortalidades, movimientos de inventario y productos.
- 1 ciclo activo (`LT-0000-20261014`) y 1 snapshot de costos.
- Los 706 registros tienen `last_seen_sync_run_id` no nulo después de la migración 021.
- Cero registros con `source_missing_since` no nulo en las diez entidades.
- No hay claves duplicadas por empresa/entidad/ID según la auditoría previa.
- Las últimas tres ejecuciones de sincronización registradas en la base terminaron `SUCCEEDED`, con 707 lecturas y 707 escrituras.
- No hay filas de gastos, cosechas ni ventas en el espejo actual. Por tanto, no se deben inferir egresos pagados, ingresos ni rentabilidad realizada.
- El recuento 707/707 no coincide con las 706 filas fuente persistidas más un snapshot. Se registra como discrepancia pendiente del servicio desplegado, no como una diferencia de datos espejo.


### Conciliación del inventario y costo de ciclo

- 8 movimientos de entrada de inventario suman COP 3.750.000,00.
- 332 movimientos de salida asociados al ciclo suman COP 1.088.187,90.
- La valoración por promedio ponderado deja COP 2.661.812,10 en existencias.
- No se detectaron saldos negativos, unidades inconsistentes, cantidades inválidas ni diferencias entre el costo ponderado de salida y el costo directo del snapshot.
- La trazabilidad del ciclo se concilia por ciclo; movimientos sin lote de otros ciclos se informan aparte y no invalidan la conciliación de este ciclo.

El costo operativo de BIOFLOC y la valoración de inventario son información de gestión. No se convierten automáticamente en comprobantes ni en pagos.