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

## Criterios de aceptación de Fase 1

- [x] Cuenta técnica de solo lectura contemplada en BIOFLOC.
- [x] Contrato de recursos y rutas verificado contra el código de BIOFLOC.
- [x] Espejos, claves de idempotencia y tombstones en PostgreSQL.
- [x] Bloqueo distribuido por empresa para sincronizaciones simultáneas.
- [x] Lecturas HTTP y snapshots de costo antes de la transacción de escritura.
- [x] Validación estricta de listas, filas e identificadores duplicados.
- [x] Error remoto no publica éxito ni tombstones.
- [x] Pruebas automatizadas de validación de snapshots.
- [ ] Sincronización real autenticada contra una instancia BIOFLOC de pruebas aislada.
- [ ] Conciliación de cantidades por entidad y costos por lote con el reporte fuente.
- [ ] Repetición real de sincronización para demostrar idempotencia extremo a extremo.
- [ ] Verificación visual del estado y datos sincronizados en staging.

La fase no debe declararse aceptada integralmente hasta completar los cuatro últimos puntos con datos de prueba aislados. No usar credenciales productivas en staging ni ejecutar la prueba real sobre el entorno contable de producción como sustituto de staging.
