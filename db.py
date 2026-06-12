"""Coletores de dados por fonte.

Cada coletor retorna lista de tuplas (data 'YYYY-MM-DD', ticker, valor, fonte, unidade).
Todos toleram falha individual: o orquestrador registra o erro e segue com os demais.
"""
import datetime as dt
import io
import os
import zipfile

import requests

UA = {"User-Agent": "Mozilla/5.0 (cvu-monitor)"}


# ---------------------------------------------------------------- BCB / PTAX
def coletar_ptax(dias=40):
    """PTAX venda diária via API Olinda do BACEN (fonte oficial, gratuita)."""
    fim = dt.date.today()
    ini = fim - dt.timedelta(days=dias)
    url = (
        "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
        "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
        f"?@dataInicial='{ini:%m-%d-%Y}'&@dataFinalCotacao='{fim:%m-%d-%Y}'"
        "&$format=json&$select=cotacaoVenda,dataHoraCotacao"
    )
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    out = {}
    for item in r.json()["value"]:
        d = item["dataHoraCotacao"][:10]
        out[d] = item["cotacaoVenda"]  # última cotação do dia (fechamento PTAX)
    return [(d, "ptax", v, "bcb", "R$/US$") for d, v in sorted(out.items())]


# ---------------------------------------------------------------- Yahoo Finance
def coletar_yahoo(simbolo, ticker, unidade, dias=60):
    """Futuros e câmbio via Yahoo Finance (NG=F, BZ=F, TTF=F, JKM=F, EURUSD=X...)."""
    import yfinance as yf

    df = yf.Ticker(simbolo).history(period=f"{dias}d", auto_adjust=False)
    if df.empty:
        raise RuntimeError(f"Yahoo sem dados para {simbolo}")
    return [
        (idx.strftime("%Y-%m-%d"), ticker, float(row["Close"]), "yahoo", unidade)
        for idx, row in df.iterrows()
        if row["Close"] == row["Close"]  # not NaN
    ]


# ---------------------------------------------------------------- EIA (fallback)
def coletar_eia(series_id, ticker, unidade, dias=60):
    """Séries spot da EIA (Henry Hub, Brent Europe). Requer EIA_API_KEY gratuita."""
    key = os.environ.get("EIA_API_KEY")
    if not key:
        raise RuntimeError("EIA_API_KEY não definida")
    fim = dt.date.today()
    ini = fim - dt.timedelta(days=dias)
    url = (
        f"https://api.eia.gov/v2/seriesid/{series_id}"
        f"?api_key={key}&start={ini:%Y-%m-%d}&end={fim:%Y-%m-%d}"
    )
    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    dados = r.json()["response"]["data"]
    return [(d["period"], ticker, float(d["value"]), "eia", unidade) for d in dados if d.get("value")]


# ---------------------------------------------------------------- ANP
ANP_DIESEL_URL = (
    "https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/arquivos/shlp/semanal/"
    "semanal-estados-desde-2022.xlsx"
)


def coletar_anp_diesel(uf_filtro=None):
    """Preço médio de revenda do diesel por estado - levantamento semanal ANP.

    O painel dinâmico da ANP é alimentado por esses dados abertos. A URL exata do
    arquivo muda ocasionalmente; ajustar em config se necessário.
    """
    import pandas as pd

    r = requests.get(ANP_DIESEL_URL, headers=UA, timeout=120)
    r.raise_for_status()
    df = pd.read_excel(io.BytesIO(r.content), skiprows=9)
    df.columns = [str(c).strip().upper() for c in df.columns]
    col_prod = next(c for c in df.columns if "PRODUTO" in c)
    col_data = next(c for c in df.columns if "FINAL" in c or "DATA" in c)
    col_preco = next(c for c in df.columns if "MÉDIO" in c or "MEDIO" in c)
    col_uf = next((c for c in df.columns if "ESTADO" in c or c == "UF"), None)
    m = df[col_prod].astype(str).str.upper().str.contains("DIESEL S10|OLEO DIESEL S10|ÓLEO DIESEL S10", regex=True)
    df = df[m]
    if uf_filtro and col_uf:
        df = df[df[col_uf].astype(str).str.upper() == uf_filtro.upper()]
    df = df.dropna(subset=[col_preco])
    out = []
    for _, row in df.iterrows():
        d = pd.to_datetime(row[col_data]).strftime("%Y-%m-%d")
        out.append((d, "diesel", float(row[col_preco]), "anp", "R$/L"))
    # média nacional por data se sem filtro de UF
    if not uf_filtro:
        import collections
        acc = collections.defaultdict(list)
        for d, t, v, f, u in out:
            acc[d].append(v)
        out = [(d, "diesel", sum(vs) / len(vs), "anp", "R$/L") for d, vs in sorted(acc.items())]
    return out


# ---------------------------------------------------------------- Conversões
M3_POR_MMBTU = 26.8081
MMBTU_POR_BBL = 5.8
MWH_PARA_MMBTU = 0.29307  # 1 MMBTU = 0.29307 MWh -> US$/MWh * 0.29307? Não:
# TTF é cotado em EUR/MWh. 1 MMBTU = 0.293071 MWh => preço US$/MMBTU = EUR/MWh * 0.293071 * EURUSD


def ttf_eur_mwh_para_usd_mmbtu(preco_eur_mwh, eurusd):
    return preco_eur_mwh * 0.293071 * eurusd
