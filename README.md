# RetailCo Data Lake: migración on‑premise → AWS

Proyecto personal de aprendizaje. **RetailCo** es una cadena de tiendas **ficticia** cuyo DWH vive en Oracle on‑premise y se procesa con una malla nocturna tipo Control‑M. El objetivo es migrar esa malla a un data lake serverless en AWS.

## Arquitectura objetivo

```
 ON-PREMISE                                        AWS (us-east-2)
 ┌────────────────────┐   ingesta    ┌──────────────────────────────────────────────┐
 │ Oracle (Docker)    │ ───────────▶ │ S3 raw ─▶ Glue (PySpark) ─▶ S3 curated (Parquet)│
 │ ventas, productos, │              │              │                    │         │
 │ tiendas, clientes  │              │              ▼                    ▼         │
 │ malla legacy       │              │       Glue Data Catalog  ◀──  Athena (SQL)   │
 └────────────────────┘              │                                              │
                                     │ EventBridge ─▶ Step Functions (la malla)      │
                                     │   ├─ Lambda: watermark (DynamoDB)            │
                                     │   ├─ Glue Jobs                               │
                                     │   ├─ Lambda: cuadre / validación             │
                                     │   ├─ SNS: alertas OK / ERROR                 │
                                     │   └─ SQS: señal a la malla de inventario     │
                                     │ CloudFormation + CodePipeline ◀── GitHub      │
                                     └──────────────────────────────────────────────┘
```

## Requisitos del puesto ↔ dónde se practican

| Requisito | Dónde |
|---|---|
| Oracle on‑premise + Control‑M | `onprem/` (Oracle en Docker + `legacy_malla/malla.py`) |
| Ingesta de nuevas fuentes | `ingesta/` (ventas desde Oracle; después, el CSV de inventario de un proveedor) |
| ETL / reglas de disponibilización | `glue_jobs/` (raw → staging → curated) |
| Optimización de tiempos | `docs/optimizacion.md` (CSV vs Parquet en Athena) |
| Mallas y orquestación | `stepfunctions/` + `docs/malla_controlm_vs_stepfunctions.md` |
| Lambda, DynamoDB, SNS, SQS | `lambdas/`, `infra/` |
| CloudFormation, CodePipeline, GitHub | `infra/` |
| Historias de usuario, diagramas, documentación | `docs/` |

## Laboratorios

| Lab | Qué haces | Costo AWS |
|---|---|---|
| **1** | Oracle local + datos de RetailCo + correr la malla legacy | **0** (todo local) |
| 2 | Extraer de Oracle a S3 raw (full e incremental) | centavos |
| 3 | Glue Job: raw → Parquet particionado; consultar en Athena | centavos |
| 4 | Step Functions + Lambda + SNS (con una falla provocada) | ~0 (capa gratuita) |
| 5 | Watermark en DynamoDB + carga incremental + SQS | ~0 |
| 6 | Todo en CloudFormation + CodePipeline desde GitHub | ~0 |

## Lab 1: el on‑premise en tu Mac

```bash
cp .env.example .env                       # pon tu EXPECTED_ACCOUNT_ID
docker compose -f onprem/docker-compose.yml up -d
docker compose -f onprem/docker-compose.yml ps   # esperar a "healthy" (1-2 min la primera vez)
uv sync
uv run python onprem/seed_data.py          # crea el modelo y ~135 000 ventas de 90 días
uv run python onprem/legacy_malla/malla.py # corre la malla nocturna sobre ayer
uv run python onprem/legacy_malla/malla.py --falla JOB_02_RESUMEN_DIARIO  # ver cómo se corta la malla
```

Para apagar el Oracle: `docker compose -f onprem/docker-compose.yml down` (los datos se conservan en el volumen).

## Lab 2: ingesta Oracle → S3 raw

```bash
source scripts/aws_guard.sh          # verifica que estás en la cuenta personal
# Una sola vez: presupuesto y bucket como código
aws cloudformation deploy --stack-name retailco-budget  --template-file infra/budget.yaml --parameter-overrides EmailAlertas=<tu-correo> LimiteUSD=1
aws cloudformation deploy --stack-name retailco-storage --template-file infra/storage.yaml

uv run python ingesta/extract_to_s3.py --modo full                          # carga inicial
uv run python onprem/seed_data.py --incremental                             # llegan ventas nuevas a Oracle
uv run python ingesta/extract_to_s3.py --modo incremental --tablas ventas   # solo lo nuevo (watermark)
```

Cada carga deja un **manifiesto** en `raw/_manifests/` con filas, suma de control y rango de watermark. Sirve para cuadrar contra Oracle. Las lecciones están en [docs/lecciones.md](docs/lecciones.md).

## Lab 3: Glue → Parquet + Athena

```bash
source scripts/aws_guard.sh
B=retailco-datalake-$EXPECTED_ACCOUNT_ID-$AWS_REGION
aws s3 cp glue_jobs/ventas_raw_a_curated.py s3://$B/scripts/glue/     # el job lee el script desde S3
aws cloudformation deploy --stack-name retailco-processing --template-file infra/processing.yaml --capabilities CAPABILITY_NAMED_IAM
aws glue start-job-run --job-name retailco-ventas-raw-a-curated           # ~2 min, ~USD 0.03
uv run python athena/consultar.py --archivo athena/benchmark.sql          # CSV vs Parquet + cuadre
```

Resultados y explicación en [docs/optimizacion.md](docs/optimizacion.md).

## Apagar todo (al terminar de practicar)

```bash
source scripts/aws_guard.sh
aws s3 rm s3://retailco-datalake-$EXPECTED_ACCOUNT_ID-$AWS_REGION --recursive   # el bucket debe estar vacío
aws cloudformation delete-stack --stack-name retailco-processing
aws cloudformation delete-stack --stack-name retailco-storage
# retailco-budget puede quedarse: los budgets de este tipo no cuestan
```

## Reglas de seguridad y costo

- **Solo la cuenta personal.** Antes de cualquier comando de AWS: `source scripts/aws_guard.sh`. Verifica que el perfil sea `personal` y que la cuenta coincida con `EXPECTED_ACCOUNT_ID`; si no, se detiene. **Nunca** uses `default` ni otros perfiles aquí.
- Budget de USD 1 con alerta por correo.
- Una sola región: `us-east-2`.
- Nada de NAT Gateway, ni RDS o EC2 encendidos.
- Glue: 2 workers G.1X y timeout corto.
- Al terminar cada sesión de práctica, borrar los stacks de CloudFormation.
