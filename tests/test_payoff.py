import pytest

from opcoes import alertas, payoff
from opcoes.payoff import Perna


def test_put_comprada():
    pernas = [Perna("PUT", 1, 20, 0.45, 100)]
    assert payoff.resultado(pernas, 18) == pytest.approx((2 - 0.45) * 100)
    assert payoff.resultado(pernas, 25) == pytest.approx(-45)
    precos = payoff.grade(pernas, 20)
    assert payoff.pontos_equilibrio(pernas, precos) == [19.55]
    ext = payoff.extremos(pernas, precos)
    assert ext["perda_max"] == pytest.approx(-45)
    assert ext["ganho_max"] == pytest.approx((20 - 0.45) * 100)


def test_trava_de_baixa_tem_ganho_e_perda_limitados():
    pernas = [Perna("PUT", 1, 20, 0.45, 100), Perna("PUT", -1, 19, 0.15, 100)]
    precos = payoff.grade(pernas, 20)
    ext = payoff.extremos(pernas, precos)
    assert ext["ganho_max"] == pytest.approx((1 - 0.30) * 100)
    assert ext["perda_max"] == pytest.approx(-30)
    assert payoff.fluxo_inicial(pernas) == pytest.approx(-30)


def test_call_vendida_tem_perda_ilimitada():
    pernas = [Perna("CALL", -1, 30, 1.0, 100)]
    assert payoff.extremos(pernas, payoff.grade(pernas, 30))["perda_max"] is None


def test_venda_coberta():
    pernas = [Perna("ACAO", 1, 30, 0, 100), Perna("CALL", -1, 32, 0.8, 100)]
    assert payoff.resultado(pernas, 40) == pytest.approx((32 - 30 + 0.8) * 100)


def test_estrategias_prontas_existem():
    for nome in payoff.NOMES_ESTRATEGIAS:
        assert payoff.estrategia(nome, 30)


def test_perna_invalida():
    with pytest.raises(ValueError):
        Perna("FUTURO", 1, 10, 0)


def test_alertas_disparos_e_estado(tmp_path):
    r = alertas.Regra("PETR4", abaixo=[35, 33], acima=[40], queda_1h_pct=2)
    chaves = [k for k, _ in alertas.disparos(r, 34.0, var_1h=-0.03)]
    assert chaves == ["abaixo:35.00", "queda_1h"]
    arq = tmp_path / "estado.json"
    alertas.marcar_avisados("PETR4", chaves, caminho=arq)
    assert alertas.ja_avisados("PETR4", caminho=arq) == set(chaves)
