"""Testes das metas (metas.py): progresso, ritmo, previsão e se as metas cabem no que sobra por mês."""
from datetime import date

import pandas as pd
import pytest

from metas import cabe_no_orcamento, evolucao, progresso, sobra_mensal_media

HOJE = date(2026, 11, 27)


def meta(**extra) -> dict:
    base = dict(nome="Reserva", valor_alvo=6000, prazo=date(2027, 11, 27), criada_em=date(2026, 5, 1))
    base.update(extra)
    return base


def test_no_ritmo():
    # R$ 500 por mês nos últimos 3 meses; faltam R$ 4.500 em 12 meses (R$ 375/mês)
    depositos = [(date(2026, 9, 1), 500), (date(2026, 10, 1), 500), (date(2026, 11, 1), 500)]
    p = progresso(meta(), depositos, HOJE)
    assert p["guardado"] == 1500 and p["falta"] == 4500 and p["pct"] == 25
    assert p["ritmo"] == pytest.approx(1500 / 90 * 30.4375)
    assert p["por_mes"] == pytest.approx(4500 / 12, rel=0.01)
    assert p["situacao"] == "no_ritmo"
    assert p["previsao"] < date(2027, 11, 27)


def test_atrasada_e_sem_deposito_recente():
    p = progresso(meta(), [(date(2026, 5, 10), 1000)], HOJE)  # nada nos últimos 90 dias
    assert p["ritmo"] == 0 and p["previsao"] is None
    assert p["situacao"] == "atrasada"


def test_retirada_conta_como_negativo():
    p = progresso(meta(), [(date(2026, 10, 1), 1000), (date(2026, 11, 1), -300)], HOJE)
    assert p["guardado"] == 700


def test_concluida_sem_prazo_e_prazo_vencido():
    assert progresso(meta(), [(date(2026, 10, 1), 6500)], HOJE)["situacao"] == "concluida"
    assert progresso(meta(prazo=None), [(date(2026, 10, 1), 100)], HOJE)["situacao"] == "sem_prazo"
    vencida = progresso(meta(prazo=date(2026, 11, 1)), [(date(2026, 10, 1), 100)], HOJE)
    assert vencida["situacao"] == "prazo_vencido"


def test_meta_nova_nao_exagera_o_ritmo():
    # Criada há 2 dias com R$ 600: a janela mínima de 30 dias evita "R$ 9.000 por mês"
    p = progresso(meta(criada_em=date(2026, 11, 25)), [(date(2026, 11, 26), 600)], HOJE)
    assert p["ritmo"] == pytest.approx(600 / 30 * 30.4375)


def test_evolucao_acumula_em_ordem_de_data():
    depositos = [(date(2026, 10, 1), 300), (date(2026, 9, 1), 500), (date(2026, 10, 1), -100)]
    assert evolucao(depositos) == [(date(2026, 9, 1), 500), (date(2026, 10, 1), 700)]
    assert evolucao([]) == []


def test_sobra_media_e_cabe():
    df = pd.DataFrame({
        "Data": pd.to_datetime(["2026-08-05", "2026-08-20", "2026-09-05", "2026-10-05", "2026-10-20", "2026-11-05"]),
        "Valor": [3000, 2000, 3000, 3000, 2500, 9999],
        "Tipo": ["receita", "despesa", "receita", "receita", "despesa", "receita"],
    })
    # ago: 1000, set: 3000, out: 500 (novembro ainda não fechou: fica de fora)
    assert sobra_mensal_media(df, HOJE) == pytest.approx(1500)
    r = cabe_no_orcamento([{"por_mes": 375, "situacao": "no_ritmo"}, {"por_mes": None, "situacao": "sem_prazo"}],
                          1500)
    assert r["necessario_mes"] == 375 and r["cabe"] is True
    assert cabe_no_orcamento([{"por_mes": 2000, "situacao": "atrasada"}], 1500)["cabe"] is False
