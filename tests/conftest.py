"""Configuração dos testes: usa um banco temporário, nunca o financeiro.db de verdade."""
import os
import sys
import tempfile

import pytest

# Precisa vir ANTES de importar db/extrato, que leem DB_PATH ao serem importados
_PASTA_TEMP = tempfile.mkdtemp(prefix="testes_financeiro_")
os.environ["DB_PATH"] = os.path.join(_PASTA_TEMP, "teste.db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import (  # noqa: E402
    ContaFixa, ContaPaga, DepositoMeta, Meta, Orcamento, RegraCategoria, RespostaImportada, Session, Transacao,
)


@pytest.fixture(autouse=True)
def banco_limpo():
    """Cada teste começa com o banco de teste vazio."""
    session = Session()
    for tabela in (DepositoMeta, Meta, ContaPaga, ContaFixa, Transacao, RegraCategoria, Orcamento, RespostaImportada):
        session.query(tabela).delete()
    session.commit()
    session.close()
    yield
