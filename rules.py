# CVU Monitor — Atualização automática diária dos índices e CVUs

Sistema que coleta diariamente os tickers que compõem o CVU das usinas
termoelétricas (REN ANEEL 1093/2024), apura os índices mensais "m-1" conforme
as regras regulatórias, calcula o CVU por usina e gera um Excel atualizado.

O motor de cálculo replica exatamente a álgebra da planilha `CVU_calculo.xlsx`
(validado: 27/27 usinas a gás da aba CONJUNTURAL com diferença < R$0,01).

## Instalação (uma vez)

```bash
pip install -r requirements.txt
```

Opcional (recomendado): criar uma chave gratuita da EIA em
https://www.eia.gov/opendata/register.php e definir:

```bash
# Windows (PowerShell):  [System.Environment]::SetEnvironmentVariable("EIA_API_KEY","SUA_CHAVE","User")
# Linux/Mac:             export EIA_API_KEY=SUA_CHAVE
```

## Uso diário

```bash
python main.py
```

O que acontece em cada rodada:
1. **Coleta** — PTAX (API BCB), HH/Brent/TTF/JKM/EURUSD (Yahoo Finance,
   com fallback EIA), Diesel (dados abertos ANP). Tudo gravado em `data/cvu.db`
   (SQLite) com histórico completo.
2. **Apuração m-1** — média mensal dos dias úteis para PTAX/Brent/NBP/JKM/TTF;
   fechamento do antepenúltimo dia útil para o HH; conversões de unidade
   (TTF EUR/MWh → US$/MMBTU via EURUSD).
3. **Cálculo** — P_Ref e CVU para as 157 usinas do cadastro
   (`config/usinas.csv`, extraído da sua planilha), nos três modos:
   conjuntural, estrutural e merchant.
4. **Saída** — `output/CVU_atualizado.xlsx` com aba de índices + uma aba por modo.

Falha em um coletor **não derruba a rodada**: o sistema usa o último dado
disponível no banco e lista o aviso no final.

## Acurácia sem assinatura Platts

| Ticker | Fonte | Acurácia |
|---|---|---|
| PTAX | API oficial BCB | 100% |
| HH | NG=F (Yahoo) / EIA | ~100% (mesma referência NYMEX) |
| Brent | BZ=F / EIA spot | desvio típico < 1% vs Dated Brent |
| TTF | TTF=F convertido | desvio típico 1–3% vs Platts |
| JKM | JKM=F (liquida contra o Platts) ou TTF+spread | 1–3% |
| NBP | TTF + spread calibrado | 2–4% |
| Diesel / Óleo Comb. | dados abertos ANP | 100% |

### Calibração mensal (reduz o erro para ~1%)

Quando a CCEE publicar os índices oficiais do mês (deck do PMO), rode:

```bash
python calibrate.py 2026-05 --hh 3.04 --brent 104.108 --ttf 16.046 --jkm 17.79 --nbp 8.75 --ptax 4.9837
```

O sistema compara proxy × oficial, aprende um fator de correção por ticker
(média móvel) e os spreads JKM–TTF / NBP–TTF, aplicando-os automaticamente
nas rodadas seguintes. Com 2–3 meses de histórico o proxy calibrado converge.

## Agendamento diário

**Windows** — Agendador de Tarefas → Nova tarefa → diária 09:30 →
Ação: `python C:\caminho\cvu_monitor\main.py`
(ou importe o `agendar_windows.bat` incluído).

**Linux/Mac** — `crontab -e`:
```
30 9 * * 1-5 cd /caminho/cvu_monitor && python3 main.py >> logs.txt 2>&1
```

**Nuvem (grátis)** — suba a pasta para um repositório GitHub privado:
o workflow `.github/workflows/diario.yml` já roda às 09:30 BRT nos dias úteis
e anexa o Excel como artefato.

## Estrutura

```
cvu_monitor/
├── main.py            # orquestrador diário
├── collectors.py      # BCB, Yahoo, EIA, ANP
├── rules.py           # regras de apuração REN 1093/2024
├── cvu.py             # motor de cálculo por usina
├── calibrate.py       # ancoragem mensal nos valores oficiais CCEE
├── db.py              # SQLite (data/cvu.db)
├── config/
│   ├── tickers.yaml   # fontes e regras por ticker
│   └── usinas.csv     # cadastro de 157 usinas (da sua planilha)
└── output/CVU_atualizado.xlsx
```

## Manutenção do cadastro

Novas usinas ou mudança de parâmetros (a–e, ce, O&M, PT, MD): edite
`config/usinas.csv` diretamente — não precisa tocar no código.

## Limitações conhecidas

- **Óleo Combustível A1 (preço produtor/importador ANP)**: a ANP publica
  esses dados em painel dinâmico cuja URL de download muda; o coletor de
  diesel já funciona e o de óleo combustível segue o mesmo padrão — ajustar
  a URL em `collectors.py` quando a ANP reorganizar os arquivos.
- Os valores diários são *estimativas em tempo real* do índice m-1 em formação;
  o valor regulatório definitivo só existe no fechamento do mês (e é com ele
  que a calibração ancora o sistema).
