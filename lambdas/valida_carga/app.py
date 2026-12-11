"""Lambda ValidaCarga (equivale a JOB_01_VALIDA_CARGA de la malla legacy).

Verifica que la ingesta haya dejado archivos de ventas en raw/ para la fecha de carga.
Si todavía no llegan, lanza SinArchivos: Step Functions la REINTENTA (los archivos pueden llegar tarde)
y, si se agotan los reintentos, la captura con Catch y avisa por SNS.

Entrada (opcional): {"fecha_carga": "YYYY-MM-DD"}   -> por defecto, hoy en hora de Perú (UTC-5)
"""
import json
import os
from datetime import datetime, timedelta, timezone

import boto3

s3 = boto3.client("s3")
BUCKET = os.environ["BUCKET"]
PERU = timezone(timedelta(hours=-5))  # Perú no tiene horario de verano


class SinArchivos(Exception):
    """El nombre de la clase es el 'Error' que ve Step Functions (se usa en Retry/Catch)."""


def handler(event, context):
    fecha = event.get("fecha_carga") or datetime.now(PERU).date().isoformat()
    prefijo = f"raw/_manifests/ventas/fecha_carga={fecha}/"

    claves = [o["Key"] for p in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefijo)
              for o in p.get("Contents", [])]
    if not claves:
        raise SinArchivos(f"No hay archivos de ventas en raw para fecha_carga={fecha}")

    filas = sum(json.loads(s3.get_object(Bucket=BUCKET, Key=k)["Body"].read())["filas"] for k in claves)
    print(f"fecha_carga={fecha} archivos={len(claves)} filas={filas}")
    return {"fecha_carga": fecha, "archivos": len(claves), "filas": filas}
