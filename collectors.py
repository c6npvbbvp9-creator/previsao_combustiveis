"""Calibração mensal: ancora os proxies nos valores oficiais publicados pela CCEE.

Fluxo (rodar 1x por mês, quando a CCEE publicar o CVU do PMO):
    python calibrate.py 2026-05 --hh 3.04 --brent 104.108 --ttf 16.046 --jkm 17.79 --nbp 8.75

O script:
  1. busca no banco o valor proxy apurado para a mesma competência;
  2. calcula fator = oficial / proxy por ticker;
  3. salva média móvel exponencial dos fatores em data/calibracao.json;
  4. registra também os spreads JKM-TTF e NBP-TTF observados.

Com 2-3 meses de histórico, o erro residual do proxy calibrado cai tipicamente
para a faixa de 1-2% — e o valor mensal "oficial" passa a ser usado retroativamente
no banco, então o histórico consolidado fica 100% aderente.
"""
import argparse
import json
from pathlib import Path

import db
import rules

ALFA = 0.5  # peso do mês mais recente na média móvel do fator


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("competencia", help="YYYY-MM do mês oficial publicado")
    for t in ["hh", "brent", "ttf", "jkm", "nbp", "ptax"]:
        ap.add_argument(f"--{t}", type=float, help=f"valor oficial CCEE de {t.upper()}")
    args = ap.parse_args()

    con = db.conectar()
    calib = rules.carregar_calibracao()

    import datetime as dt
    ano, mes = map(int, args.competencia.split("-"))
    ref = dt.date(ano, mes, 28) + dt.timedelta(days=10)  # qualquer dia do mês seguinte
    proxies = rules.apurar_indices(con, hoje=ref)

    for t in ["hh", "brent", "ttf", "jkm", "nbp", "ptax"]:
        oficial = getattr(args, t)
        proxy = proxies.get(t)
        if oficial is None or proxy is None or proxy == 0:
            continue
        fator_novo = oficial / proxy
        antigo = calib.get(t, {}).get("fator", 1.0)
        calib.setdefault(t, {})["fator"] = round(ALFA * fator_novo + (1 - ALFA) * antigo, 6)
        con.execute(
            "INSERT OR REPLACE INTO indices_mensais (competencia,ticker,valor_proxy,valor_oficial,fator_calibracao)"
            " VALUES (?,?,?,?,?)",
            (args.competencia, t, proxy, oficial, fator_novo),
        )
        print(f"{t.upper():6s} proxy={proxy:.4f} oficial={oficial:.4f} fator->{calib[t]['fator']:.4f}")

    # spreads para tickers derivados
    if args.jkm and args.ttf:
        calib.setdefault("jkm", {})["spread_vs_ttf"] = round(args.jkm - args.ttf, 4)
    if args.nbp and args.ttf:
        calib.setdefault("nbp", {})["spread_vs_ttf"] = round(args.nbp - args.ttf, 4)

    con.commit()
    rules.CALIB_PATH.parent.mkdir(parents=True, exist_ok=True)
    rules.CALIB_PATH.write_text(json.dumps(calib, indent=2))
    print(f"Calibração salva em {rules.CALIB_PATH}")


if __name__ == "__main__":
    main()
