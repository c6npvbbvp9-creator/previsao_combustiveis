"""Camada de armazenamento: SQLite com histórico diário de cotações e CVUs calculados."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "cvu.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS cotacoes (
    data TEXT NOT NULL,          -- YYYY-MM-DD
    ticker TEXT NOT NULL,        -- ptax, hh, brent, ttf, jkm, nbp, oleo_combustivel, diesel
    valor REAL NOT NULL,
    fonte TEXT,                  -- bcb, yahoo, eia, anp, ttf_spread...
    unidade TEXT,
    coletado_em TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (data, ticker)
);
CREATE TABLE IF NOT EXISTS indices_mensais (
    competencia TEXT NOT NULL,   -- YYYY-MM (mês m-1 apurado)
    ticker TEXT NOT NULL,
    valor_proxy REAL,            -- valor apurado pelos proxies
    valor_oficial REAL,          -- valor oficial CCEE (quando publicado)
    fator_calibracao REAL,       -- oficial/proxy
    PRIMARY KEY (competencia, ticker)
);
CREATE TABLE IF NOT EXISTS cvu_calculado (
    data_calculo TEXT NOT NULL,
    competencia TEXT NOT NULL,
    modo TEXT NOT NULL,          -- conjuntural / estrutural / merchant
    codigo INTEGER NOT NULL,
    usina TEXT,
    p_ref REAL,
    cvu REAL,
    PRIMARY KEY (data_calculo, modo, codigo)
);
"""


def conectar():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA)
    return con


def gravar_cotacoes(con, registros):
    """registros: lista de (data, ticker, valor, fonte, unidade)"""
    con.executemany(
        "INSERT OR REPLACE INTO cotacoes (data, ticker, valor, fonte, unidade) VALUES (?,?,?,?,?)",
        registros,
    )
    con.commit()


def serie_com_fonte(con, ticker, ini, fim):
    cur = con.execute(
        "SELECT data, valor, fonte FROM cotacoes WHERE ticker=? AND data BETWEEN ? AND ? ORDER BY data",
        (ticker, ini, fim),
    )
    return cur.fetchall()


def serie(con, ticker, ini, fim):
    cur = con.execute(
        "SELECT data, valor FROM cotacoes WHERE ticker=? AND data BETWEEN ? AND ? ORDER BY data",
        (ticker, ini, fim),
    )
    return cur.fetchall()
