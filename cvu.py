"""Coletor CME: arquivos diários de settlement (gratuitos, oficiais).

A CME publica diariamente os preços de liquidação de todos os futuros NYMEX em
CSV público — é a mesma fonte que alimenta as páginas .quotes.html, mas em
formato estruturado e sem bloqueio anti-bot:

    https://www.cmegroup.com/ftp/settle/nymex_future.csv   (ou ftp.cmegroup.com/settle/)

Cada linha tem PRODUCT SYMBOL, CONTRACT MONTH/YEAR, SETTLE etc. Pegamos o
settlement do CONTRATO MAIS PRÓXIMO (front month) de cada produto — que é o
que converge para o índice regulatório (NG1 para o HH; JKM/NBP liquidam
contra a média Platts do mês).

Códigos de produto (verificar no próprio CSV na primeira execução e ajustar
em CODIGOS se necessário):
    NG  - Henry Hub Natural Gas          (US$/MMBTU)
    BZ  - Brent Crude Last Day           (US$/bbl)
    JKM - LNG Japan/Korea Marker Platts  (US$/MMBTU)
    TTE - Dutch TTF USD                  (US$/MMBTU)
    UKG - UK NBP                         (p/therm -> converter com GBPUSD)
    MTF - Coal API2 CIF ARA              (US$/t)
"""
import csv
import datetime as dt
import io

import requests

UA = {"User-Agent": "Mozilla/5.0 (cvu-monitor)"}

URLS = [
    "https://www.cmegroup.com/ftp/settle/nymex_future.csv",
    "ftp://ftp.cmegroup.com/settle/nymex_future.csv",
]

# codigo_cme: (ticker_interno, unidade, conversao)
CODIGOS = {
    "NG": ("hh", "US$/MMBTU", None),
    "BZ": ("brent", "US$/bbl", None),
    "JKM": ("jkm", "US$/MMBTU", None),
    "TTE": ("ttf", "US$/MMBTU", None),
    "UKG": ("nbp", "p/therm", "nbp_pence_therm"),
    "MTF": ("carvao_api2", "US$/t", None),
}

MESES = {m: i + 1 for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])}


def _baixar():
    for url in URLS:
        try:
            r = requests.get(url, headers=UA, timeout=60)
            r.raise_for_status()
            return r.text
        except Exception:
            continue
    raise RuntimeError("settlement CME indisponível em todas as URLs")


def _mes_contrato(txt):
    """'JLY26'/'JUL 2026'/'202607' -> (ano, mes) ou None."""
    t = str(txt).strip().upper().replace("JLY", "JUL")
    if t[:6].isdigit():
        return int(t[:4]), int(t[4:6])
    for nome, num in MESES.items():
        if nome in t:
            dig = "".join(c for c in t if c.isdigit())
            if len(dig) == 2:
                return 2000 + int(dig), num
            if len(dig) == 4:
                return int(dig), num
    return None


def coletar_cme_settlements(gbpusd=None):
    """Retorna registros (data, ticker, settle_front_month, 'cme', unidade)."""
    texto = _baixar()
    rdr = csv.DictReader(io.StringIO(texto))
    cols = {c.upper().strip(): c for c in (rdr.fieldnames or [])}

    def col(*nomes):
        for n in nomes:
            for k, orig in cols.items():
                if n in k:
                    return orig
        return None

    c_sym = col("PRODUCT SYMBOL", "SYMBOL")
    c_mes = col("CONTRACT MONTH", "MONTH", "CONTRACT")
    c_set = col("SETTLE")
    c_data = col("TRADEDATE", "TRADE DATE", "BUSINESS DATE")
    if not all([c_sym, c_mes, c_set]):
        raise RuntimeError(f"layout inesperado do CSV CME: {rdr.fieldnames}")

    melhores = {}  # ticker -> (ano,mes, settle, data)
    data_padrao = dt.date.today().isoformat()
    for row in rdr:
        sym = (row.get(c_sym) or "").strip().upper()
        if sym not in CODIGOS:
            continue
        am = _mes_contrato(row.get(c_mes, ""))
        try:
            settle = float(str(row.get(c_set, "")).replace(",", ""))
        except ValueError:
            continue
        if am is None or settle <= 0:
            continue
        ticker, unidade, conv = CODIGOS[sym]
        atual = melhores.get(ticker)
        if atual is None or am < atual[0]:
            d = row.get(c_data) or data_padrao
            try:
                d = dt.datetime.strptime(d.strip(), "%m/%d/%Y").date().isoformat()
            except Exception:
                d = data_padrao
            melhores[ticker] = (am, settle, d, unidade, conv)

    out = []
    for ticker, (am, settle, d, unidade, conv) in melhores.items():
        if conv == "nbp_pence_therm":
            if not gbpusd:
                continue  # sem câmbio não converte; yahoo cobre via spread
            settle = settle / 100.0 * gbpusd * 10.0  # p/therm -> US$/MMBTU
            unidade = "US$/MMBTU"
        out.append((d, ticker, settle, "cme", unidade))
    return out
