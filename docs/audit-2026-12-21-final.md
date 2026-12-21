# Auditoría integral AquaConta — 21/12/2026

## Dictamen ejecutivo

AquaConta dispone de una implementación amplia y una integración BIOFLOC operativa comprobada históricamente. No se debe volver a solicitar configuración de credenciales ni afirmar que la integración está desconectada: la base principal registra sincronizaciones autenticadas exitosas. La aceptación integral todavía requiere cerrar la revisión visual del ciclo en el despliegue actual, validar flujos financieros completos en entorno aislado y obtener revisión profesional de políticas contables piscícolas.

Esta auditoría se basa en inspección de código de `feature/accounting-foundation`, resultados de GitHub Actions, estado de Render y consultas SQL de solo lectura a Neon. No se modificó la base principal, no se crearon transacciones sintéticas en ella y no se fusionó el PR.

## 1. Repositorio, CI y entrega

- Repositorio: `josefv12/aquaconta`.
- Rama auditada: `feature/accounting-foundation`.
- HEAD revisado: `6e7bf7652d4a0d9dd6fbb04bbeecc7596531ef49`.
- PR #1 abierto, Draft, mergeable, sin fusionar.
- 116 archivos cambiados; el PR reporta 568 commits, +11.803/-64.
- GitHub Actions run #1000, ID `50701374262`, completado con ambos jobs exitosos.
- Backend: 166 pruebas aprobadas, compileall correcto y migraciones aplicadas en PostgreSQL efímero de CI.
- Frontend: instalación, npm audit, build y 3 pruebas Playwright aprobados; npm audit informó 0 vulnerabilidades.
- Las pruebas backend incluyen un flujo E2E amplio en PostgreSQL efímero que cubre autenticación, comprobantes, reversos, cartera, pagos, préstamos, reclasificación corriente, presupuestos, conciliación, informes, sincronización simulada, asignaciones, tombstones, reaparición e idempotencia, e histórico de cierre anual 2025.
- Importante: la integración BIOFLOC dentro de ese E2E usa respuestas simuladas. La conexión real se acredita por los registros históricos de sincronización de Neon, no por esa prueba.

## 2. Render

- API E2E: `aquaconta-e2e-api-20261220`, servicio `srv-dck3o6mq1p3s738tlp10`.
- Deploy `dep-dckhqos0916s73dvon7g`, commit `6e7bf765`, estado LIVE verificado.
- Web E2E: `aquaconta-e2e-web-20261220`, servicio `srv-dck3o84s728c73a3vcj0`.
- Deploy `dep-dckhmcu1egvs73epjfh0`, commit `6e7bf765`, estado LIVE verificado.
- Render registró HTTP 200 en `GET /api/v1/health` para API E2E.
- No se desplegó producción.

La consulta de variables directas de Render no basta para concluir que faltan credenciales: pueden existir en grupos de entorno u otra configuración. Además, las sincronizaciones exitosas observadas demuestran que el mecanismo de autenticación ha funcionado. No solicitar cambios de credenciales sin evidencia de error actual.

## 3. Neon: esquema y aislamiento

Proyecto: `restless-scene-84850878`. Base: `aquaconta`.

Rama principal consultada en modo solo lectura: `br-hidden-hall-awx34z68`.

- Migraciones aplicadas: 001–024, incluida 009a.
- Entidades base: 1 empresa, 1 usuario, 1 membresía.
- Datos contables: 1 comprobante, 1 asiento y 2 líneas.
- Documentos financieros: 0.
- Préstamos: 0.
- Conciliaciones bancarias: 0.
- Presupuestos: 0.
- Datos espejo BIOFLOC: 706.
- Filas con claves duplicadas `(business_id, source_entity, source_id)`: 0.
- Filas sin `last_seen_sync_run_id`: 0.
- Tombstones activos: 0.
- Referencias de ciclo ausentes para biometrías, mortalidades, alimentación y aplicaciones: 0.
- Asientos publicados desbalanceados: 0.

Las tablas financieras vacías significan que el control de integridad estructural no equivale a una aceptación operativa basada en transacciones reales. La única contabilización existente no permite probar por sí sola los módulos auxiliares.

## 4. Integración BIOFLOC

Conteo de registros espejo por entidad:

| Entidad | Filas |
|---|---:|
| acondicionamientos_biofloc | 4 |
| alimentaciones | 67 |
| aplicaciones_biofloc | 260 |
| biometrias | 12 |
| categorias_gasto | 8 |
| compras | 3 |
| lotes | 1 |
| mortalidades | 3 |
| movimientos_inventario | 340 |
| productos | 8 |
| **Total** | **706** |

Historial en Neon: 13 ejecuciones SUCCEEDED y 7 FAILED. Las tres ejecuciones más recientes observadas terminaron SUCCEEDED; cada una registró 707 leídos y 707 escritos, sin resumen de error. La última terminó el 20/12/2026 a las 23:55:05 UTC.

Observación de contador: 707 leídos/escritos frente a 706 filas fuente persistidas. El contador de escritos incluye un snapshot de costo. Debe mantenerse una definición clara de `records_read` y `records_written`; no hay evidencia de duplicación o pérdida en las 706 filas persistidas.

La sincronización es de solo lectura frente a BIOFLOC. AquaConta guarda espejos locales y snapshots, y no genera asientos automáticamente por cada movimiento operativo.

## 5. Conciliación operativa del ciclo

Snapshot observado:

- Costo directo: COP 1.088.187,90.
- Alevinos: COP 330.000,00.
- Alimento: COP 353.636,50.
- Insumos Biofloc: COP 404.551,40.
- Otros costos directos: COP 0,00.
- 332 salidas de inventario asociadas al ciclo: COP 1.088.187,90.
- Diferencia entre costo trazado y snapshot: COP 0,00.
- 8 entradas de inventario: COP 3.750.000,00.
- Valor restante reportado: COP 2.661.812,10.

No hay gastos, cosechas ni ventas sincronizados en el snapshot actual. No se debe inferir utilidad, flujo de caja o costo definitivo por kg cosechado.

## 6. Código y controles revisados

### Integración y producción
- Login contra BIOFLOC, lectura de lotes y endpoints operativos, validación fail-closed de listas e IDs duplicados.
- Lectura de snapshots de costo antes de publicar la sincronización.
- Bloqueo advisory por empresa para evitar sincronizaciones simultáneas.
- Tombstones conservan historia cuando desaparece un registro fuente; la reaparición limpia el marcador.
- Separación de gastos directos de lote, gastos de estanque y gastos generales; distribuciones manuales limitadas al saldo disponible y al estanque correspondiente.
- Biomasa viva estimada a partir de población sembrada menos mortalidades/cosechas y última biometría.
- FCA se etiqueta como aparente y ajustada con estimaciones de biomasa retirada; no se presenta como FCA técnica definitiva.
- Kardex y promedio ponderado son informativos; no generan asientos.

### Contabilidad y finanzas
- Comprobantes en borrador, contabilización, partida doble, períodos, inmutabilidad y reversos trazables.
- Terceros, documentos por cobrar/pagar y aplicaciones parciales.
- Préstamos, amortización por tasa efectiva anual convertida a mensual, pagos y cálculo de porción corriente.
- Reclasificación corriente genera borrador para revisión explícita; no contabiliza automáticamente.
- Conciliación bancaria con emparejamiento de movimientos y validación de saldos.
- Presupuestos por cuenta y ciclo con controles de solapamiento.
- Reportes de balance de prueba, resultados, balance general, mayor, flujo e indicadores.
- Costos espejo de BIOFLOC y contabilidad publicada se mantienen separados para evitar doble contabilización.

## 7. Riesgos y aceptación pendiente

### P0 — Cierre funcional antes de producción
1. Verificar visualmente en el despliegue E2E actual la pantalla del ciclo con los 706 registros reales del espejo. La prueba Playwright de ciclos utiliza fixtures simulados.
2. Verificar que la selección del ciclo activo, biomasa, historia, trazabilidad de costo e información acumulada/mensual/proyectada se presenten coherentemente con el espejo.
3. Mantener la discrepancia de contador 707/706 documentada y cerrar su semántica.
4. Repetir pruebas financieras integrales en una base aislada dedicada, confirmando que los fixtures se limpian y no afectan Neon principal.
5. Revisar recuperación, respaldo y restauración del entorno antes de habilitar operación productiva ampliada.

### P1 — Validación financiera
- Cartera: documentos, abonos parciales, aplicaciones divididas, límites de saldo, doble envío, reversión coordinada.
- Cuentas por pagar: documentos, pagos parciales y saldos.
- Préstamos: desembolso, amortización, pago parcial, pago total, mora, redondeos y reclasificación corriente.
- Conciliación: extracto, movimientos mixtos, diferencias temporales, comisiones y cierre/reapertura.
- Presupuestos: solapamientos, variaciones, ejecución por ciclo y cobertura hasta cosecha.
- Flujo de efectivo: operaciones mixtas, clasificación explícita, no clasificados y conciliación de saldo inicial/final.

El E2E de CI ya cubre escenarios sintéticos importantes de estos flujos. La aceptación pendiente no significa que no existan pruebas; significa que todavía falta evidencia adicional sobre los bordes operativos y datos reales autorizados.

### P1 — Revisión contable especializada
Requiere validación profesional antes de certificar estados: inventario biológico, consumo de alimento e insumos, producción en proceso, cosecha, producto terminado, costo de ventas, activos/depreciación y tratamiento de financiación.

### P2 — Seguridad, mantenimiento y UX
- Reproducibilidad de dependencias y lockfiles.
- Análisis estático/lint y cobertura mínima de backend.
- Recuperación/cambio de contraseña y revisión de sesiones.
- Paginación y totales para listados extensos.
- Consultas N+1 en listados.
- Manejo uniforme de errores en frontend.
- Configuración y ayuda con flujos completos.
- Advertencias de UI por permisos, manteniendo backend como barrera de seguridad.

## 8. Protección de producción

Durante esta revisión:
- No se modificó la rama `main`.
- No se fusionó PR #1.
- No se alteraron credenciales.
- No se ejecutaron escrituras en Neon principal.
- No se insertaron movimientos contables ficticios.
- No se modificó BIOFLOC ERP.
- Los despliegues verificados corresponden únicamente a los servicios E2E.

## 9. Conclusión

La integración BIOFLOC está comprobada y no requiere reconfiguración por defecto. La infraestructura E2E está desplegada en el commit actual y CI está verde. El espejo operativo presenta consistencia de claves y conciliación de costo directo.

AquaConta no debe declararse aún como aceptación integral de producción porque faltan la comprobación visual autenticada del ciclo en el despliegue real, el cierre de pruebas de bordes financieros y la revisión de políticas contables piscícolas. El PR #1 permanece abierto y Draft hasta que esos criterios se documenten y aprueben.


## 10. Actualización de integridad de sincronización — 21/12/2026

Se añadió una barrera explícita para impedir que una sincronización se marque como exitosa cuando el número de registros fuente normalizados y escritos en el espejo no coincide:

- Una fila sin identificador al normalizarse provoca error HTTP 502 y revierte la transacción de sincronización.
- Antes de marcar `SUCCEEDED`, se verifica que los registros fuente escritos coincidan con los registros fuente leídos. Los snapshots de costo se contabilizan aparte en `records_written`.
- Se añadió una prueba unitaria que cubre la fila sin identificador.
- Commits: `baaaaf6d91533bc2bc50e22645b643e90f3446af` y `a76b24c876c72c7e6ceb1a2a7a149854f608b7d9`.
- GitHub Actions #1039 (ID `50811684371`) y #1041 (ID `50811697006`) completaron frontend y backend con éxito; instalación, npm audit, build, Playwright, migraciones, compileall y suite backend pasaron.

La diferencia histórica 707/706 sigue sin causa raíz demostrada. No se corrigieron manualmente sus contadores, no se repitió una sincronización sobre la base principal para alterar el histórico y no se hicieron escrituras manuales en Neon. La nueva barrera protege ejecuciones futuras; no demuestra por sí sola qué ocurrió en las ejecuciones históricas.

Los servicios E2E de Render todavía muestran como último deploy el commit `6e7bf765`, no los commits anteriores de esta corrección. La CI verde no equivale a despliegue ni a validación visual autenticada con datos reales. Producción permanece sin cambios.


## 11. Validación E2E en Render — 21/12/2026

Se publicaron los servicios E2E con el commit `33a5308835e89ea3758cfefcf01667868473b18c`:

- API `aquaconta-e2e-api-20261220`: deploy `dep-dckilnc0916s73e26j5g`, estado LIVE; Render registró `GET /api/v1/health` con HTTP 200. Este endpoint ejecuta `SELECT 1`, por lo que la conexión de base de datos E2E respondió correctamente.
- Web `aquaconta-e2e-web-20261220`: deploy `dep-dckilnu1egvs73esma60`, estado LIVE.
- CI del código de integración: runs #1039 y #1041, ambos con frontend y backend exitosos.

### Límite de la prueba real

La API E2E tiene configurada `BIOFLOC_BASE_URL`, pero no tiene `BIOFLOC_INTEGRATION_EMAIL` ni `BIOFLOC_INTEGRATION_PASSWORD`. Producción sí tiene esas variables. Por seguridad no se copiaron credenciales de producción al entorno de pruebas. Por tanto:

- [x] Despliegue API E2E y health check con DB.
- [x] Despliegue web E2E.
- [x] CI backend/frontend y Playwright con fixtures.
- [ ] Sincronización autenticada desde un BIOFLOC staging con cuenta técnica independiente.
- [ ] Validación de la pantalla del ciclo con datos espejo reales de staging.

La prueba autenticada real requiere una cuenta técnica de Biofloc staging independiente y sus credenciales configuradas en Render E2E. No se deben reutilizar secretos productivos.

### Liberación

El PR #1 se marcó como Ready for review, ya no está en Draft. Se mantiene sin fusionar hasta completar el recorrido autenticado de staging y confirmar la aceptación funcional. Los servicios productivos permanecen sin cambios; no se ha desplegado este commit en producción.


## 12. Diagnóstico por entidad y despliegue E2E de la última corrección — 21/12/2026

Se amplió la barrera de integridad para identificar el recurso fuente que pudiera perder registros:

- El backend compara recuentos leídos y escritos por cada entidad y devuelve el detalle del recurso y su diferencia si la sincronización no cuadra.
- Se añadieron pruebas para los escenarios de coincidencia y de pérdida de una fila en una entidad.
- Commits: `c363d2e8b090a63b4ea15f0277608d8f981904a1` y `607cc0b64d9dd85d3697e893e356456a4ae24a05`.
- GitHub Actions #1047 (ID `50812742881`) y #1048 (ID `50812747832`): frontend y backend SUCCESS; compilación, migraciones, pytest, npm audit, build y Playwright aprobados.
- Render E2E API deploy `dep-dckin9l6e07s73875r30` y web deploy `dep-dckina40916s73e2cas0`: ambos LIVE en el commit `607cc0b`. La API volvió a registrar HTTP 200 en `GET /api/v1/health`, que valida la conexión DB mediante `SELECT 1`.

Sigue pendiente la prueba de sincronización autenticada desde BIOFLOC staging: la API E2E no dispone de usuario/contraseña técnica y no se copiarán secretos de producción. El PR #1 permanece Ready for review, sin fusionar. Producción sigue sin desplegar esta versión.


## Actualización del motor financiero y rentabilidad — 21/12/2026

Se completó una ampliación del recorrido financiero por ciclo:

- La respuesta financiera del ciclo distingue ahora el costo contabilizado de las salidas efectivas de caja/bancos vinculadas al ciclo. El pago se calcula con movimientos contabilizados en las cuentas 1101/1102 y se expone como `accounting_cash_paid`; no se confunde costo causado con dinero pagado.
- La pantalla financiera muestra esa separación explícitamente.
- Se incorporó un simulador de rentabilidad y precios por ciclo con volumen editable, precio editable y escenarios de COP 9.000, 10.000, 11.000 y 12.000/kg. Calcula ingreso, utilidad/pérdida, margen, retorno sobre costo, precio de equilibrio y kg de punto de equilibrio.
- El volumen se precarga con kg cosechados cuando existen; si no existen, usa la biomasa viva estimada como referencia editable y la interfaz advierte que no es venta confirmada.
- La base de costo del simulador mantiene separados los costos operativos Biofloc y los asientos contables. Agrega presupuesto futuro disponible únicamente si la cobertura activa es continua hasta la fecha objetivo de cosecha.
- README actualizado con reglas de interpretación y límites para no inventar ventas ni utilidades.
- Pruebas backend ampliadas para comprobar que los pagos de caja/bancos se presentan separados de los costos.

Commits de esta ampliación: `99ac6a16`, `3418c8ed`, `580898be`, `41bc0c2b`, `94d2b075`, `5a5d01e4`.

GitHub Actions run #1057 y #1058 (commit `41bc0c2b`) finalizaron con backend y frontend SUCCESS. La validación de la última ampliación de precarga de biomasa está en curso; no se declara todavía aprobada hasta que termine CI.


## Addendum de verificación de producción — 21/12/2026

Este addendum prevalece sobre cualquier estado histórico anterior de este documento que mencione PR abierto, rama sin fusionar o producción no desplegada.

### Estado actual comprobado
- La rama `main` contiene el commit funcional/documental `cf9d945a0a68eb68caf4af2704239bd449b6b329`; PR #1 fue fusionado.
- GitHub Actions run #1063 (ID `50832760382`) terminó SUCCESS. Job backend: compilación y migraciones de PostgreSQL efímero correctas, **169 pruebas aprobadas**. Job frontend: `npm audit`, build y browser smoke tests Playwright correctos.
- Render producción API `srv-dchdatuk1f9s73a1ia6g`: deploy `dep-dckk8f2fngtc7395udog`, LIVE, commit `cf9d945a0a68eb68caf4af2704239bd449b6b329`.
- Render producción Web `srv-dchikdmq1p3s73clst30`: deploy `dep-dckk8ftbedkc73b074pg`, LIVE, mismo commit.
- Neon producción: 706 filas en `biofloc_source_records`, distribuidas en 10 entidades; 1 ciclo espejo; 1 snapshot de costos; 0 filas con `source_missing_since`.
- Las últimas sincronizaciones exitosas registran `records_read=707` y `records_written=707`. El código cuenta 706 filas fuente y un snapshot de costo por separado dentro de los escritos. La diferencia no indica una fila fuente faltante: `records_written` incluye el snapshot adicional.

### Alcance real y límites pendientes
- El espejo actual tiene filas en acondicionamientos Biofloc, alimentación, aplicaciones Biofloc, biometrías, categorías de gasto, compras, lotes, mortalidades, movimientos de inventario y productos. No tiene filas observadas en gastos, cosechas ni ventas; no se puede afirmar que esos flujos estén operando con movimientos reales.
- La CI valida flujos financieros con una base PostgreSQL efímera. La base productiva no tiene documentos de cartera, préstamos, conciliaciones ni presupuestos, por lo que esos módulos no han sido aceptados con transacciones reales de negocio.
- Las pruebas Playwright de integración Biofloc usan fixtures; no prueban una sesión autenticada completa contra el espejo real de producción.
- No se han creado transacciones sintéticas en la base productiva.
- La aceptación profesional de políticas contables piscícolas requiere revisión de un contador competente. No se debe presentar la aplicación como certificada contablemente sin esa revisión.

### Resultado
La entrega técnica está desplegada y la CI actual está verde. La aceptación operativa integral con datos reales y la certificación de políticas contables permanecen condicionadas a datos fuente y revisión profesional; no deben marcarse como terminadas por inferencia.
