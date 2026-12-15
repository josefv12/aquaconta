# Primer arranque de AquaConta

> Esta guía es para un entorno de desarrollo. No publicar la aplicación ni usar datos reales hasta completar las pruebas de seguridad y contabilidad.

## 1. Base de datos independiente

Crear un proyecto PostgreSQL exclusivo para AquaConta. No conectar el backend a la base de datos de Biofloc. Copiar la cadena pooled de AquaConta en `backend/.env` como `DATABASE_URL`.

## 2. Secretos

Crear dos secretos largos y aleatorios. No reutilizar contraseñas de GitHub, Neon o Biofloc.

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Usar un valor para `JWT_SECRET_KEY` y otro para `BOOTSTRAP_SECRET`. Configurar también `APP_ENV=development`, `CORS_ORIGINS=http://localhost:5173` y `DATABASE_URL`.

## 3. Migraciones

Ejecutar en orden sobre la base vacía de AquaConta:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/001_initial_core.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/002_accounting_integrity.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/003_authentication.sql
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f backend/migrations/004_posted_entry_immutability.sql
```

## 4. Crear el primer propietario

Iniciar backend y ejecutar una sola vez:

```bash
curl -X POST http://localhost:8000/api/v1/auth/bootstrap \
  -H "Content-Type: application/json" \
  -d '{
    "bootstrap_secret": "EL_SECRETO_BOOTSTRAP",
    "business_name": "Mi empresa piscícola",
    "full_name": "Propietario",
    "email": "admin@empresa.com",
    "password": "Una-clave-larga-y-unica"
  }'
```

El endpoint crea el primer usuario propietario, la empresa, el catálogo inicial de cuentas y el periodo contable del mes actual. Solo funciona si todavía no hay usuarios. Después de completar el alta, retirar `BOOTSTRAP_SECRET` del entorno del servidor.

## 5. Ejecutar aplicación

Backend:

```bash
cd backend
python -m venv .venv
# activar entorno virtual
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend, en otra terminal:

```bash
cd frontend
npm install
npm run dev
```

Configurar `frontend/.env` con `VITE_API_URL=http://localhost:8000/api/v1`.

## Estado de esta versión

- Login y bootstrap implementados en la API.
- Plan de cuentas inicial generado al crear la empresa.
- API para consultar y crear cuentas con JWT y permisos por rol.
- API para crear comprobantes balanceados en borrador y contabilizarlos.
- PostgreSQL impide contabilizar asientos descuadrados o en periodos cerrados y protege los comprobantes contabilizados.
- La interfaz de login está conectada a `POST /auth/login`.

Todavía no se ha creado ni conectado el proyecto Neon de AquaConta, ni se han ejecutado estas migraciones en una base real. Las pantallas de caja, cartera, costos e integración Biofloc aún son módulos por construir.
