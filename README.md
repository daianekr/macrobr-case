# MacroBR — Selic x IPCA x Dólar (BCB/SGS)

Dashboard e pipeline simples para acompanhar **Selic (meta)**, **inflação (IPCA)** e **câmbio (USD/BRL)** ao longo do tempo usando dados públicos do **Banco Central do Brasil (SGS)**.

> Objetivo: demonstrar capacidade de **consumo de API**, **tratamento e padronização de dados**, **engenharia de features para séries temporais** e **entrega de visualização** com Streamlit.

---

## Demo (screenshots)

- Demo 
  ![Demo](assets/demo.gif)

- Séries + KPIs  
  ![Séries](assets/dashboard_series.png)

- Relações (correlação, dispersão, correlação móvel)  
  ![Relações](assets/dashboard_relacoes.png)

---

## O que este projeto entrega

- Pipeline: **API → raw parquet → dataset mensal processado**
- Dataset final (mensal) com métricas derivadas
- Dashboard Streamlit com:
  - filtro de período
  - KPIs (valor atual + variação)
  - abas **Séries / Relações / Dados**
  - dispersões (scatter) e correlação móvel (12m)
  - download CSV do período filtrado

---

## Fontes de dados (BCB/SGS)

Este projeto consome séries oficiais do SGS (Sistema Gerenciador de Séries Temporais):

- **Selic meta**: série `432`
- **IPCA variação mensal (%)**: série `433`
- **USD/BRL (venda)**: série `1`

---

## Arquitetura e fluxo de dados

BCB/SGS API (JSON)
  |
  v
data/raw/sgs_<serie>.parquet              (staging/bronze)
  |
  v
data/processed/macro_monthly.parquet      (dataset final/silver)
  |
  v
Streamlit (app.py)                        (consumo/visualização)

### Principais transformações

- Padronização de datas e valores numéricos (tratando decimal pt-BR)
- Agregação mensal (último valor do mês para séries diárias)
- Cálculo de métricas derivadas:
  - `ipca_12m`: inflação acumulada em 12 meses (a partir do IPCA mensal)
  - `selic_real_aprox`: `selic_meta_aa - ipca_12m`
  - `usd_mom_pct`: variação do dólar mês contra mês (%)
  - `usd_yoy_pct`: variação do dólar ano contra ano (%)
  - deltas mês a mês (pp/valor): `selic_delta_pp`, `ipca12m_delta_pp`, `usd_delta`

---

## Estrutura do repositório

```text
macrobr-case/
  app.py
  src/
    sgs.py
    pipeline.py
  data/
    raw/
    processed/
  assets/
    dashboard_series.png
    dashboard_relacoes.png
  requirements.txt
  README.md
```
---

## Como rodar localmente

### 1) Criar ambiente e instalar dependências
```bash
python -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt
```

### 2) Rodar o pipeline (gera os parquets)
```bash
python -m src.pipeline
```

### 3) Subir o dashboard
```bash
streamlit run app.py
```

## Licença

Uso livre para fins educacionais e portfólio. Dados pertencem às fontes oficiais do Banco Central do Brasil (SGS).


## Decisões técnicas:

- Retry/backoff e timeout para lidar com instabilidade/latência da API do BCB.

- Extração em chunks (janelas de alguns anos por requisição) para evitar timeouts.

- Parsing numérico robusto para suportar formatos pt-BR (4,25) e en-US (5.17) sem “quebrar” decimais.