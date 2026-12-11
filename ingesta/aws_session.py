"""Sesión de AWS que SOLO funciona con la cuenta personal de aprendizaje (mismo control que scripts/aws_guard.sh)."""
import os
from pathlib import Path

import boto3
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def sesion_personal() -> boto3.Session:
    perfil = os.getenv("AWS_PROFILE")
    esperado = os.getenv("EXPECTED_ACCOUNT_ID")
    if perfil != "personal" or not esperado:
        raise SystemExit(f"Detenido: AWS_PROFILE debe ser 'personal' y EXPECTED_ACCOUNT_ID debe estar en .env (perfil={perfil!r})")
    s = boto3.Session(profile_name=perfil, region_name=os.getenv("AWS_REGION", "us-east-2"))
    cuenta = s.client("sts").get_caller_identity()["Account"]
    if cuenta != esperado:
        raise SystemExit(f"Detenido: la cuenta {cuenta} no es la cuenta personal {esperado}")
    return s


def bucket_datalake(s: boto3.Session) -> str:
    return f"retailco-datalake-{os.getenv('EXPECTED_ACCOUNT_ID')}-{s.region_name}"
