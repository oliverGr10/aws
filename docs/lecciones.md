# Lecciones aprendidas (historias para la entrevista)

## 1. El incremental duplicaba filas por la precisión del watermark (Lab 2)
- **Situación:** la carga incremental por `FECHA_MOD > watermark` volvía a traer 30 600 ventas ya cargadas.
- **Cómo se detectó:** el cuadre entre los manifiestos en S3 y Oracle (conteo y suma de `monto_total`) no coincidía.
- **Causa:** `python-oracledb` enlaza un `datetime` de Python como `DATE` por defecto. Eso **trunca los microsegundos**, y `22:54:19.111386` se comparaba como `22:54:19`.
- **Solución:** `cursor.setinputsizes(wm=oracledb.DB_TYPE_TIMESTAMP)`. Después, el incremental trajo exactamente las 1 500 filas nuevas y una segunda corrida no trajo nada.
- **Aprendizaje:** **toda carga incremental necesita una validación automática** (conteos y sumas de control), y el tipo de dato del watermark debe tener la misma precisión que la columna.

## 2. Riesgos de un watermark por fecha (para discutir en la entrevista)
- Las filas que se confirman *después* con un `FECHA_MOD` menor al watermark (transacciones largas) se pierden. Mitigación: ventana de solape (releer los últimos N minutos) y deduplicar por llave en la capa staging.
- Los `DELETE` en el origen no se ven con un watermark. Para eso se usa CDC (AWS DMS) o borrado lógico.
- El watermark **solo avanza si la carga terminó bien**. Si no, la siguiente corrida reprocesa el mismo rango (idempotencia).
