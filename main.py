"""Motor de cálculo do CVU por usina, replicando a álgebra da planilha CVU_calculo.xlsx.

Gás natural (REN 1093/2024, §3º-I):
    P_Ref = (a·HH + b·Brent + c·NBP + d·JKM + e·TTF) × PTAX   [R$/MMBTU]
    CVU   = P_Ref × ce + O&M          (ce já em MMBTU/MWh na planilha; PT e MD quando houver)

Óleo combustível / diesel:
    P_Ref vem da ANP (R$/kg ou R$/L); CVU = (P_Ref + PT + MD) × ce + O&M
"""
import csv
from pathlib import Path

USINAS_CSV = Path(__file__).parent / "config" / "usinas.csv"


def carregar_usinas():
    with open(USINAS_CSV, encoding="utf-8") as f:
        return [dict(r) for r in csv.DictReader(f)]


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def calcular_cvu(indices):
    """indices: saída de rules.apurar_indices(). Retorna lista de dicts por usina."""
    out = []
    for u in carregar_usinas():
        tipo = (u["tipo_comb"] or "").lower()
        a, b, c, d, e = (_f(u[k]) for k in "abcde")
        pt, md, ce, om = _f(u["pt"]), _f(u["md"]), _f(u["ce"]), _f(u["om"])
        p_ref = None

        coef_e, coef_f = _f(u.get("coef_e")), _f(u.get("coef_f"))
        fe, ff = _f(u.get("fator_e_val")) or 1, _f(u.get("fator_f_val")) or 1
        if "gas" in tipo or any((a, b, c, d, e, coef_e, coef_f)):
            comps = {
                "hh": (a, indices.get("hh")),
                "brent": (b, indices.get("brent_bbl")),  # planilha usa US$/bbl; ce absorve unidade
                "nbp": (c, indices.get("nbp")),
                "jkm": (d, indices.get("jkm")),
                "ttf": (e, indices.get("ttf")),
            }
            soma, ok = 0.0, True
            for peso, val in comps.values():
                if peso:
                    if val is None:
                        ok = False
                        break
                    soma += peso * val
            if ok and indices.get("ptax"):
                # termos aditivos da planilha: + coef_E·fatorE + coef_F·fatorF
                p_ref = (soma + coef_e * fe + coef_f * ff) * indices["ptax"]
        elif "diesel" in tipo:
            p_ref = indices.get("diesel")
        elif "oleo" in tipo or "óleo" in tipo:
            p_ref = indices.get("oleo_combustivel")
        # carvão, biomassa, demais comb: contratos específicos -> sem P_Ref de mercado

        cvu = (p_ref + pt + md) * ce + om if p_ref is not None else None
        out.append({
            "modo": u["modo"], "codigo": u["codigo"], "usina": u["usina"],
            "tipo_comb": u["tipo_comb"], "p_ref": p_ref, "cvu": cvu,
        })
    return out
