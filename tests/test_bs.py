import math
from datetime import date

import pytest

from opcoes import bs


def test_paridade_put_call():
    S, K, T, r, vol = 30.0, 31.0, 0.25, 0.12, 0.35
    call, put = bs.preco("CALL", S, K, T, r, vol), bs.preco("PUT", S, K, T, r, vol)
    assert call - put == pytest.approx(S - K * math.exp(-r * T), abs=1e-9)


def test_vencimento_e_valor_intrinseco():
    assert bs.preco("CALL", 32, 30, 0, 0.1, 0.3) == 2
    assert bs.preco("PUT", 32, 30, 0, 0.1, 0.3) == 0


@pytest.mark.parametrize("tipo", ["CALL", "PUT"])
def test_vol_implicita_recupera_a_vol(tipo):
    premio = bs.preco(tipo, 30, 29, 0.2, 0.1, 0.42)
    assert bs.vol_implicita(tipo, premio, 30, 29, 0.2, 0.1) == pytest.approx(0.42, abs=1e-6)


def test_vol_implicita_fora_do_intervalo():
    assert bs.vol_implicita("CALL", 0.0, 30, 40, 0.1, 0.1) is None


def test_gregas_sinais():
    c, p = bs.gregas("CALL", 30, 30, 0.25, 0.1, 0.3), bs.gregas("PUT", 30, 30, 0.25, 0.1, 0.3)
    assert 0 < c.delta < 1 and -1 < p.delta < 0
    assert c.delta - p.delta == pytest.approx(1)
    assert c.gamma == pytest.approx(p.gamma) and c.vega == pytest.approx(p.vega)
    assert c.theta < 0


def test_dias_uteis_pula_fim_de_semana_e_feriado():
    # sexta 04/12/2026 -> sexta 11/12/2026: 5 dias úteis; com um feriado, 4
    assert bs.dias_uteis(date(2026, 12, 4), date(2026, 12, 11)) == 5
    assert bs.dias_uteis(date(2026, 12, 4), date(2026, 12, 11), {date(2026, 12, 8)}) == 4


def test_vol_do_evento():
    base, evento, T1, T2 = 0.30, 0.05, 3 / 252, 10 / 252
    v1 = math.sqrt((base ** 2 * T1 + evento ** 2) / T1)
    v2 = math.sqrt((base ** 2 * T2 + evento ** 2) / T2)
    vb, ev = bs.vol_do_evento(v1, T1, v2, T2)
    assert vb == pytest.approx(base) and ev == pytest.approx(evento)
