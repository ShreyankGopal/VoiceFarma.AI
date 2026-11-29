"""Root conftest.py — ensure the backend package is importable in xdist workers,
and configure SQLite compilation hooks & processors for Postgres-specific types (JSONB, ARRAY)
so unit tests can run against fast in-memory SQLite without requiring live network/socket connections.
"""
import sys
import json
import pathlib
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
from sqlalchemy.ext.compiler import compiles

# Add backend/ to sys.path so `import app.*` works from any worker
backend_dir = pathlib.Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))


@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(type_, compiler, **kw):
    return "TEXT"


@compiles(ARRAY, "sqlite")
def compile_array_sqlite(type_, compiler, **kw):
    return "TEXT"


# Type processors so SQLite reads/writes ARRAY as JSON string <-> python list, and JSONB as string <-> dict
ARRAY.result_processor = lambda self, dialect, coltype: (lambda value: json.loads(value) if isinstance(value, str) else (value or []))
ARRAY.bind_processor = lambda self, dialect: (lambda value: json.dumps(value) if value is not None else None)
JSONB.result_processor = lambda self, dialect, coltype: (lambda value: json.loads(value) if isinstance(value, str) else (value or {}))
JSONB.bind_processor = lambda self, dialect: (lambda value: json.dumps(value) if value is not None else None)
