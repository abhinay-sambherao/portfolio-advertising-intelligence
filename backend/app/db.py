from __future__ import annotations
import os
from decimal import Decimal
from pathlib import Path
import duckdb
from dotenv import load_dotenv

load_dotenv()

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DUCKDB = ROOT / "data" / "warehouse.duckdb"
DB_MODE = os.getenv("DB_MODE", "duckdb").lower()  # duckdb | postgres
DUCKDB_PATH = Path(os.getenv("DUCKDB_PATH", str(DEFAULT_DUCKDB)))
DATABASE_URL = os.getenv("DATABASE_URL", "")  # postgres://...
DATABASE_URL_SSM_PARAM = os.getenv("DATABASE_URL_SSM_PARAM", "")


def _resolve_database_url() -> str:
    global DATABASE_URL
    if DATABASE_URL:
        return DATABASE_URL
    if DATABASE_URL_SSM_PARAM:
        import boto3
        region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "eu-north-1"
        ssm = boto3.client("ssm", region_name=region)
        resp = ssm.get_parameter(Name=DATABASE_URL_SSM_PARAM, WithDecryption=True)
        DATABASE_URL = resp["Parameter"]["Value"]
    return DATABASE_URL


def get_duckdb():
    con = duckdb.connect(str(DUCKDB_PATH), read_only=True)
    return con


def _coerce(v):
    if isinstance(v, Decimal):
        return float(v)
    return v


def query_rows(sql: str, params: list | None = None):
    params = params or []
    if DB_MODE == "postgres":
        import psycopg
        sql = sql.replace("?", "%s")  # duckdb qmark -> psycopg %s
        with psycopg.connect(_resolve_database_url()) as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                cols = [d[0] for d in cur.description]
                return [{k: _coerce(v) for k, v in zip(cols, row)} for row in cur.fetchall()]
    con = get_duckdb()
    try:
        res = con.execute(sql, params)
        cols = [d[0] for d in res.description]
        return [{k: _coerce(v) for k, v in zip(cols, row)} for row in res.fetchall()]
    finally:
        con.close()


def query_one(sql: str, params: list | None = None):
    rows = query_rows(sql, params)
    return rows[0] if rows else None
