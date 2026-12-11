-- titulo: [CSV raw] ventas por canal (lee todo)
SELECT canal, count(*) AS ventas, sum(monto_total) AS monto
FROM retailco_raw.ventas GROUP BY canal ORDER BY canal;

-- titulo: [Parquet curated] ventas por canal (solo lee 2 columnas)
SELECT canal, count(*) AS ventas, sum(monto_total) AS monto
FROM retailco_curated.ventas GROUP BY canal ORDER BY canal;

-- titulo: [CSV raw] ultimos 7 dias (filtra por columna normal: lee todo igual)
SELECT count(*) AS ventas, sum(monto_total) AS monto
FROM retailco_raw.ventas WHERE fecha_venta >= date '2026-12-05';

-- titulo: [Parquet curated] ultimos 7 dias (filtra por particion: lee solo 7 carpetas)
SELECT count(*) AS ventas, sum(monto_total) AS monto
FROM retailco_curated.ventas WHERE fecha >= '2026-12-05';

-- titulo: [Cuadre] total curated.ventas
SELECT count(*) AS filas, count(DISTINCT venta_id) AS ids_unicos, sum(monto_total) AS monto
FROM retailco_curated.ventas;

-- titulo: [Cuadre] resumen 2026-12-10 (comparar con la malla legacy en Oracle)
SELECT sum(unidades) AS unidades, sum(monto_total) AS monto, sum(tickets) AS tickets, count(*) AS filas
FROM retailco_curated.resumen_ventas_diario WHERE fecha = '2026-12-10';
