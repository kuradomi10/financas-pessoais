"""Testes das contas fixas (contas.py): vencimento, situação, reconhecer pagamento e detectar recorrentes."""
from datetime import date, datetime

import pandas as pd

from contas import (
    achar_pagamento, contas_do_mes, detectar_recorrentes, mesma_descricao, situacao, vencimento_no_mes,
)

HOJE = date(2026, 11, 20)


def lancamentos(*linhas) -> pd.DataFrame:
    """lancamentos((id, 'AAAA-MM-DD', descrição, valor, tipo), ...) no formato de carregar_lancamentos."""
    df = pd.DataFrame(linhas, columns=["ID", "Data", "Descrição", "Valor", "Tipo"])
    df["Data"] = pd.to_datetime(df["Data"])
    df["Categoria"] = "Assinaturas"
    return df


def conta(**extra) -> dict:
    base = dict(id=1, descricao="Netflix", categoria="Assinaturas", valor=55.9, tipo="despesa",
                dia_vencimento=10, ativa=True)
    base.update(extra)
    return base


def test_vencimento_no_fim_do_mes():
    assert vencimento_no_mes(31, 2026, 2) == date(2026, 2, 28)
    assert vencimento_no_mes(31, 2028, 2) == date(2028, 2, 29)  # ano bissexto
    assert vencimento_no_mes(10, 2026, 11) == date(2026, 11, 10)


def test_mesma_descricao():
    assert mesma_descricao("Netflix", "NETFLIX.COM 4821")
    assert mesma_descricao("Aluguel apto", "aluguel apto")
    assert not mesma_descricao("Luz", "Luzia Modas")       # palavra curta demais
    assert not mesma_descricao("Internet", "Mercado Livre")


def test_situacao():
    assert situacao(date(2026, 11, 10), False, HOJE) == ("atrasada", 10)
    assert situacao(date(2026, 11, 20), False, HOJE) == ("hoje", 0)
    assert situacao(date(2026, 11, 23), False, HOJE) == ("em_breve", 3)
    assert situacao(date(2026, 11, 30), False, HOJE) == ("futura", 10)
    assert situacao(date(2026, 11, 10), True, HOJE) == ("paga", 0)


def test_achar_pagamento_pelo_extrato():
    df = lancamentos((1, "2026-11-09", "NETFLIX.COM 4821", 55.9, "despesa"),
                     (2, "2026-11-12", "Netflix presente", 200.0, "despesa"),  # valor longe demais
                     (3, "2026-11-12", "Mercado", 55.9, "despesa"))
    assert achar_pagamento(conta(), df) == 1
    assert achar_pagamento(conta(), df, ja_usados={1}) is None


def test_contas_do_mes_marcada_encontrada_e_atrasada():
    contas = [conta(id=1), conta(id=2, descricao="Aluguel", valor=1500, dia_vencimento=5),
              conta(id=3, descricao="Internet", valor=100, dia_vencimento=25),
              conta(id=4, descricao="Academia", valor=90, ativa=False)]
    df = lancamentos((10, "2026-11-09", "NETFLIX.COM", 55.9, "despesa"),
                     (11, "2026-11-06", "Pagamento casa", 1500, "despesa"))
    # O aluguel foi marcado como pago com o lançamento 11; a Netflix é achada sozinha
    r = {c["id"]: c for c in contas_do_mes(contas, df, {2: 11}, 2026, 11, HOJE)}
    assert 4 not in r  # desativada
    assert r[1]["situacao"] == "paga" and r[1]["origem"] == "encontrada"
    assert r[2]["situacao"] == "paga" and r[2]["origem"] == "marcada" and r[2]["valor_pago"] == 1500
    assert (r[3]["situacao"], r[3]["dias"]) == ("em_breve", 5)  # dia 25, hoje é 20


def test_lancamento_apagado_desfaz_pagamento():
    df = lancamentos((10, "2026-11-01", "Outra coisa", 10, "despesa"))
    r = contas_do_mes([conta(id=2, descricao="Aluguel", valor=1500, dia_vencimento=5)], df, {2: 999},
                      2026, 11, HOJE)
    assert r[0]["situacao"] == "atrasada" and r[0]["dias"] == 15


def test_detectar_recorrentes():
    linhas, n = [], 1
    for mes in range(6, 11):  # junho a outubro
        linhas.append((n, f"2026-{mes:02d}-10", "NETFLIX.COM", 55.9, "despesa")); n += 1
        linhas.append((n, f"2026-{mes:02d}-05", "ENERGIA CPFL", 180 + mes * 5, "despesa")); n += 1
        for dia in (3, 12, 21):  # Uber várias vezes por mês: não é conta fixa
            linhas.append((n, f"2026-{mes:02d}-{dia:02d}", "UBER TRIP", 20 + dia, "despesa")); n += 1
    linhas.append((n, "2026-08-15", "Presente aniversario", 120, "despesa"))
    df = lancamentos(*linhas)

    sugestoes = detectar_recorrentes(df, HOJE, ja_cadastradas=[])
    nomes = [s["descricao"] for s in sugestoes]
    assert "NETFLIX.COM" in nomes and "ENERGIA CPFL" in nomes
    assert "UBER TRIP" not in nomes and "Presente aniversario" not in nomes
    netflix = next(s for s in sugestoes if s["descricao"] == "NETFLIX.COM")
    assert netflix["dia_vencimento"] == 10 and netflix["valor"] == 55.9 and netflix["meses"] == 5

    # Já cadastrada: não sugere de novo
    assert "NETFLIX.COM" not in [s["descricao"] for s in detectar_recorrentes(df, HOJE, ["Netflix"])]
