"""Estratégias com várias pernas: resultado no vencimento e antes dele (Black-Scholes)."""

from __future__ import annotations

from dataclasses import dataclass

from . import bs

TIPOS = ("CALL", "PUT", "ACAO")


@dataclass
class Perna:
    tipo: str          # "CALL", "PUT" ou "ACAO"
    lado: int          # +1 compra, -1 venda
    strike: float      # para "ACAO", o preço de entrada
    premio: float      # prêmio pago/recebido por unidade (0 para ação)
    qtd: int = 100

    def __post_init__(self):
        self.tipo = self.tipo.upper()
        if self.tipo not in TIPOS:
            raise ValueError(f"tipo inválido: {self.tipo}")
        if self.lado not in (1, -1):
            raise ValueError("lado deve ser +1 (compra) ou -1 (venda)")


def no_vencimento(perna: Perna, S: float) -> float:
    if perna.tipo == "ACAO":
        unit = S - perna.strike
    elif perna.tipo == "CALL":
        unit = max(S - perna.strike, 0.0) - perna.premio
    else:
        unit = max(perna.strike - S, 0.0) - perna.premio
    return perna.lado * perna.qtd * unit


def antes(perna: Perna, S: float, T: float, r: float, vol: float) -> float:
    """Resultado marcado a mercado hoje, com T anos até o vencimento."""
    if perna.tipo == "ACAO":
        return no_vencimento(perna, S)
    valor = bs.preco(perna.tipo, S, perna.strike, T, r, vol)
    return perna.lado * perna.qtd * (valor - perna.premio)


def resultado(pernas: list[Perna], S: float, T: float = 0.0, r: float = 0.0, vol: float = 0.0,
              custos: float = 0.0) -> float:
    if T > 0 and vol > 0:
        total = sum(antes(p, S, T, r, vol) for p in pernas)
    else:
        total = sum(no_vencimento(p, S) for p in pernas)
    return total - custos


def fluxo_inicial(pernas: list[Perna]) -> float:
    """Caixa na montagem: negativo = débito (você paga), positivo = crédito (você recebe)."""
    return -sum(p.lado * p.qtd * (p.premio if p.tipo != "ACAO" else p.strike) for p in pernas)


def grade(pernas: list[Perna], spot: float, pontos: int = 401) -> list[float]:
    referencias = [spot] + [p.strike for p in pernas]
    alto = max(referencias) * 1.6
    return [alto * i / (pontos - 1) for i in range(pontos)]


def pontos_equilibrio(pernas: list[Perna], precos: list[float], custos: float = 0.0) -> list[float]:
    """Preços em que o resultado no vencimento cruza zero (interpolação linear)."""
    vals = [resultado(pernas, s, custos=custos) for s in precos]
    out = []
    for (s0, v0), (s1, v1) in zip(zip(precos, vals), zip(precos[1:], vals[1:])):
        if v0 == 0:
            out.append(s0)
        elif v0 * v1 < 0:
            out.append(s0 + (s1 - s0) * (-v0) / (v1 - v0))
    return sorted(set(round(x, 2) for x in out))


def extremos(pernas: list[Perna], precos: list[float], custos: float = 0.0) -> dict:
    """Ganho e perda máximos no vencimento. Marca como ilimitado quando o resultado
    continua crescendo (ou caindo) no fim da grade, que vai até 1,6x o maior preço."""
    vals = [resultado(pernas, s, custos=custos) for s in precos]
    inclinacao = vals[-1] - vals[-2]
    return {
        "ganho_max": None if inclinacao > 1e-9 else max(vals),
        "perda_max": None if inclinacao < -1e-9 else min(vals),
    }


def estrategia(nome: str, spot: float, premios: dict[str, float] | None = None, qtd: int = 100) -> list[Perna]:
    """Estratégias prontas com strikes em torno do spot. Os prêmios são de exemplo:
    troque pelos preços do mercado (ou calcule com bs.preco)."""
    s = round(spot, 2)
    passo = round(max(spot * 0.05, 0.01), 2)
    p = premios or {}
    modelos = {
        "Compra de call": [Perna("CALL", 1, s, p.get("call", 0.0), qtd)],
        "Compra de put": [Perna("PUT", 1, s, p.get("put", 0.0), qtd)],
        "Venda coberta": [Perna("ACAO", 1, s, 0.0, qtd), Perna("CALL", -1, s + passo, p.get("call_otm", 0.0), qtd)],
        "Put protetora": [Perna("ACAO", 1, s, 0.0, qtd), Perna("PUT", 1, s - passo, p.get("put_otm", 0.0), qtd)],
        "Trava de alta com calls": [Perna("CALL", 1, s, p.get("call", 0.0), qtd),
                                    Perna("CALL", -1, s + passo, p.get("call_otm", 0.0), qtd)],
        "Trava de baixa com puts": [Perna("PUT", 1, s, p.get("put", 0.0), qtd),
                                    Perna("PUT", -1, s - passo, p.get("put_otm", 0.0), qtd)],
        "Straddle comprado": [Perna("CALL", 1, s, p.get("call", 0.0), qtd), Perna("PUT", 1, s, p.get("put", 0.0), qtd)],
        "Strangle comprado": [Perna("CALL", 1, s + passo, p.get("call_otm", 0.0), qtd),
                              Perna("PUT", 1, s - passo, p.get("put_otm", 0.0), qtd)],
    }
    if nome not in modelos:
        raise KeyError(nome)
    return modelos[nome]


NOMES_ESTRATEGIAS = ("Compra de call", "Compra de put", "Venda coberta", "Put protetora",
                     "Trava de alta com calls", "Trava de baixa com puts",
                     "Straddle comprado", "Strangle comprado")
