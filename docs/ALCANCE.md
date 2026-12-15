# Alcance funcional de AquaConta

## Objetivo
Sistema financiero y contable interno para la operación piscícola. Aplicación, API, autenticación y PostgreSQL independientes de Biofloc ERP.

## Incluye
- Dashboard financiero, ciclos activos e históricos.
- Registro mensual financiero por ciclo y a nivel general.
- Contabilidad de partida doble: catálogo, comprobantes, diario, mayor, balance de prueba, cierres y estados financieros.
- Tesorería: caja, bancos, transferencias, recibos, pagos y conciliación.
- Clientes, proveedores, cuentas por cobrar y pagar, pagos parciales.
- Costos directos e indirectos por ciclo; importación y conciliación de consumo operativo Biofloc.
- Activos, depreciación, aportes, retiros y préstamos.
- Presupuestos, ejecución, escenarios y proyecciones.
- Indicadores, informes, auditoría e integración Biofloc.

## Excluye
DIAN, facturación electrónica, nómina electrónica y módulos tributarios o de cumplimiento legal.

## Reglas
- Cada hecho económico se registra una sola vez.
- Compra, consumo, cosecha, venta y recaudo son hechos separados.
- Biofloc es fuente operativa; AquaConta no duplica inventario operativo.
- Gastos generales se registran una vez y se distribuyen documentadamente entre ciclos.
- Proyecciones separadas de resultados reales.
- Una venta puede asignarse a varias cosechas y una cosecha a varias ventas.
- Cierres contables mensuales independientes del cierre productivo.
- Las correcciones contables se hacen mediante reversos o ajustes trazables.
