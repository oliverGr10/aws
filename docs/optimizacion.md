# Optimización: CSV (raw) vs Parquet particionado (curated) en Athena

Datos: 152 900 ventas de 91 días. Medido con `uv run python athena/consultar.py --archivo athena/benchmark.sql`.

| Consulta | CSV gzip (raw) | Parquet particionado (curated) | Mejora |
|---|---|---|---|
| Ventas por canal (todo el histórico) | 2,40 MB · 0,94 s | 0,75 MB · 0,79 s | **3,2x menos datos** |
| Últimos 7 días | 2,40 MB · 1,01 s | 0,06 MB · 0,39 s | **40x menos datos** · 2,6x más rápido |

## Por qué
- **Parquet es columnar:** la consulta por canal solo lee las columnas `canal` y `monto_total`. El CSV obliga a leer cada fila completa.
- **Partition pruning:** filtrar por la partición `fecha` hace que Athena lea solo 7 carpetas. En el CSV, `fecha_venta` es una columna normal y se lee todo.
- **Athena cobra USD 5 por TB escaneado.** Con 100 GB de historia, la consulta de 7 días bajaría de unos USD 0,50 a cerca de USD 0,01 por ejecución.
- Con datos pequeños el tiempo casi no cambia; lo que escala es el **volumen escaneado**, y ese es el costo.

## Otras optimizaciones aplicadas en el Glue Job
- `repartition("fecha")` antes de escribir: 1 archivo por partición por corrida, lo que evita el problema de archivos pequeños.
- `broadcast(productos)`: la dimensión pequeña se envía a cada worker y no se baraja la tabla grande.
- **Job bookmarks:** cada corrida procesa solo archivos nuevos. La segunda corrida leyó 800 filas, no 152 900.
- **Dynamic partition overwrite:** el resumen se recalcula solo para las fechas tocadas, lo que lo hace idempotente.
- **Partition projection** en el catálogo: no hacen falta crawlers ni `MSCK REPAIR TABLE`.

## Cuadre de la migración (2026-12-11)
| Control | Oracle (origen) | Athena (curated) |
|---|---|---|
| Ventas: filas / monto | 152 900 / 106 889 813,06 | 152 900 / 106 889 813,06 ✅ |
| IDs únicos | — | 152 900 (sin duplicados) ✅ |
| Resumen 2026-12-10: unidades / monto / tickets / filas | 2 627 / 1 063 924,09 / 1 500 / 270 | 2 627 / 1 063 924,09 / 1 500 / 270 ✅ |
