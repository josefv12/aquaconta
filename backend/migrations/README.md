# Migraciones AquaConta

Las migraciones son exclusivas de AquaConta y se ejecutan explícitamente; la API no las aplica al iniciar.

1. Confirmar respaldo de Neon y apuntar DATABASE_URL al entorno correcto.
2. Revisar los SQL pendientes.
3. Ejecutar: `PYTHONPATH=backend python -m app.db.migrate`
4. Verificar `schema_migrations` y los objetos antes de desplegar código dependiente.

El ejecutor usa advisory lock transaccional, rechaza versiones duplicadas y registra cada migración en la misma transacción. Las ya registradas se omiten. No modifica ni elimina datos de negocio.

Historial: 001–005 núcleo contable; 006 espejos Biofloc; 007 clasificación de liquidez; 008 asignaciones manuales; 009 idempotencia de eventos; 009a registro de terceros (necesario antes de 010); 010 cartera documental y abonos; 011 conciliaciones bancarias; 012 refuerza la integridad de coincidencias bancarias por empresa; 013 presupuestos; 014 obligaciones financieras y amortización; 015 reversos contables; 016 restricción única para aplicaciones de cuotas; 017 elimina el índice redundante de 016; 018 metadatos de soportes adjuntos a comprobantes; 019 fecha estimada de cosecha espejada desde Biofloc. Las asignaciones Biofloc siguen sin generar asientos ni modificar la fuente.

La creación de períodos mensuales y el cierre anual se implementan en la API y no requieren una migración adicional. El cierre anual genera un comprobante contable inmutable y cierra diciembre en la misma transacción; verificar previamente el endpoint de disponibilidad y no ejecutar en producción sin respaldo y revisión del ejercicio.

- La creación de conciliaciones bloquea la fila de la cuenta de caja/bancos mientras valida períodos superpuestos, serializando solicitudes concurrentes para la misma cuenta.
\n\nLas versiones suplementarias con sufijo, como `009a`, se ordenan entre `009` y `010`. El registro de terceros y los metadatos de soportes ya existían en la base productiva, pero no estaban representados por archivos de migración; 009a y 018 incorporan esas definiciones al historial reproducible. En producción deben aplicarse/verificarse explícitamente y registrar su versión; no se han aplicado desde esta auditoría.\n

La migración 019 conserva por separado la fecha estimada de cosecha que expone Biofloc. Esa fecha se muestra como referencia de origen, pero AquaConta mantiene su objetivo financiero de 20 semanas; el cálculo de cobertura presupuestal no adopta automáticamente la estimación de seis meses de Biofloc. Una fecha real de cierre registrada prevalece sobre el objetivo de 20 semanas.
