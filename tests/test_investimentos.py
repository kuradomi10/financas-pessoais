"""Testes das contas de investimentos (investimentos.py) e do acumulado das séries (mercado.py)."""
from datetime import date

import pytest

from investimentos import (
    Cenario, aliquota_ir, analisar, analisar_carteira, proxima_faixa_ir, simular, taxa_bruta_anual,
)
from mercado import acumulado

C = Cenario(selic=13.75, cdi=13.65, ipca=4.6)


@pytest.mark.parametrize("dias, esperado", [(1, 22.5), (180, 22.5), (181, 20), (360, 20), (361, 17.5),
                                            (720, 17.5), (721, 15), (3000, 15)])
def test_aliquota_ir(dias, esperado):
    assert aliquota_ir(dias) == esperado


def test_proxima_faixa_ir():
    assert proxima_faixa_ir(170) == (11, 20.0)
    assert proxima_faixa_ir(700) == (21, 15.0)
    assert proxima_faixa_ir(800) is None


def test_taxas_brutas():
    assert taxa_bruta_anual("% do CDI", 100, C) == pytest.approx(13.65, abs=0.01)
    assert taxa_bruta_anual("% do CDI", 110, C) > 13.65 * 1.1  # juros compostos por dia
    assert taxa_bruta_anual("IPCA +", 6, C) == pytest.approx((1.046 * 1.06 - 1) * 100)
    assert taxa_bruta_anual("Prefixado", 12.5, C) == 12.5
    assert taxa_bruta_anual("Poupança", None, C) == pytest.approx(6.17, abs=0.01)
    assert taxa_bruta_anual("Poupança", None, Cenario(selic=8, cdi=7.9, ipca=4)) == pytest.approx(5.6)
    assert taxa_bruta_anual("Sem taxa fixa", None, C) is None


def test_simular_cdb_um_ano():
    r = simular(1000, 365, "CDB", "% do CDI", 100, C)
    assert r["bruto"] == pytest.approx(136.5, abs=0.1)
    assert r["aliquota"] == 17.5  # 365 dias = terceira faixa
    assert r["imposto"] == pytest.approx(r["bruto"] * 0.175)
    assert r["final"] == pytest.approx(1000 + r["bruto"] * 0.825)


def test_lci_isenta_rende_mais_que_cdb_equivalente():
    lci = simular(1000, 365, "LCI/LCA", "% do CDI", 90, C)
    cdb = simular(1000, 365, "CDB", "% do CDI", 100, C)
    assert lci["imposto"] == 0
    assert lci["final"] > cdb["final"]  # 90% isento > 100% com 17,5% de IR


def test_tesouro_selic_sem_custodia_ate_10_mil():
    assert simular(10_000, 365, "Tesouro Selic", "Selic +", 0, C)["custodia"] == 0
    assert simular(20_000, 365, "Tesouro Selic", "Selic +", 0, C)["custodia"] > 0
    assert simular(5_000, 365, "Tesouro IPCA+", "IPCA +", 6, C)["custodia"] > 0


def test_simular_sem_taxa_previsivel():
    assert simular(1000, 365, "Ações/FIIs", "Sem taxa fixa", None, C) is None


def test_acumulado_diario_e_mensal():
    diaria = [(date(2026, 1, 2), 0.05), (date(2026, 1, 5), 0.05), (date(2026, 1, 6), 0.05)]
    assert acumulado(diaria, date(2026, 1, 1), date(2026, 1, 6)) == pytest.approx((1.0005 ** 2 - 1) * 100)
    mensal = [(date(2026, 1, 1), 1.0), (date(2026, 2, 1), 1.0)]
    assert acumulado(mensal, date(2026, 1, 1), date(2026, 3, 1), mensal=True) == pytest.approx(2.01)
    # Metade de janeiro (16 de 31 dias)
    assert acumulado(mensal, date(2026, 1, 16), date(2026, 2, 1), mensal=True) == pytest.approx(
        (1.01 ** (16 / 31) - 1) * 100)


def _inv(**extra):
    base = dict(nome="CDB X", tipo="CDB", instituicao="Banco X", indexador="% do CDI", taxa=100,
                data_aplicacao=date(2025, 11, 26), vencimento=None, liquidez_diaria=True,
                valor_aplicado=10_000, valor_atual=11_000, atualizado_em=date(2026, 11, 20))
    base.update(extra)
    return base


def test_analisar_aplicacao():
    a = analisar(_inv(), date(2026, 11, 26), cdi_periodo=12.5, ipca_periodo=4.6)
    assert a["dias"] == 365
    assert a["rendeu"] == 1000
    assert a["pct_do_cdi"] == pytest.approx(80)
    assert a["imposto"] == pytest.approx(175)
    assert a["acima_inflacao"] == pytest.approx((1.10 / 1.046 - 1) * 100)


def test_carteira_aponta_fgc_reserva_e_rendimento_baixo():
    hoje = date(2026, 11, 26)
    invs = [_inv(valor_aplicado=200_000, valor_atual=260_000, liquidez_diaria=False),
            _inv(nome="Poupança", tipo="Poupança", instituicao="Banco Y", indexador="Poupança",
                 valor_aplicado=3000, valor_atual=3000)]
    analises = [analisar(i, hoje, cdi_periodo=50, ipca_periodo=4.6) for i in invs]
    r = analisar_carteira(invs, analises, gasto_mensal=2000, hoje=hoje)
    textos = " ".join(p[1] for p in r["pontos"])
    assert "Banco X" in textos and "FGC" in textos
    assert r["meses_reserva"] == pytest.approx(1.5)
    assert "1,5 mês" in textos
    assert "rendeu 60% do CDI" in textos
    assert r["pontos"][0][2] == "alerta"  # alertas primeiro
