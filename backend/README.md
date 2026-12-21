# Backend AquaConta

API financiera y contable construida con FastAPI, SQLAlchemy 2 y PostgreSQL (Neon en el despliegue).

## Desarrollo
Desde la raíz del repositorio:

```bash
pip install -r backend/requirements.txt
PYTHONPATH=backend uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Configura las variables de entorno descritas en `.env.example`. La API utiliza `DATABASE_URL`; la autenticación requiere `JWT_SECRET_KEY` de al menos 32 caracteres. El bootstrap inicial requiere `BOOTSTRAP_SECRET`.

## Migraciones
Las migraciones SQL están en `backend/migrations` y se aplican explícitamente; la API no modifica el esquema al iniciar. Verifica el entorno y el estado de `schema_migrations` antes de ejecutar el runner. No ejecutes migraciones contra producción sin respaldo, revisión y autorización.

## Pruebas
```bash
PYTHONPATH=backend pytest -q backend/tests
python -m compileall -q backend/app
```

Los tests actuales son principalmente unitarios y de lógica de dominio. No sustituyen pruebas integrales autenticadas contra una base aislada ni validación contable con soportes reales.

## Módulos
Autenticación y membresías, plan de cuentas, comprobantes y partida doble, períodos y cierre anual, reportes, caja/bancos, conciliaciones, terceros, cartera, documentos, préstamos, presupuestos e integración Biofloc de solo lectura.
