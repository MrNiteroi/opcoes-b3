"""Black-Scholes para opções europeias (sem dividendos), com o ano de 252 dias úteis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

DIAS_ANO = 252


def ncdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def npdf(x: float) -> float:
    return math.exp(-x * x / 2) / math.sqrt(2 * math.pi)


def _d1d2(S: float, K: float, T: float, r: float, vol: float) -> tuple[float, float]:
    d1 = (math.log(S / K) + (r + vol * vol / 2) * T) / (vol * math.sqrt(T))
    return d1, d1 - vol * math.sqrt(T)


def preco(tipo: str, S: float, K: float, T: float, r: float, vol: float) -> float:
    """Preço teórico. `tipo` é "CALL" ou "PUT"; T em anos; r e vol em fração (0.15 = 15%)."""
    tipo = tipo.upper()
    if T <= 0 or vol <= 0:
        return max(S - K, 0.0) if tipo == "CALL" else max(K - S, 0.0)
    if S <= 0:  # ativo sem valor: a call não vale nada e a put vale o strike descontado
        return 0.0 if tipo == "CALL" else K * math.exp(-r * T)
    d1, d2 = _d1d2(S, K, T, r, vol)
    if tipo == "CALL":
        return S * ncdf(d1) - K * math.exp(-r * T) * ncdf(d2)
    return K * math.exp(-r * T) * ncdf(-d2) - S * ncdf(-d1)


@dataclass
class Gregas:
    delta: float
    gamma: float
    vega: float   # variação do preço para +1 ponto percentual de volatilidade
    theta: float  # variação do preço por dia útil
    rho: float    # variação do preço para +1 ponto percentual de juros


def gregas(tipo: str, S: float, K: float, T: float, r: float, vol: float) -> Gregas:
    tipo = tipo.upper()
    if T <= 0 or vol <= 0 or S <= 0:
        itm = (S > K) if tipo == "CALL" else (S < K)
        return Gregas(delta=(1.0 if tipo == "CALL" else -1.0) if itm else 0.0,
                      gamma=0.0, vega=0.0, theta=0.0, rho=0.0)
    d1, d2 = _d1d2(S, K, T, r, vol)
    desc = K * math.exp(-r * T)
    gamma = npdf(d1) / (S * vol * math.sqrt(T))
    vega = S * npdf(d1) * math.sqrt(T) / 100
    decaimento = -S * npdf(d1) * vol / (2 * math.sqrt(T))
    if tipo == "CALL":
        return Gregas(ncdf(d1), gamma, vega, (decaimento - r * desc * ncdf(d2)) / DIAS_ANO,
                      desc * T * ncdf(d2) / 100)
    return Gregas(ncdf(d1) - 1, gamma, vega, (decaimento + r * desc * ncdf(-d2)) / DIAS_ANO,
                  -desc * T * ncdf(-d2) / 100)


def vol_implicita(tipo: str, premio: float, S: float, K: float, T: float, r: float) -> float | None:
    """Volatilidade que faz o preço teórico igualar o prêmio (bisseção). None se não houver."""
    lo, hi = 0.001, 5.0
    if T <= 0 or premio <= preco(tipo, S, K, T, r, lo) or premio >= preco(tipo, S, K, T, r, hi):
        return None
    for _ in range(100):
        meio = (lo + hi) / 2
        if preco(tipo, S, K, T, r, meio) > premio:
            hi = meio
        else:
            lo = meio
    return (lo + hi) / 2


def dias_uteis(de: date, ate: date, feriados: set[date] | None = None) -> int:
    """Dias úteis em (de, ate], sem fins de semana nem os feriados informados."""
    feriados = feriados or set()
    n, d = 0, de
    while d < ate:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in feriados:
            n += 1
    return n


def anos(de: date, ate: date, feriados: set[date] | None = None) -> float:
    return dias_uteis(de, ate, feriados) / DIAS_ANO


def vol_do_evento(vol_curta: float, T_curto: float, vol_longa: float, T_longo: float) -> tuple[float, float] | None:
    """Separa a volatilidade "normal" da variância de um evento (balanço, decisão etc.).

    Com dois vencimentos que contêm o mesmo evento:
        vol^2 * T = vol_base^2 * T + var_evento
    Devolve (vol_base anual, movimento do evento em fração: 1 desvio-padrão),
    ou None se os dados forem incoerentes (vencimento curto mais barato que o longo).
    """
    if T_longo <= T_curto:
        return None
    var_c, var_l = vol_curta ** 2 * T_curto, vol_longa ** 2 * T_longo
    base2 = (var_l - var_c) / (T_longo - T_curto)
    evento = var_c - base2 * T_curto
    if base2 <= 0 or evento <= 0:
        return None
    return math.sqrt(base2), math.sqrt(evento)
