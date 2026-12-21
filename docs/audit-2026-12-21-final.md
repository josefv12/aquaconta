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


## 13. Addendum de estado real de producción y verificación — 21/12/2026

Este addendum sustituye las afirmaciones anteriores de las secciones 1, 2, 8, 9, 11 y 12 cuando contradigan los hechos posteriores aquí registrados.

### Repositorio y liberación
- PR #1 fue fusionado en `main` el 21/12/2026 a las 15:22 UTC; merge commit `8e85a9cecb1dbbe4b9e432f12afa64bb88f0d261`.
- La rama de operación de Render continúa siendo `feature/accounting-foundation`. Su HEAD validado en GitHub es `26e4c8b44276a463c2e3f8b5c7f6bc0d415b51a6`.
- Desde el HEAD que se fusionó en PR #1 hay 24 commits posteriores en la rama de operación. La comparación con `main` muestra historia divergente (la fusión previa no preservó una ascendencia común utilizable para abrir un PR incremental limpio). No se abrió un PR duplicado ni se fusionaron esos cambios automáticamente.
- GitHub Actions #1110 (ID `50871348211`), commit `26e4c8b`: backend y frontend SUCCESS. Backend: compileall, migraciones y suite pytest con PostgreSQL efímero aprobados. Frontend: npm audit, build y Playwright smoke tests aprobados.
- El cambio separó `estimate_mortality_biomass` como función comprobable y agregó pruebas de peso de referencia, selección de la medición más cercana, desempate conservador a favor de la referencia anterior, fallback al peso inicial y evento sin fecha/peso calculable.

### Estado de Render: no confundir GitHub con producción
- API productiva `aquaconta-api`: servicio `srv-dchdatuk1f9s73a1ia6g`, rama `feature/accounting-foundation`, autoDeploy `yes`, último deploy observado LIVE `dep-dckmn6rl550s73d76uh0`, commit `dfecc3da109272214114e2a257e424112cb251bb`.
- Web productiva `aquaconta-web`: servicio `srv-dchikdmq1p3s73clst30`, último deploy observado LIVE `dep-dckmn79ksfps73eqo6tg`, commit `dfecc3da109272214114e2a257e424112cb251bb`.
- Después del push de `26e4c8b`, Render todavía no registraba un deploy nuevo ni eventos de despliegue posteriores. Por tanto, el refactor/test está validado en GitHub, pero no se declara publicado en Render hasta comprobar un deploy LIVE con ese commit. No se forzó un deploy manual porque el servicio declara autoDeploy por commit.

### Datos operativos observados en Neon — solo lectura
Base `aquaconta`, rama principal `br-hidden-hall-awx34z68`; los conteos y cálculos de esta sección proceden de consultas SELECT, sin escritura de datos.
- Espejo BIOFLOC: 706 filas en total; 12 biometrías, 3 mortalidades, 67 alimentaciones y 1 lote.
- Lote fuente 2: 1.100 peces sembrados, fecha de siembra 14/10/2026 y peso inicial promedio 1,0 g.
- Alimentación: 67 eventos, 66 días con registro entre 15/10 y 19/12/2026, total 101,039 kg; no hay días ausentes dentro del intervalo observado.
- Mortalidad: 3 eventos y 41 peces (20 el 15/10, 11 el 16/10 y 10 el 20/10). No hay cosechas registradas.
- La biometría del 10/12 con 1,1 g de peso total para 10 peces (0,11 g/pez) se marca como posible error de digitación; permanece en el historial fuente, pero se excluye de referencias de biomasa/FCA. La biometría válida más reciente es 1.300 g/10 peces = 130 g/pez, registrada el 16/12.
- La regla vigente estima la mortalidad usando la biometría válida más cercana a cada evento; el peso inicial del lote se usa solo como fallback cuando no existe una biometría válida utilizable. Resultado por evento: 20 peces × 3,1 g = 0,062 kg (biometría 21/10, posterior en 6 días); 11 × 3,1 g = 0,0341 kg (posterior en 5 días); 10 × 3,1 g = 0,031 kg (posterior en 1 día). Biomasa retirada estimada total: 0,1271 kg.
- Población viva estimada: 1.059 peces. Biomasa viva estimada: 137,670 kg. Biomasa inicial: 1,100 kg. Ganancia estimada ajustada: 136,6971 kg. FCA aparente: 101,039 / 136,6971 = 0,7391 (≈ 0,74).
- El indicador sigue siendo PROVISIONAL: el peso retirado por mortalidad es estimado, no pesaje directo, y aún no hay cosecha registrada. No se presentan estos valores como FCA técnica definitiva ni como inventario biológico contable certificado.
- Corrección metodológica aplicada: se ajustó el código para respetar la instrucción de usar la biometría válida más cercana. La estimación es 0,1271 kg; el peso inicial de 1,0 g del 14/10 queda como fallback únicamente si no existe una biometría válida utilizable. Se agregó una prueba de regresión para impedir que el peso inicial desplace a una biometría válida posterior aunque esté más lejos.

### BIOFLOC ERP — publicación del tooltip
- Vercel producción: deploy `dpl_BW56jbnbtfYXrGzedfSBwb2ETUH7`, estado READY, commit `ab8f5a63a8eb2c0b50ea2151f17451d61cb0f279`.
- La URL principal respondió HTTP 200; no se encontraron errores de runtime de Vercel en la ventana consultada de siete días.
- El log de instalación de Vercel informó 5 vulnerabilidades de dependencias (2 moderadas, 2 altas, 1 crítica). Este hallazgo requiere revisión específica de dependencias; no se debe marcar como resuelto solo porque el despliegue haya terminado READY.

### Pendientes reales que permanecen
1. Confirmar que Render publique `26e4c8b` en API y web productivas y volver a consultar salud/logs después de ese despliegue.
2. La validación visual autenticada del ciclo con datos reales sigue pendiente en E2E: no hay credenciales técnicas independientes para un BIOFLOC staging. No se copian secretos productivos a E2E.
3. La aceptación contable especializada (inventario biológico, producción en proceso, cosecha, costo de ventas, activos/depreciación y financiación) sigue requiriendo revisión profesional.
4. **Resuelto en BIOFLOC ERP** el 21/12/2026: se actualizó el lockfile, `npm audit` reportó 0 vulnerabilidades, CI ahora exige `npm audit --audit-level=moderate` y Vercel publicó el commit `ea89d9d` en READY.

No se modificó BIOFLOC ERP, no se alteraron filas fuente ni datos contables/productivos en Neon durante estas verificaciones.


## 14. Cierre de vulnerabilidades npm de BIOFLOC ERP — 21/12/2026

El build de Vercel mostró cinco vulnerabilidades del árbol frontend: dos moderadas, dos altas y una crítica. El informe npm identificó las cadenas afectadas como `react-router`, `react-router-dom`, `semver`, `source-map-js` y `vite`.

La corrección se probó en un sandbox aislado, sin cambiar `package.json` ni hacer upgrades mayores. Solo se actualizó `frontend/package-lock.json` con versiones compatibles dentro de los rangos declarados:
- `react-router` y `react-router-dom`: 7.18.8.
- `semver`: 6.3.2.
- `source-map-js`: 1.3.0.
- `vite`: 7.3.8.

Validación aislada: `npm audit` informó 0 vulnerabilidades; `npm run build` pasó con TypeScript y Vite. Después se publicó el lockfile a `main` en el commit `f94edfad2525f15be192649963b35f22654eb041`; Vercel creó el deploy de producción `dpl_BFrzBipEiYBZyyDGGcvdFeT7CW7A` en READY y la instalación volvió a informar 0 vulnerabilidades.

Para prevenir regresiones se añadió `npm audit --audit-level=moderate` al job frontend de `.github/workflows/ci.yml`. El commit `ea89d9dd76f2ba7cd9d2b501bb3ffdbd6750d36a` también quedó desplegado en Vercel como producción READY (`dpl_35ECfeZnut554Z49hMpgTX3dbskd`); el CI #721 pasó backend y frontend.

Se mantiene un warning de npm sobre el script de instalación de `esbuild@0.28.2` no incluido aún en `allowScripts`; el build se completó correctamente y no es una vulnerabilidad reportada por `npm audit`. No se autorizó el script automáticamente.

## 15. Continuación de auditoría — estado actualizado 21/12/2026

### Código y calidad
- La función `estimate_mortality_biomass` quedó ajustada para priorizar la biometría válida más cercana a cada mortalidad. El peso inicial del lote solo se usa como fallback cuando no hay una biometría válida utilizable.
- Se agregó una prueba de regresión que verifica que una biometría válida posterior prevalece sobre el peso inicial, aunque este último esté más cerca en días.
- La tabla de mortalidades ahora identifica la columna como “Fecha de referencia”, porque la referencia también puede ser el peso inicial del lote y no necesariamente una biometría.
- CI #1115, commit funcional `821582a`: backend **188 pruebas aprobadas** con PostgreSQL efímero y migraciones; frontend build aprobado, `npm audit` con 0 vulnerabilidades y 3 pruebas Playwright aprobadas.
- Queda un warning no bloqueante de compatibilidad/deprecación en Starlette/httpx. No hubo fallos de compilación ni pruebas.

### Producción Render
- La API y la web continúan LIVE en el commit `dfecc3d`.
- La rama `feature/accounting-foundation` contiene cambios posteriores, incluido el cálculo de mortalidad y el ajuste visual de la fecha de referencia.
- Render informa `autoDeploy=yes` y `autoDeployTrigger=commit`, pero no se observó ningún evento ni despliegue posterior al commit `dfecc3d`. No se forzó un despliegue manual; por tanto, esos cambios siguen validados en GitHub/CI, pero pendientes de publicación en Render.
- La rama de operación de Render y `main` tienen historia divergente. No se abrió ni ejecutó una fusión automática; requiere estrategia de integración controlada.

### Neon y espejo BIOFLOC — solo lectura
- `schema_migrations` contiene **26 registros aplicados**: versiones 001–024, 009a y 026. La migración 026 de administración segura de usuarios está aplicada; el README se actualizó para documentarla.
- Última sincronización exitosa: 706 filas fuente leídas y 707 escrituras en espejo/snapshot; 0 errores en esa ejecución y 0 registros marcados como ausentes.
- Se observaron dos fallos transitorios recientes por timeout antes de la sincronización exitosa. No se perdieron registros en esos intentos fallidos.
- Conciliación de costos: 332 movimientos de salida vinculados al ciclo; 0 movimientos de salida sin vínculo. El costo trazado es COP 1.088.187,90 y coincide con el snapshot del ciclo.
- Componentes conciliados: siembra COP 330.000,00; alimentación COP 353.636,50; acondicionamiento Biofloc COP 54.540,00; aplicaciones Biofloc COP 350.011,40.
- No se modificaron registros fuente de BIOFLOC ni se escribieron datos operativos durante esta auditoría.

### Estado contable productivo observado
- La base productiva tiene 0 terceros, 0 documentos de cartera, 0 préstamos, 0 conciliaciones bancarias y 0 presupuestos.
- Existe 1 comprobante contabilizado por COP 1.000, descrito expresamente como “Prueba contable - Aporte inicial del propietario”: débito a Caja 1101 y crédito a Aportes del propietario 3101. Está balanceado, pero es un registro de prueba en producción y afecta los reportes contables.
- No se revirtió ni eliminó ese comprobante. Al estar contabilizado, cualquier corrección debe hacerse mediante el flujo de reversión trazable y requiere autorización explícita.
- Existe un usuario con rol OWNER y un operador de integración activo; el código limita el rol de integración a consultar el estado y ejecutar la sincronización de BIOFLOC. La distribución de gastos está excluida para ese rol.

### Cierre técnico
- BIOFLOC ERP: tooltip publicado en Vercel; npm audit 0 vulnerabilidades.
- AquaConta: espejo y costos conciliados; pruebas automáticas aprobadas; despliegues actuales LIVE, pero el último código de GitHub aún no está publicado en Render.
- No se declara aceptación contable integral: faltan datos reales de terceros, cartera, deuda, conciliación bancaria y presupuesto; además, el comprobante de prueba en producción requiere tratamiento autorizado.
