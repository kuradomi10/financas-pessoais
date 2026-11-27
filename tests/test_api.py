"""Testes da API REST (api.py).

O TestClient do FastAPI faz pedidos HTTP de mentira direto no código, sem precisar ligar o servidor.
O banco é o temporário dos testes (conftest.py) e a chave é definida aqui, nunca a de verdade.
"""
import os
from datetime import date, datetime

os.environ["FINANCAS_API_CHAVE"] = "chave-de-teste"  # antes de importar a API, que lê a chave ao carregar

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from api import app  # noqa: E402
from db import ContaFixa, Meta, Orcamento, Session, Transacao  # noqa: E402

CHAVE = {"X-API-Key": "chave-de-teste"}
cliente = TestClient(app)
MES = f"{date.today():%Y-%m}"


def lancar(descricao, valor, tipo="despesa", categoria="Alimentação", quando=None):
    s = Session()
    s.add(Transacao(data=quando or datetime.now(), descricao=descricao, categoria=categoria, valor=valor, tipo=tipo))
    s.commit()
    s.close()


def test_saude_nao_pede_chave():
    r = cliente.get("/saude")
    assert r.status_code == 200 and r.json()["status"] == "ok"


@pytest.mark.parametrize("cabecalho", [{}, {"X-API-Key": "errada"}])
def test_sem_chave_ou_chave_errada_da_401(cabecalho):
    assert cliente.get("/lancamentos", headers=cabecalho).status_code == 401


def test_criar_ver_listar_e_excluir_lancamento():
    novo = {"descricao": "Mercado", "categoria": "Alimentação", "valor": 85.9, "tipo": "despesa"}
    r = cliente.post("/lancamentos", json=novo, headers=CHAVE)
    assert r.status_code == 201
    criado = r.json()
    assert criado["id"] > 0 and criado["valor"] == 85.9

    assert cliente.get(f"/lancamentos/{criado['id']}", headers=CHAVE).json()["descricao"] == "Mercado"
    assert [l["id"] for l in cliente.get("/lancamentos?tipo=despesa", headers=CHAVE).json()] == [criado["id"]]
    assert cliente.get("/lancamentos?tipo=receita", headers=CHAVE).json() == []

    assert cliente.delete(f"/lancamentos/{criado['id']}", headers=CHAVE).status_code == 204
    assert cliente.get(f"/lancamentos/{criado['id']}", headers=CHAVE).status_code == 404
    assert cliente.delete(f"/lancamentos/{criado['id']}", headers=CHAVE).status_code == 404


@pytest.mark.parametrize("errado", [
    {"valor": -10},                                     # valor negativo
    {"categoria": "Salário"},                           # categoria de receita numa despesa
    {"tipo": "transferencia"},                          # tipo que não existe
    {"descricao": ""},                                  # descrição vazia
])
def test_dados_invalidos_dao_422_e_nao_gravam(errado):
    novo = {"descricao": "X", "categoria": "Alimentação", "valor": 10, "tipo": "despesa", **errado}
    assert cliente.post("/lancamentos", json=novo, headers=CHAVE).status_code == 422
    assert cliente.get("/lancamentos", headers=CHAVE).json() == []


def test_resumo_do_mes():
    lancar("Salário", 3000, "receita", "Salário")
    lancar("Mercado", 600)
    lancar("Uber", 200, categoria="Transporte")
    r = cliente.get(f"/resumo?mes={MES}", headers=CHAVE).json()
    assert (r["receitas"], r["despesas"], r["saldo"]) == (3000, 800, 2200)
    assert r["economia_pct"] == pytest.approx(73.3)
    assert r["por_categoria"][0] == {"categoria": "Alimentação", "valor": 600, "pct": 75.0}
    assert cliente.get("/resumo?mes=2026-13", headers=CHAVE).status_code == 422  # mês inválido


def test_orcamento_e_alertas():
    s = Session()
    s.add(Orcamento(categoria="Alimentação", limite=500))
    s.add(ContaFixa(descricao="Internet", categoria="Moradia", valor=100, tipo="despesa",
                    dia_vencimento=date.today().day))
    s.add(Meta(nome="Viagem", valor_alvo=1000, prazo=datetime(date.today().year + 1, 1, 1)))
    s.commit()
    s.close()
    lancar("Mercado", 600)

    orc = cliente.get("/orcamento", headers=CHAVE).json()
    assert orc[0]["categoria"] == "Alimentação" and orc[0]["situacao"] == "estourou"

    contas = cliente.get("/contas-fixas", headers=CHAVE).json()
    assert contas[0]["situacao"] == "hoje"

    alertas = cliente.get("/alertas", headers=CHAVE).json()
    tipos = {a["tipo"] for a in alertas}
    assert {"orcamento", "conta", "meta"} <= tipos
    assert alertas[0]["nivel"] == "alerta"  # os mais graves primeiro
