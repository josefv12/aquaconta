# Migraciones AquaConta

Las migraciones son exclusivas de AquaConta y se ejecutan explícitamente; la API no las aplica al iniciar.

1. Confirmar respaldo de Neon y apuntar DATABASE_URL al entorno correcto.
2. Revisar los SQL pendientes.
3. Ejecutar: PYTHONPATH=backend python -m app.db.migrate
4. Verificar schema_migrations y los objetos antes de desplegar código dependiente.

El ejecutor usa advisory lock transaccional, rechaza versiones duplicadas y registra cada migración en la misma transacción. Las ya registradas se omiten. No modifica ni elimina datos de negocio.

Historial: 001–005 núcleo contable; 006 espejos Biofloc; 007 reconciliación idempotente de clasificación de liquidez; 008 tabla local de asignaciones manuales. La 008 no crea asientos ni modifica Biofloc.
