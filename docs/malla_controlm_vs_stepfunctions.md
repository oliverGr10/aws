# Malla legacy (Control‑M) → Step Functions

| Job legacy (`onprem/legacy_malla/malla.py`) | Qué hace | Equivalente en AWS |
|---|---|---|
| Programación nocturna (calendario Control‑M) | Dispara la malla cada noche | **EventBridge Scheduler** → inicia la Step Function |
| `JOB_01_VALIDA_CARGA` | Verifica que existan ventas del día | **Lambda** que consulta Athena o S3; si no hay datos → `Fail` |
| *(nuevo)* Ingesta | Copia ventas de Oracle a S3 raw | **Glue Job** (JDBC) o extracción + S3, incremental por `fecha_mod` |
| `JOB_02_RESUMEN_DIARIO` (`MERGE`) | Agrega ventas por fecha, tienda y categoría | **Glue Job** PySpark → Parquet particionado en `curated/` |
| `JOB_03_CUADRE` | Compara el total del resumen con el detalle | **Lambda** de validación (conteos y sumas) |
| Condición "no corre si el anterior falló" | Dependencias | Orden de estados + `Catch` |
| Reintento manual del operador | Reprocesos | `Retry` con backoff en cada `Task` |
| `MALLA_LOG` | Historial de ejecuciones | Historial de Step Functions + tabla de control en **DynamoDB** |
| Correo al operador | Alertas | **SNS** (tema `retailco-alertas`) |
| Malla de inventario que espera a la de ventas | Condición entre mallas | **SQS** / EventBridge |
