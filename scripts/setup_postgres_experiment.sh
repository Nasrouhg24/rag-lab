#!/usr/bin/env bash
# Install and start a repository-local PostgreSQL + pgvector test server.
set -euo pipefail

project_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
runtime_dir="$project_dir/.runtime"
micro_bin="$runtime_dir/bin/micromamba"
pg_prefix="$runtime_dir/postgres"
pg_data="$runtime_dir/postgres-data"
pg_socket="$runtime_dir/postgres-socket"
pg_log="$runtime_dir/postgres.log"
pg_port="${RAG_PG_PORT:-55432}"
pg_db="${RAG_PG_DB:-rag_lab}"

mkdir -p "$runtime_dir/bin" "$pg_socket"
chmod 700 "$pg_socket"

if [ ! -x "$micro_bin" ]; then
  temp_dir="$(mktemp -d)"
  trap 'rm -rf "$temp_dir"' EXIT
  curl --fail --location --silent --show-error \
    https://micro.mamba.pm/api/micromamba/linux-64/latest \
    | tar -xj -C "$temp_dir" bin/micromamba
  install -m 0755 "$temp_dir/bin/micromamba" "$micro_bin"
fi

if [ ! -x "$pg_prefix/bin/postgres" ]; then
  "$micro_bin" create -y -p "$pg_prefix" -c conda-forge \
    'postgresql=18' 'pgvector>=0.8,<0.9'
fi

if [ ! -f "$pg_data/PG_VERSION" ]; then
  "$pg_prefix/bin/initdb" -D "$pg_data" --encoding=UTF8 --locale=C \
    --auth-local=trust --auth-host=trust >/dev/null
fi

if ! "$pg_prefix/bin/pg_ctl" -D "$pg_data" status >/dev/null 2>&1; then
  "$pg_prefix/bin/pg_ctl" -D "$pg_data" -l "$pg_log" \
    -o "-p $pg_port -h 127.0.0.1 -k $pg_socket -c unix_socket_permissions=0700" \
    start >/dev/null
fi

for _ in $(seq 1 40); do
  "$pg_prefix/bin/pg_isready" -h "$pg_socket" -p "$pg_port" >/dev/null 2>&1 && break
  sleep .25
done
"$pg_prefix/bin/pg_isready" -h "$pg_socket" -p "$pg_port" >/dev/null

if ! "$pg_prefix/bin/psql" -h "$pg_socket" -p "$pg_port" -d postgres \
  -Atqc "SELECT 1 FROM pg_database WHERE datname='$pg_db'" | grep -qx 1; then
  "$pg_prefix/bin/createdb" -h "$pg_socket" -p "$pg_port" "$pg_db"
fi
"$pg_prefix/bin/psql" -h "$pg_socket" -p "$pg_port" -d "$pg_db" \
  -v ON_ERROR_STOP=1 -qc 'CREATE EXTENSION IF NOT EXISTS vector'

printf 'PostgreSQL is ready: host=127.0.0.1 port=%s dbname=%s\n' "$pg_port" "$pg_db"
printf 'Install Python drivers once with: venv/bin/pip install -r requirements-postgres.txt\n'
