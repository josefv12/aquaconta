# Migraciones AquaConta

Las migraciones son exclusivas de AquaConta y se ejecutan explícitamente; la API no las aplica al iniciar.

1. Confirmar respaldo de Neon y apuntar DATABASE_URL al entorno correcto.
2. Revisar los SQL pendientes.
3. Ejecutar: `PYTHONPATH=backend python -m app.db.migrate`
4. Verificar `schema_migrations` y los objetos antes de desplegar código dependiente.

El ejecutor usa advisory lock transaccional, rechaza versiones duplicadas y registra cada migración en la misma transacción. Las ya registradas se omiten. No modifica ni elimina datos de negocio.

Historial: 001–005 núcleo contable; 006 espejos Biofloc; 007 clasificación de liquidez; 008 asignaciones manuales; 009 idempotencia de eventos; 010 cartera documental y abonos; 011 conciliaciones bancarias; 012 refuerza la integridad de coincidencias bancarias por empresa a nivel de base de datos; 013 incorpora presupuestos por cuenta y ciclo, con comparación de ejecución contable; 014 registra obligaciones financieras, amortización y aplicaciones de pagos; 015 incorpora referencias explícitas y únicas para reversos contables; 016 impide reutilizar un comprobante de egreso en más de una aplicación de cuota; 017 elimina el índice redundante agregado en 016 y conserva el índice único equivalente creado en 014. Las asignaciones Biofloc siguen sin generar asientos ni modificar la fuente.

La creación de períodos mensuales y el cierre anual se implementan en la API y no requieren una migración adicional. El cierre anual genera un comprobante contable inmutable y cierra diciembre en la misma transacción; verificar previamente el endpoint de disponibilidad y no ejecutar en producción sin respaldo y revisión del ejercicio.

- La creación de conciliaciones bloquea la fila de la cuenta de caja/bancos mientras valida períodos superpuestos, serializando solicitudes concurrentes para la misma cuenta.
