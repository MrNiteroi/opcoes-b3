"""Painel de opções e ações da B3 (Streamlit).

Rode com:  streamlit run app.py
Somente leitura: nada aqui envia ordens. Não é recomendação de investimento.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from opcoes import alertas, bs, dados, payoff

st.set_page_config(page_title="Painel de opções B3", page_icon="📈", layout="wide")


# ---------------------------------------------------------------- cache de dados
@st.cache_data(ttl=3600, show_spinner=False)
def selic_cache() -> float | None:
    try:
        return dados.selic()
    except Exception:  # noqa: BLE001
        return None


@st.cache_data(ttl=300, show_spinner=False)
def cotacao_cache(ticker: str) -> dict | None:
    try:
        return dados.cotacao(ticker)
    except Exception:  # noqa: BLE001
        return None


@st.cache_data(ttl=600, show_spinner=False)
def vencimentos_cache(acao: str) -> list[dict]:
    return dados.vencimentos(acao)


@st.cache_data(ttl=600, show_spinner=False)
def cadeia_cache(acao: str, venc: str) -> list[dict]:
    return dados.cadeia(acao, venc)


@st.cache_data(ttl=300, show_spinner=False)
def historico_cache(ticker: str, periodo: str, intervalo: str) -> pd.DataFrame:
    return dados.historico(ticker, periodo, intervalo)


def pct(x: float, casas: int = 1) -> str:
    return f"{x * 100:.{casas}f}%".replace(".", ",")


def brl(x: float | None) -> str:
    if x is None:
        return "—"
    return f"R$ {x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------------------------------------------------------- barra lateral
with st.sidebar:
    st.header("Mercado")
    selic_auto = selic_cache()
    r = st.number_input("Juros (Selic, % a.a.)", 0.0, 50.0,
                        round((selic_auto or 0.15) * 100, 2), 0.25,
                        help="Preenchido com a Selic meta do Banco Central (SGS 432) quando disponível.") / 100
    st.caption("Fonte: BCB" if selic_auto else "BCB indisponível: valor padrão")
    st.divider()
    st.caption("Somente leitura. Cotações do Yahoo Finance com ~15 min de atraso; cadeia de "
               "opções do opcoes.net.br (último negócio). Não é recomendação de investimento.")

st.title("Painel de opções e ações da B3")
aba_payoff, aba_bs, aba_cadeia, aba_monitor = st.tabs(
    ["Payoff de estratégias", "Calculadora Black-Scholes", "Cadeia de opções", "Monitor e alertas"])


# ---------------------------------------------------------------- 1. payoff
with aba_payoff:
    c1, c2, c3, c4 = st.columns(4)
    ticker_p = c1.text_input("Ativo (opcional, para puxar o preço)", "PETR4", key="tk_payoff").upper()
    cot = cotacao_cache(ticker_p) if ticker_p else None
    spot = c2.number_input("Preço do ativo (R$)", 0.01, 1e6, round(cot["preco"], 2) if cot else 30.0, 0.1)
    vol = c3.number_input("Volatilidade (% a.a.)", 1.0, 300.0, 30.0, 1.0) / 100
    venc = c4.date_input("Vencimento", date.today() + timedelta(days=30), min_value=date.today())
    T = bs.anos(date.today(), venc)

    e1, e2 = st.columns([3, 1])
    nome = e1.selectbox("Estratégia pronta (preenche a tabela; depois edite à vontade)",
                        ("Montar do zero",) + payoff.NOMES_ESTRATEGIAS)
    recriar = e2.button("Recriar com o preço atual", width="stretch")
    if recriar or st.session_state.get("estrategia_base") != nome:
        st.session_state["estrategia_base"] = nome
        if nome == "Montar do zero":
            pernas0 = [payoff.Perna("CALL", 1, round(spot, 2), 0.0, 100)]
        else:
            pernas0 = payoff.estrategia(nome, spot)
        for p in pernas0:  # prêmio teórico como ponto de partida
            if p.tipo != "ACAO":
                p.premio = round(bs.preco(p.tipo, spot, p.strike, T, r, vol), 2)
            else:
                p.strike = round(spot, 2)
        st.session_state["pernas_df"] = pd.DataFrame(
            [{"Tipo": p.tipo, "Posição": "Compra" if p.lado == 1 else "Venda", "Strike / preço": p.strike,
              "Prêmio": p.premio, "Quantidade": p.qtd} for p in pernas0])

    tabela = st.data_editor(
        st.session_state["pernas_df"], num_rows="dynamic", width="stretch", key="editor_pernas",
        column_config={
            "Tipo": st.column_config.SelectboxColumn(options=list(payoff.TIPOS), required=True),
            "Posição": st.column_config.SelectboxColumn(options=["Compra", "Venda"], required=True),
            "Strike / preço": st.column_config.NumberColumn(min_value=0.0, format="%.2f",
                                                            help="Para ACAO, o preço de entrada"),
            "Prêmio": st.column_config.NumberColumn(min_value=0.0, format="%.2f", help="Por unidade; 0 para ação"),
            "Quantidade": st.column_config.NumberColumn(min_value=1, step=1),
        })
    custos = st.number_input("Custos totais (corretagem e emolumentos, R$)", 0.0, 1e6, 0.0, 1.0)

    pernas = []
    for _, row in tabela.dropna().iterrows():
        try:
            pernas.append(payoff.Perna(row["Tipo"], 1 if row["Posição"] == "Compra" else -1,
                                       float(row["Strike / preço"]), float(row["Prêmio"]), int(row["Quantidade"])))
        except (ValueError, KeyError):
            continue

    if pernas:
        precos = payoff.grade(pernas, spot)
        no_venc = [payoff.resultado(pernas, s, custos=custos) for s in precos]
        hoje = [payoff.resultado(pernas, s, T, r, vol, custos) for s in precos]
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=precos, y=no_venc, name="No vencimento", line=dict(width=3)))
        if T > 0:
            fig.add_trace(go.Scatter(x=precos, y=hoje, name="Hoje (Black-Scholes)", line=dict(dash="dash")))
        fig.add_hline(y=0, line_color="gray", line_width=1)
        fig.add_vline(x=spot, line_color="gray", line_dash="dot", annotation_text="preço atual")
        refs = [spot] + [p.strike for p in pernas]
        lim = min(refs) * 0.8, max(refs) * 1.2
        fig.update_layout(xaxis_title="Preço do ativo (R$)", yaxis_title="Resultado (R$)",
                          xaxis_range=list(lim), height=430, margin=dict(t=30, b=10),
                          legend=dict(orientation="h", y=1.08), hovermode="x unified")
        st.plotly_chart(fig, width="stretch")

        ext = payoff.extremos(pernas, precos, custos)
        be = payoff.pontos_equilibrio(pernas, precos, custos)
        fluxo = payoff.fluxo_inicial(pernas)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Montagem", brl(abs(fluxo)), "crédito" if fluxo > 0 else "débito",
                  delta_color="normal" if fluxo > 0 else "inverse")
        m2.metric("Ganho máximo", "Ilimitado" if ext["ganho_max"] is None else brl(ext["ganho_max"]))
        m3.metric("Perda máxima", "Ilimitada" if ext["perda_max"] is None else brl(ext["perda_max"]))
        m4.metric("Ponto(s) de equilíbrio", ", ".join(brl(x) for x in be) or "—")
        st.caption("O resultado no vencimento não depende da volatilidade; a curva de hoje usa a "
                   "volatilidade informada e o tempo até o vencimento em dias úteis.")


# ---------------------------------------------------------------- 2. Black-Scholes
with aba_bs:
    c1, c2, c3 = st.columns(3)
    tipo = c1.radio("Tipo", ["CALL", "PUT"], horizontal=True)
    S = c1.number_input("Preço do ativo (R$)", 0.01, 1e6, 30.0, 0.1, key="bs_S")
    K = c2.number_input("Strike (R$)", 0.01, 1e6, 30.0, 0.1, key="bs_K")
    du = c2.number_input("Dias úteis até o vencimento", 0, 2000, 21, 1)
    vol_bs = c3.number_input("Volatilidade (% a.a.)", 1.0, 300.0, 30.0, 1.0, key="bs_vol") / 100
    Tb = du / bs.DIAS_ANO
    g = bs.gregas(tipo, S, K, Tb, r, vol_bs)
    st.subheader(f"Preço teórico: {brl(bs.preco(tipo, S, K, Tb, r, vol_bs))}")
    g1, g2, g3, g4, g5 = st.columns(5)
    g1.metric("Delta", f"{g.delta:.3f}")
    g2.metric("Gamma", f"{g.gamma:.4f}")
    g3.metric("Vega (por 1 p.p.)", f"{g.vega:.3f}")
    g4.metric("Theta (por dia útil)", f"{g.theta:.3f}")
    g5.metric("Rho (por 1 p.p.)", f"{g.rho:.3f}")

    st.markdown("**Volatilidade implícita**: informe o prêmio negociado.")
    premio = st.number_input("Prêmio (R$)", 0.0, 1e6, 1.50, 0.01)
    iv = bs.vol_implicita(tipo, premio, S, K, Tb, r)
    st.write(f"Volatilidade implícita: **{pct(iv)} a.a.**" if iv else
             "Prêmio fora do intervalo possível para esses dados.")

    with st.expander("Volatilidade de um evento (balanço, decisão de juros...)"):
        st.write("Com dois vencimentos que contêm o mesmo evento, separa a volatilidade "
                 "\"normal\" do movimento que o mercado embute para o evento.")
        e1, e2 = st.columns(2)
        v_c = e1.number_input("Vol. implícita do vencimento curto (%)", 1.0, 500.0, 60.0) / 100
        d_c = e1.number_input("Dias úteis até o vencimento curto", 1, 500, 3)
        v_l = e2.number_input("Vol. implícita do vencimento longo (%)", 1.0, 500.0, 40.0) / 100
        d_l = e2.number_input("Dias úteis até o vencimento longo", 2, 500, 8)
        res = bs.vol_do_evento(v_c, d_c / bs.DIAS_ANO, v_l, d_l / bs.DIAS_ANO)
        if res:
            st.write(f"Volatilidade sem o evento: **{pct(res[0])} a.a.** · movimento embutido "
                     f"no evento: **±{pct(res[1])}** (1 desvio-padrão). Depois do evento, a "
                     f"volatilidade tende a cair para perto da base (*IV crush*).")
        else:
            st.write("Dados incoerentes: o vencimento curto precisa ter mais variância por dia que o longo.")


# ---------------------------------------------------------------- 3. cadeia
with aba_cadeia:
    c1, c2 = st.columns([1, 2])
    acao = c1.text_input("Ação (código da B3)", "PETR4", key="tk_cadeia").upper()
    try:
        vencs = vencimentos_cache(acao)
    except Exception as e:  # noqa: BLE001
        vencs = []
        st.error(f"Não consegui listar os vencimentos de {acao}: {e}")
    if vencs:
        rotulos = [f"{v['data']} ({v['dias_uteis']} d.u.{', semanal' if v['semanal'] else ''})" for v in vencs]
        padrao = next((i for i, x in enumerate(vencs) if x["dias_uteis"] > 0), 0)
        escolha = c2.selectbox("Vencimento", range(len(vencs)), index=padrao, format_func=lambda i: rotulos[i])
        v = vencs[escolha]
        with st.spinner("Buscando a cadeia (o site limita a frequência de consultas)..."):
            ops = cadeia_cache(acao, v["data"])
        spot_c = dados.spot_implicito(ops)
        f1, f2, f3 = st.columns(3)
        tipo_f = f1.radio("Mostrar", ["Ambos", "CALL", "PUT"], horizontal=True)
        faixa = f2.slider("Distância máxima do strike (%)", 1, 50, 15)
        so_negociadas = f3.toggle("Só opções com negócio", value=True)
        df = pd.DataFrame(ops)
        if not df.empty:
            if tipo_f != "Ambos":
                df = df[df["tipo"] == tipo_f]
            df = df[df["dist"].abs() * 100 <= faixa]
            if so_negociadas:
                df = df[df["ultimo"].notna()]
            if spot_c:
                mi = dados.movimento_implicito(ops, spot_c)
                st.write(f"Preço implícito do ativo: **{brl(spot_c)}**" + (
                    f" · straddle no strike {brl(mi['strike'])} custa {brl(mi['straddle'])}: o mercado "
                    f"embute **±{pct(mi['movimento'])}** até o vencimento." if mi else ""))
                if v["dias_uteis"]:
                    T_c = v["dias_uteis"] / bs.DIAS_ANO
                    df["vol_impl"] = [
                        (lambda iv: round(iv * 100, 1) if iv else None)(
                            bs.vol_implicita(o.tipo, o.ultimo, spot_c, o.strike, T_c, r))
                        if o.ultimo and o.strike else None for o in df.itertuples()]
            df["dist"] = (df["dist"] * 100).round(1)
            nomes = {"ticker": "Código", "tipo": "Tipo", "estilo": "Estilo", "moneyness": "Moneyness",
                     "strike": "Strike", "dist": "Distância (%)", "ultimo": "Último negócio (R$)",
                     "negocios": "Negócios", "volume": "Volume (R$)", "data": "Data do negócio",
                     "vol_impl": "Vol. implícita (%)"}
            st.dataframe(df.drop(columns=["vencimento"]).rename(columns=nomes), width="stretch", hide_index=True)
            st.caption("O último negócio pode ser antigo (veja a data). A volatilidade implícita usa esse "
                       "preço e o preço implícito do ativo; confira o book na corretora antes de operar.")


# ---------------------------------------------------------------- 4. monitor
with aba_monitor:
    lista = st.text_input("Ativos (separados por vírgula)", "PETR4, VALE3, ITUB4, BBAS3, ^BVSP")
    tickers = [t.strip().upper() for t in lista.split(",") if t.strip()]
    linhas = []
    for t in tickers:
        c = cotacao_cache(t)
        linhas.append({"Ativo": t, "Preço": c["preco"] if c else None,
                       "Fechamento anterior": c["anterior"] if c else None,
                       "Variação %": round(c["variacao"] * 100, 2) if c and c["variacao"] is not None else None})
    st.dataframe(pd.DataFrame(linhas), width="stretch", hide_index=True)
    if st.button("Atualizar cotações"):
        cotacao_cache.clear()
        st.rerun()

    if tickers:
        g1, g2 = st.columns([1, 3])
        sel = g1.selectbox("Gráfico", tickers)
        periodo = g1.selectbox("Período", ["1d", "5d", "1mo", "6mo", "1y", "5y"], index=3)
        intervalo = {"1d": "5m", "5d": "30m"}.get(periodo, "1d")
        hist = historico_cache(sel, periodo, intervalo)
        if hist is not None and not hist.empty:
            fig = go.Figure(go.Candlestick(x=hist.index, open=hist["Open"], high=hist["High"],
                                           low=hist["Low"], close=hist["Close"], name=sel))
            fig.update_layout(height=420, margin=dict(t=20, b=10), xaxis_rangeslider_visible=False)
            g2.plotly_chart(fig, width="stretch")

    st.subheader("Alertas de preço")
    st.write("Monte as regras aqui e baixe o arquivo para o monitor, que roda no terminal durante o "
             "pregão e avisa por popup e Telegram: `python monitor_alertas.py --regras alertas.json`.")
    base = pd.DataFrame([{"Ativo": t, "Avisar abaixo de (R$)": "", "Avisar acima de (R$)": "",
                          "Queda em 1 h (%)": 0.0} for t in tickers[:3]])
    regras_df = st.data_editor(base, num_rows="dynamic", width="stretch", key="editor_regras",
                               column_config={"Avisar abaixo de (R$)": st.column_config.TextColumn(
                                   help="Um ou mais níveis separados por espaço"),
                                   "Avisar acima de (R$)": st.column_config.TextColumn(
                                   help="Um ou mais níveis separados por espaço")})

    def niveis(txt) -> list[float]:
        try:
            return [float(x.replace(",", ".")) for x in str(txt or "").split()]
        except ValueError:
            return []

    regras = [alertas.Regra(str(row["Ativo"]).upper(), niveis(row["Avisar abaixo de (R$)"]),
                            niveis(row["Avisar acima de (R$)"]), float(row["Queda em 1 h (%)"] or 0))
              for _, row in regras_df.iterrows() if str(row["Ativo"] or "").strip()]
    status = []
    for rg in regras:
        c = cotacao_cache(rg.ativo)
        hits = alertas.disparos(rg, c["preco"]) if c else []
        status.append({"Ativo": rg.ativo, "Preço": c["preco"] if c else None,
                       "Agora": " · ".join(m for _, m in hits) or "nenhum nível atingido"})
    if status:
        st.dataframe(pd.DataFrame(status), width="stretch", hide_index=True)
    import json as _json
    st.download_button("Baixar alertas.json", _json.dumps(
        {"alertas": [{"ativo": rg.ativo, "abaixo": rg.abaixo, "acima": rg.acima,
                      "queda_1h_pct": rg.queda_1h_pct} for rg in regras]}, indent=2, ensure_ascii=False),
        file_name="alertas.json", mime="application/json")
