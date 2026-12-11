#!/usr/bin/env bash
# Verifica que los comandos de AWS apunten a la cuenta PERSONAL de aprendizaje.
# Uso (zsh o bash):  source scripts/aws_guard.sh && aws ...
# Si algo no cuadra, devuelve error y lo que va después de && no se ejecuta.

_guard() {
  local src root actual
  src="${BASH_SOURCE[0]:-${(%):-%x}}"
  root="$(cd "$(dirname "$src")/.." && pwd)"
  if [ ! -f "$root/.env" ]; then
    echo "Falta $root/.env (copia .env.example)"; return 1
  fi
  set -a; . "$root/.env"; set +a

  if [ "${AWS_PROFILE:-}" != "personal" ]; then
    echo "AWS_PROFILE debe ser 'personal' (es '${AWS_PROFILE:-vacío}')"; return 1
  fi
  actual=$(aws sts get-caller-identity --profile "$AWS_PROFILE" --query Account --output text) || return 1
  if [ -z "${EXPECTED_ACCOUNT_ID:-}" ] || [ "$actual" != "$EXPECTED_ACCOUNT_ID" ]; then
    echo "Cuenta $actual no coincide con EXPECTED_ACCOUNT_ID='${EXPECTED_ACCOUNT_ID:-}'. Detenido."; return 1
  fi
  export AWS_PROFILE AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION"
  echo "OK: cuenta personal $actual, perfil $AWS_PROFILE, región $AWS_REGION"
}

_guard
