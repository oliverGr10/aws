"""Glue Job (PySpark): ventas raw (CSV) -> curated (Parquet particionado por fecha).

Reemplaza a JOB_02_RESUMEN_DIARIO de la malla legacy:
  1. Lee SOLO los archivos nuevos de raw/ventas/ (job bookmark).
  2. Tipa, limpia y deduplica por venta_id (se queda con el FECHA_MOD más reciente).
  3. Agrega las ventas a curated/ventas/fecha=YYYY-MM-DD/ (Parquet).
  4. Recalcula curated/resumen_ventas_diario/ SOLO para las fechas afectadas
     (dynamic partition overwrite: idempotente, igual que el MERGE de Oracle).
"""
import sys

from awsglue.context import GlueContext
from awsglue.job import Job
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from pyspark.sql import Window
from pyspark.sql import functions as F

args = getResolvedOptions(sys.argv, ["JOB_NAME", "bucket"])
sc = SparkContext()
glue = GlueContext(sc)
spark = glue.spark_session
job = Job(glue)
job.init(args["JOB_NAME"], args)

# Sobrescribir solo las particiones que se escriben, no toda la tabla
spark.conf.set("spark.sql.sources.partitionOverwriteMode", "dynamic")
# Mantener la partición 'fecha' como texto (si no, Spark la infiere como date)
spark.conf.set("spark.sql.sources.partitionColumnTypeInference.enabled", "false")

B = f"s3://{args['bucket']}"
log = glue.get_logger()


def ultimo_por_llave(df, llave):
    w = Window.partitionBy(llave).orderBy(F.col("fecha_mod").desc())
    return df.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")


# 1) Archivos NUEVOS de raw/ventas (el bookmark recuerda cuáles ya se procesaron)
nuevos = glue.create_dynamic_frame.from_options(
    connection_type="s3",
    connection_options={"paths": [f"{B}/raw/ventas/"], "recurse": True},
    format="csv",
    format_options={"withHeader": True},
    transformation_ctx="raw_ventas",  # obligatorio para que funcione el bookmark
).toDF()

if nuevos.rdd.isEmpty():
    log.info("Sin archivos nuevos en raw/ventas: nada que procesar")
    print("RESULTADO: 0 filas nuevas")
    job.commit()
    sys.exit(0)

# 2) Tipado + limpieza + deduplicación
s = lambda c: F.col(c).cast("string")  # noqa: E731  (la inferencia del CSV puede variar; partimos de texto)
ventas = (
    nuevos.select(
        s("venta_id").cast("long").alias("venta_id"),
        F.to_date(s("fecha_venta")).alias("fecha_venta"),
        s("tienda_id").cast("int").alias("tienda_id"),
        s("producto_id").cast("int").alias("producto_id"),
        F.expr("nullif(cast(cliente_id as string), '')").cast("long").alias("cliente_id"),
        s("cantidad").cast("int").alias("cantidad"),
        s("precio_unit").cast("decimal(10,2)").alias("precio_unit"),
        s("descuento").cast("decimal(4,2)").alias("descuento"),
        s("monto_total").cast("decimal(12,2)").alias("monto_total"),
        s("canal").alias("canal"),
        F.to_timestamp(s("fecha_mod")).alias("fecha_mod"),
    )
    .filter("venta_id IS NOT NULL AND monto_total >= 0")  # regla de disponibilización
)
ventas = ultimo_por_llave(ventas, "venta_id").withColumn("fecha", F.date_format("fecha_venta", "yyyy-MM-dd"))
ventas.cache()
n_ventas = ventas.count()

# 3) Escritura Parquet particionada (1 archivo por fecha en esta corrida: evita el problema de archivos pequeños)
ventas.repartition("fecha").write.mode("append").partitionBy("fecha").parquet(f"{B}/curated/ventas/")

# 4) Resumen diario solo de las fechas tocadas
fechas = [r["fecha"] for r in ventas.select("fecha").distinct().collect()]
ventas_fechas = spark.read.parquet(f"{B}/curated/ventas/").where(F.col("fecha").isin(fechas))  # partition pruning

productos = ultimo_por_llave(
    spark.read.option("header", True).csv(f"{B}/raw/productos/").withColumn("fecha_mod", F.to_timestamp("fecha_mod")),
    "producto_id",
).select(F.col("producto_id").cast("int"), "categoria")

resumen = (
    ventas_fechas.join(F.broadcast(productos), "producto_id")  # dimensión pequeña: broadcast join
    .groupBy("fecha", "tienda_id", "categoria")
    .agg(
        F.sum("cantidad").cast("long").alias("unidades"),
        F.sum("monto_total").cast("decimal(14,2)").alias("monto_total"),
        F.count("*").cast("long").alias("tickets"),
    )
    .withColumn("fecha_proceso", F.current_timestamp())
)
resumen.repartition("fecha").write.mode("overwrite").partitionBy("fecha").parquet(f"{B}/curated/resumen_ventas_diario/")

print(f"RESULTADO: {n_ventas} ventas nuevas | {len(fechas)} fechas recalculadas en el resumen")
job.commit()  # recién aquí el bookmark avanza: si el job falla, la próxima corrida reprocesa
