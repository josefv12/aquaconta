# Conexión de AquaConta con Neon

La base de datos de AquaConta es independiente de Biofloc ERP.

## Proyecto provisionado

- Proyecto Neon: `aquaconta`
- Project ID: `restless-scene-84850878`
- Región: `aws-us-east-1`
- PostgreSQL: 17
- Rama: `main`
- Branch ID: `br-hidden-hall-awx34z68`
- Base: `aquaconta`
- Rol propietario inicial: `aquaconta_owner`

No guardar contraseñas ni cadenas de conexión en Git. Obtener la cadena de conexión desde Neon Console, seleccionar el proyecto `aquaconta`, rama `main`, base `aquaconta` y activar la opción pooled para el backend.

## Variable de entorno del backend

Configurar `DATABASE_URL` en el entorno donde se ejecute FastAPI. La URL debe usar el driver SQLAlchemy psycopg, por ejemplo:

```text
postgresql+psycopg://<role>:<password>@<host>/<database>?sslmode=require
```

No reemplazar los marcadores con valores en archivos versionados. La URL real debe quedar en un gestor de secretos del proveedor de hosting.

## Estado de migraciones

Se ejecutaron las migraciones en la rama principal de Neon:

1. `001_initial_core.sql`
2. `002_accounting_integrity.sql`
3. `003_authentication.sql`
4. `004_posted_entry_immutability.sql`
5. `005_migration_tracking.sql`

La base fue verificada con PostgreSQL 17.12. Se encontraron las tablas del núcleo contable, autenticación y el registro `schema_migrations`. Las funciones y triggers de integridad están instalados.

## Primer usuario propietario

Cuando el backend tenga configurada la conexión, iniciar FastAPI y ejecutar una sola vez el endpoint `POST /api/v1/auth/bootstrap`. La clave `BOOTSTRAP_SECRET` debe configurarse temporalmente en el entorno del backend y retirarse después de crear el primer propietario.

El usuario define su propio nombre, correo y contraseña; no se deben compartir contraseñas por chat ni guardarlas en el repositorio.

## Importante

- No usar esta base para almacenar operaciones de Biofloc.
- No compartir la URL de conexión en capturas, commits ni tickets.
- No habilitar Neon Auth: el proyecto ya tiene autenticación propia con FastAPI, Argon2 y JWT.
- No crear tablas espejo de operaciones hasta implementar el contrato de integración y la sincronización unidireccional.
