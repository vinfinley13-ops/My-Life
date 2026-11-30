"""Minimaler Parser fuer supabase/schema.sql (nur `create table`) - Grundlage fuer Vertrags- und Fake-Tests."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "supabase" / "schema.sql"


@dataclass(frozen=True)
class Column:
    name: str
    sql_type: str
    not_null: bool
    has_default: bool
    primary_key: bool


def _strip_comment(line: str) -> str:
    return line.split("--", 1)[0].rstrip()


def parse_schema(path: Path = SCHEMA_PATH) -> dict[str, dict[str, Column]]:
    text = path.read_text(encoding="utf-8")
    tables: dict[str, dict[str, Column]] = {}
    for m in re.finditer(r"create table if not exists public\.(\w+)\s*\((.*?)\n\);", text, re.S):
        name, body = m.group(1), m.group(2)
        cols: dict[str, Column] = {}
        pk_cols: list[str] = []
        for raw in body.splitlines():
            line = _strip_comment(raw).strip().rstrip(",")
            if not line:
                continue
            low = line.lower()
            if low.startswith("primary key"):
                pk_cols = [c.strip().strip('"') for c in re.search(r"\((.*)\)", line).group(1).split(",")]
                continue
            if low.startswith(("unique", "check", "constraint", "foreign key")):
                continue
            cm = re.match(r'^("?\w+"?)\s+([a-z]+(?:\[\])?)(?![\w\[])(.*)$', line, re.I)
            if not cm:
                continue
            col = cm.group(1).strip('"')
            rest = cm.group(3).lower()
            cols[col] = Column(
                name=col, sql_type=cm.group(2).lower(),
                not_null="not null" in rest or "primary key" in rest,
                has_default="default" in rest or "generated" in rest,
                primary_key="primary key" in rest)
        for c in pk_cols:
            old = cols[c]
            cols[c] = Column(old.name, old.sql_type, True, old.has_default, True)
        tables[name] = cols
    return tables


def check_constraints(path: Path = SCHEMA_PATH) -> dict[tuple[str, str], tuple]:
    """Inline `check (col in ('a','b'))`-Aufzaehlungen: (Tabelle, Spalte) -> Werte."""
    text = path.read_text(encoding="utf-8")
    out: dict[tuple[str, str], tuple] = {}
    for m in re.finditer(r"create table if not exists public\.(\w+)\s*\((.*?)\n\);", text, re.S):
        table, body = m.group(1), m.group(2)
        for line in body.splitlines():
            line = _strip_comment(line)
            cm = re.match(r'^\s*("?\w+"?)\s+\S+.*check \(\1 in \(([^)]*)\)\)', line)
            if cm:
                vals = tuple(v.strip().strip("'") for v in cm.group(2).split(","))
                out[(table, cm.group(1).strip('"'))] = vals
    return out
