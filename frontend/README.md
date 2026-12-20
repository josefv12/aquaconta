# Frontend AquaConta

Interfaz React + TypeScript + Vite para la API financiera y contable de AquaConta.

## Desarrollo
```bash
npm install
npm run dev
```

Configura `VITE_API_URL` con la URL base de la API, incluyendo el prefijo `/api/v1`. En desarrollo, Vite se enlaza a `127.0.0.1`.

## Validación
```bash
npm run build
npm audit
```

La interfaz incluye panel principal, plan de cuentas, comprobantes, caja y bancos, conciliación, terceros, cartera, informes, presupuestos, préstamos, gastos e integración Biofloc. La validación de permisos y la integridad contable corresponden al backend; ocultar controles en la interfaz no es un mecanismo de seguridad.
