# AquaConta

Sistema web financiero y contable interno para una operación piscícola. AquaConta mantiene su propia base de datos y se integra de forma unidireccional con Biofloc ERP.

## Stack
- Frontend: React + TypeScript + Vite
- Backend: FastAPI + SQLAlchemy 2
- Base de datos: PostgreSQL (Neon compatible)
- Moneda: COP | Zona horaria: America/Bogota

## Estado del proyecto
**Fundación v0.1.0.** Incluye una interfaz inicial, API de salud y migración base para el núcleo contable. No contiene todavía el motor contable completo ni una conexión activa a Biofloc.

## Inicio local

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

- Frontend: http://localhost:5173
- API docs: http://localhost:8000/docs
- API health: http://localhost:8000/api/v1/health

Copia `.env.example` a `.env` y configura `DATABASE_URL`. Nunca subas credenciales reales.

## Principios
- AquaConta es independiente de Biofloc: su propia API, autenticación y PostgreSQL.
- Biofloc es fuente operativa; AquaConta consume datos y eventos, no duplica la operación.
- COP, importes NUMERIC y zona horaria America/Bogota.
- La partida doble debe quedar balanceada antes de contabilizar.
- Los asientos contabilizados se corrigen con reversos o ajustes.
- Idempotencia: un evento de origen no puede contabilizarse dos veces.
- Los ciclos se reflejan localmente para conservar trazabilidad histórica.

## Módulos objetivo
Dashboard, ciclos productivos, caja y bancos, movimientos, cuentas por cobrar y pagar, clientes y proveedores, contabilidad, costos por ciclo, activos, préstamos, presupuestos, proyecciones, indicadores, conciliación, cierres e integración Biofloc.

## Calidad
Las migraciones SQL deben revisarse y probarse en una base de desarrollo antes de aplicarse a producción. Las funciones contables requieren pruebas unitarias y de integración.
