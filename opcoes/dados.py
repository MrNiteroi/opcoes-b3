"""Fontes de dados públicas: cotações (Yahoo Finance via yfinance), cadeia de opções da
B3 (opcoes.net.br, endpoint público e não oficial) e Selic meta (Banco Central, SGS 432).

As cotações do Yahoo para a B3 chegam com cerca de 15 minutos de atraso.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

URL_CADEIA = ("https://opcoes.net.br/listaopcoes/completa?idAcao={acao}"
              "&listarVencimentos={lv}&cotacoes=true{venc}")
URL_SELIC = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json"


def ticker_yahoo(ticker: str) -> str:
    """PETR4 -> PETR4.SA. Tickers com sufixo (AAPL, ^BVSP, BTC-USD) ficam como estão."""
    t = ticker.strip().upper()
    if re.fullmatch(r"[A-Z]{4}\d{1,2}", t):
        return t + ".SA"
    return t


def cotacao(ticker: str) -> dict:
    """Último preço, fechamento anterior e variação do dia."""
    import yfinance as yf

    t = yf.Ticker(ticker_yahoo(ticker))
    fi = t.fast_info
    ultimo = float(fi["last_price"])
    anterior = float(fi["previous_close"])
    return {"ticker": ticker.upper(), "preco": ultimo, "anterior": anterior,
            "variacao": ultimo / anterior - 1 if anterior else None}


def historico(ticker: str, periodo: str = "6mo", intervalo: str = "1d"):
    """DataFrame com Open/High/Low/Close/Volume (pandas)."""
    import yfinance as yf

    return yf.Ticker(ticker_yahoo(ticker)).history(period=periodo, interval=intervalo)


def tendencia_do_dia(ticker: str) -> dict | None:
    """Variação na última hora, mínima e máxima do dia (barras de 5 minutos)."""
    df = historico(ticker, periodo="1d", intervalo="5m")
    if df is None or df.empty:
        return None
    ultimo = float(df["Close"].iloc[-1])
    uma_hora = df.iloc[-13:] if len(df) >= 13 else df
    return {"var_1h": ultimo / float(uma_hora["Open"].iloc[0]) - 1,
            "minima": float(df["Low"].min()), "maxima": float(df["High"].max())}


def selic() -> float:
    """Selic meta em fração (0.15 = 15% a.a.)."""
    with urllib.request.urlopen(URL_SELIC, timeout=20) as r:
        return float(json.load(r)[0]["valor"].replace(",", ".")) / 100


# ---------------------------------------------------------------- cadeia da B3
def _baixar(acao: str, venc: str | None) -> dict:
    url = URL_CADEIA.format(acao=acao.upper(), lv="true" if venc is None else "false",
                            venc="" if venc is None else f"&vencimentos={venc}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for tentativa in range(4):
        time.sleep(1 + 4 * tentativa)  # o site limita requisições (HTTP 429)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code != 429 or tentativa == 3:
                raise
    if not d.get("success"):
        raise RuntimeError(f"opcoes.net.br não retornou dados para {acao}")
    return d["data"]


def vencimentos(acao: str) -> list[dict]:
    """Vencimentos disponíveis: [{"data": "AAAA-MM-DD", "dias_uteis": int, "semanal": bool}]."""
    out = []
    for v in _baixar(acao, None)["vencimentos"]:
        attrs = v.get("dataAttributes", {})
        out.append({"data": v["value"], "dias_uteis": int(attrs.get("du") or 0),
                    "semanal": bool(attrs.get("w"))})
    return out


def _num(x):
    return x if isinstance(x, (int, float)) else None


def cadeia(acao: str, venc: str) -> list[dict]:
    """Opções de um vencimento. "ultimo" é o preço do ÚLTIMO NEGÓCIO (pode ser antigo),
    não o book de compra e venda: confira o spread na corretora antes de operar."""
    linhas = _baixar(acao, venc)["cotacoesOpcoes"]
    return [{"vencimento": venc, "ticker": r[0].split("_")[0], "tipo": r[2], "estilo": r[3],
             "moneyness": r[4], "strike": _num(r[5]), "dist": _num(r[6]), "ultimo": _num(r[8]),
             "negocios": _num(r[9]), "volume": _num(r[10]), "data": r[11]} for r in linhas]


def spot_implicito(ops: list[dict]) -> float | None:
    """Preço da ação deduzido da distância de cada strike informada pelo site."""
    for o in ops:
        if o["strike"] and o["dist"] is not None and o["dist"] > -1:
            return o["strike"] / (1 + o["dist"])
    return None


def movimento_implicito(ops: list[dict], spot: float) -> dict | None:
    """Straddle no strike mais próximo do spot: quanto o mercado embute de oscilação
    até o vencimento (put + call) / spot."""
    pares: dict[float, dict] = {}
    for o in ops:
        if o["ultimo"]:
            pares.setdefault(o["strike"], {})[o["tipo"]] = o
    completos = [k for k, v in pares.items() if "PUT" in v and "CALL" in v]
    if not completos:
        return None
    k = min(completos, key=lambda s: abs(s - spot))
    p, c = pares[k]["PUT"], pares[k]["CALL"]
    straddle = p["ultimo"] + c["ultimo"]
    return {"strike": k, "straddle": straddle, "movimento": straddle / spot,
            "data_put": p["data"], "data_call": c["data"]}
