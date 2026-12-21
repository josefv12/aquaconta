# Migraciones AquaConta

Las migraciones son exclusivas de AquaConta y se ejecutan explícitamente; la API no las aplica al iniciar.

## Procedimiento seguro

1. Confirmar respaldo de Neon y apuntar `DATABASE_URL` al entorno correcto.
2. Revisar los archivos SQL pendientes y comparar el esquema actual.
3. Ejecutar: `PYTHONPATH=backend python -m app.db.migrate`.
4. Verificar `schema_migrations` y los objetos antes de desplegar código dependiente.
5. No ejecutar pruebas que creen movimientos contables en la base productiva.

El ejecutor usa un advisory lock transaccional, rechaza versiones duplicadas y registra cada migración en la misma transacción. Las migraciones ya registradas se omiten. No modifica ni elimina datos de negocio.

## Historial versionado

001–005 núcleo contable; 006 espejos Biofloc; 007 clasificación de liquidez; 008 asignaciones manuales; 009 idempotencia de eventos; 009a registro de terceros (necesario antes de 010); 010 cartera documental y abonos; 011 conciliaciones bancarias; 012 integridad de coincidencias bancarias por empresa; 013 presupuestos; 014 obligaciones financieras y amortización; 015 reversos contables; 016 restricción única para aplicaciones de cuotas; 017 elimina el índice redundante de 016; 018 metadatos de soportes adjuntos a comprobantes; 019 fecha estimada de cosecha espejada desde Biofloc; 020 rate limiting distribuido de autenticación por hash de correo en PostgreSQL; 021 tombstones para registros espejo ausentes en snapshots completos de Biofloc; 022 metadatos de tercero y referencia externa en comprobantes; 023 elimina una FK redundante de tercero cuando ya existe el nombre legado equivalente; 024 clasifica explícitamente las cuentas por actividad de flujo de efectivo y agrega la cuenta 2103 de obligaciones financieras corrientes; 026 administración segura de usuarios e invitaciones temporales y permisos del operador de integración.

Las versiones suplementarias con sufijo, como `009a`, se ordenan entre `009` y `010`. La creación de períodos mensuales y el cierre anual se implementan en la API y no requieren una migración adicional. El cierre anual genera un comprobante contable inmutable y cierra diciembre en la misma transacción; verificar previamente el endpoint de disponibilidad y no ejecutarlo en producción sin respaldo y revisión del ejercicio.

### Numeración de migraciones

La versión `025` no tiene archivo SQL en la rama `feature/accounting-foundation` ni registro en la tabla productiva `schema_migrations`. No es una migración pendiente ni se debe crear una migración vacía para completar la secuencia. La versión siguiente disponible después de `026` es `027`. La verificación productiva del 21 de diciembre de 2026 encontró 26 versiones aplicadas: `001`–`024` (incluida `009a`) y `026`.

## Estado de Neon productivo — 20 de diciembre de 2026

Las migraciones suplementarias `009a`, `018` y `019` fueron aplicadas en una sola transacción a la rama principal de Neon después de crear el respaldo `aquaconta-preprod-backup-20261220` (`br-hidden-hat-aw29crb8`). La verificación posterior confirmó 24 versiones registradas (001–024, incluyendo 009a), las restricciones e índices de terceros y soportes, y la columna `production_cycles_mirror.estimated_harvest_date`.

Los registros contables y los 706 registros espejo observados se conservaron. No se crearon asientos, pagos, préstamos, conciliaciones ni cierres ficticios. La tabla de soportes conservó sus dos filas existentes. La migración 022 completa la cadena reproducible para `third_party_id` y `external_reference` de comprobantes, columnas requeridas por el modelo y que estaban presentes en el entorno productivo pero faltaban en el bootstrap limpio. La 023 evita conservar dos claves foráneas equivalentes en bases que ya tenían la restricción con nombre legado. La 024 agregó clasificación de flujo de efectivo y la cuenta 2103 de obligaciones financieras corrientes; fue aplicada y verificada después de crear el respaldo aquaconta-pre-024-backup-20261220 (br-rapid-shape-awhxdfbo). La aplicación de estas migraciones no equivale a una certificación contable ni sustituye las pruebas E2E autenticadas.

## Reglas de integración Biofloc

Las asignaciones Biofloc no generan asientos ni modifican el sistema fuente. La migración 019 conserva por separado la fecha estimada de cosecha que expone Biofloc. Esa fecha se muestra como referencia de origen, pero AquaConta mantiene su objetivo financiero de 20 semanas; el cálculo de cobertura presupuestal no adopta automáticamente la estimación de seis meses de Biofloc. Una fecha real de cierre registrada prevalece sobre el objetivo de 20 semanas.

La sincronización no inventa paginación cuando los endpoints de origen no la ofrecen. Las bajas o ausencias en snapshots completos se registran mediante tombstones: se conserva la fila espejo y su relación histórica, se marca `source_missing_since` y se limpia esa marca si el registro reaparece. No se eliminan asignaciones ni movimientos contables. Los registros solo se marcan ausentes después de completar todas las lecturas remotas y aplicar el snapshot.

## Migración 024 — clasificación de flujo y deuda corriente

La migración 024 agrega `cash_flow_activity` al plan de cuentas (`OPERATING`, `INVESTING`, `FINANCING`), asigna una clasificación inicial por naturaleza/código y crea la cuenta 2103 de obligaciones financieras corrientes por empresa. Las cuentas creadas posteriormente deben indicar actividad de flujo de efectivo explícita. Los comprobantes con contrapartidas de varias actividades no se reparten proporcionalmente: el informe los conserva como no clasificados y solicita revisión.

## Estado de migración 024 — 20 de diciembre de 2026

La migración 024 también fue aplicada en staging (br-plain-truth-awzbphee) y producción (br-hidden-hall-awx34z68). Verificación en ambos entornos: versión 024 registrada, columna chart_of_accounts.cash_flow_activity presente, una cuenta 2103 por empresa y cero cuentas sin clasificación. En producción se confirmó que permanecen 1 empresa, 1 usuario, 1 comprobante, 1 asiento, 2 líneas contables y 706 registros espejo Biofloc; no se crearon movimientos financieros. El respaldo pre-024 conserva la versión 023 y los mismos recuentos anteriores.

## Estado de migración 026 — 21 de diciembre de 2026

La migración 026 `secure_user_management` está registrada en Neon productivo. La rama de trabajo contiene la migración y la suite de CI ejecuta el bootstrap y las migraciones versionadas en PostgreSQL efímero antes de probar la API. La versión 026 agrega administración de usuarios con invitaciones temporales y controles para el rol de integración; no requiere crear terceros ni movimientos contables de negocio.
