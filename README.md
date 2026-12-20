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
- Libro mayor, balance de prueba, estado de resultados, balance general y flujo de efectivo con clasificación preliminar por naturaleza de las contrapartidas; los casos con múltiples contrapartidas requieren revisión.
- Indicadores de liquidez, endeudamiento y rentabilidad, con advertencias cuando faltan datos.
- Caja y bancos, terceros, adjuntos de comprobantes y movimientos.
- Cuentas por cobrar y pagar, documentos con vencimiento, abonos parciales e historial de aplicaciones.
- Conciliación bancaria mediante movimientos del extracto vinculados a líneas del mayor; el cierre exige coincidencia completa de saldos y movimientos, incluido el saldo inicial del extracto contra el mayor al día anterior al período.
- Obligaciones financieras, tabla de amortización mensual con conversión de tasa efectiva anual a mensual y aplicación de pagos de capital e intereses contra comprobantes contabilizados. La reclasificación contable de la porción corriente de la deuda sigue pendiente.
- Reversión controlada de comprobantes contabilizados mediante un nuevo asiento de signo contrario y referencia explícita; se bloquea si el comprobante está vinculado a cartera, préstamos o conciliaciones.
- Presupuestos por cuenta contable y, opcionalmente, por ciclo productivo; comparación entre planeado y ejecución contabilizada.
- Integración Biofloc de solo lectura: ciclos, costos, inventario, kardex, biometrías, producción y trazabilidad.
- Distribución manual de gastos generales entre ciclos activos, sin duplicar registros fuente ni generar asientos automáticos.

## Integridad contable y financiera
- Los importes se almacenan en NUMERIC con dos decimales.
- Los comprobantes contabilizados son inmutables; los ajustes deben conservar trazabilidad.
- Los documentos de cartera deben corresponder a comprobantes contabilizados y terceros coincidentes.
- Los abonos no pueden exceder el saldo del documento ni el valor disponible del comprobante.
- Las conciliaciones y aplicaciones de préstamos se vinculan a movimientos contabilizados.
- Las relaciones críticas están aisladas por empresa mediante claves foráneas compuestas.
- Los presupuestos activos quedan congelados; para modificarlos se crea una nueva versión.

## Migraciones Neon
Migraciones 001–018 (incluye la versión suplementaria 009a):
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
17. Eliminación de la restricción redundante de 016, conservando el índice único equivalente creado en 014.\n18. Metadatos de soportes adjuntos a comprobantes.

Las migraciones son explícitas; la API no modifica el esquema al iniciar. Revisar y verificar cada migración antes de ejecutarla en un entorno.

## Calidad
- GitHub Actions ejecuta compilación backend, pruebas backend, auditoría de dependencias frontend y build TypeScript/Vite.
- CI más reciente verificado antes de los últimos cambios de migración: backend y frontend aprobados; **118 pruebas backend**, auditoría npm y build TypeScript/Vite completados correctamente. Los cambios incluyen pruebas del runner, migraciones reproducibles para terceros y soportes, corrección de signos de cuentas contra en estado de resultados y balance, y controles de permisos/concurrencia.
- No se deben crear datos de prueba en la base productiva.
- Las pruebas funcionales autenticadas requieren terceros y comprobantes reales de prueba autorizados.

## Pendientes de validación y entrega
- Render sigue publicando el commit `7b62749`; la rama ya avanzó más allá de ese SHA. Confirmar el despliegue de la rama actual y comprobar salud de API y web después de cada publicación. El endpoint `/api/v1/health` ahora valida conexión a PostgreSQL; aún falta desplegar y verificar esa comprobación.
- Completar pruebas autenticadas de extremo a extremo con datos aislados para cartera, conciliación, presupuestos y préstamos; las pruebas unitarias no sustituyen esta validación.
- Completar pruebas de concurrencia para contabilización/cierre de períodos, sincronización Biofloc y aplicaciones de pagos.
- Verificar los informes contra extractos y soportes externos reales.
- Validar el flujo de reversos no vinculados y diseñar el proceso controlado para reversar documentos que tengan aplicaciones auxiliares; hoy esos casos se bloquean para proteger la trazabilidad.
- Validar el cierre anual con un ejercicio completo y autorizado, incluidos los comprobantes reales, la ecuación contable y el traslado de resultados.
- Implementar la reclasificación periódica de la porción corriente de obligaciones financieras (vencimientos de los próximos 12 meses) y contrastarla con el mayor.
- Reforzar el estado de flujo de efectivo para transacciones con múltiples contrapartidas, incorporar conciliación de efectivo inicial/final y validar su clasificación contra soportes reales.
- Añadir limitación/rate limiting al inicio de sesión y revisar política de intentos fallidos.
- Revisar controles de presupuestos activos superpuestos y consistencia de saldos presupuestados.
- Revisar flujos de cierre y control de periodos antes de uso productivo definitivo.

## Principios
- AquaConta conserva su propia contabilidad y base de datos.
- Biofloc ERP permanece como fuente operativa; su espejo no sustituye la contabilidad.
- No se inventan costos, ingresos, ventas, pagos ni movimientos.
- La partida doble debe estar balanceada antes de contabilizar.
- Los reportes se calculan a partir de comprobantes contabilizados.


### Porción corriente de préstamos

La API expone `GET /api/v1/financial-loans/current-portion?as_of_date=YYYY-MM-DD` para calcular, por préstamo y cuota, el capital pendiente con vencimiento hasta los próximos doce meses (incluye cuotas vencidas no pagadas). El cálculo descuenta las aplicaciones de capital ya registradas y no permite saldos negativos.

Este endpoint es una consulta auxiliar de presentación: **no crea asientos ni reclasifica el mayor**. La reclasificación contable formal sigue pendiente hasta implementar una cuenta corriente separada, un comprobante trazable e idempotente y su reversión/ajuste en períodos contables abiertos.

### Períodos y cierre anual

- Los usuarios con rol OWNER, ADMIN o ACCOUNTANT pueden crear períodos mensuales faltantes mediante `POST /api/v1/periods` con `year` y `month`. La creación no genera movimientos contables.
- `GET /api/v1/periods/annual-close-readiness/{year}` valida de forma no destructiva los doce períodos, su estado, los borradores, las cuentas patrimoniales y la existencia de un cierre previo.
- `POST /api/v1/periods/annual-close/{year}` está restringido a OWNER/ADMIN y solo puede ejecutarse después del 31 de diciembre. Exige enero–noviembre cerrados, diciembre abierto, ausencia de borradores, cuentas 3201/3301 activas, imputables y de naturaleza crédito, y ausencia de saldo previo en 3301. Genera un comprobante CLOSING con fecha 31 de diciembre, cancela las cuentas de resultados, traslada utilidad o pérdida a 3201 y cierra diciembre en una sola transacción.
- El cierre es idempotente por referencia `CIERRE-ANUAL-{year}`; no actualiza comprobantes históricos ni aplica migraciones automáticamente. Los cierres anuales no se revierten con el flujo ordinario de reversos: cualquier corrección requiere procedimiento contable controlado.
