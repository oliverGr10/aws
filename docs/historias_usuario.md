# Historias de usuario

## HU-01: Ingesta diaria de ventas a la nube
**Como** analista comercial **quiero** que las ventas del día anterior estén en el data lake antes de las 7:00 **para** revisar el desempeño de las tiendas sin depender del servidor on‑premise.

**Criterios de aceptación**
- Solo se cargan las ventas nuevas o modificadas desde la última carga (watermark).
- El conteo y la suma de `monto_total` cuadran con Oracle.
- Si la carga falla, llega una alerta por correo.

## HU-02: Resumen diario por tienda y categoría
**Como** gerente regional **quiero** consultar en Athena las ventas por fecha, tienda y categoría **para** comparar regiones.

**Criterios de aceptación**
- Tabla `curated.resumen_ventas_diario` en Parquet, particionada por fecha.
- Los resultados coinciden con `RESUMEN_VENTAS_DIARIO` de la malla legacy durante la ejecución en paralelo.

## HU-03: Nueva fuente: inventario del proveedor
**Como** jefe de abastecimiento **quiero** incorporar el archivo diario de inventario del proveedor **para** cruzar stock con ventas.

**Criterios de aceptación**
- El archivo CSV que llega a `s3://.../raw/inventario/` se procesa automáticamente cuando termina la malla de ventas (SQS).
- Las filas con errores se separan en una carpeta de rechazados.
