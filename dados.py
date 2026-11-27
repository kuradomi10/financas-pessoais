"""Leitura dos lançamentos do banco para uma tabela do pandas.

Fica fora do comum.py (que depende do Streamlit) para a API REST (api.py) também poder usar,
sem precisar da parte de tela. O comum.py continua oferecendo carregar_lancamentos para as páginas.
"""
import pandas as pd

from db import Transacao

COLUNAS = ["ID", "Data", "Descrição", "Categoria", "Valor", "Tipo"]


def carregar_lancamentos(session) -> pd.DataFrame:
    dados = [
        {
            "ID": t.id,
            "Data": pd.to_datetime(t.data),
            "Descrição": t.descricao,
            "Categoria": t.categoria,
            "Valor": t.valor,
            "Tipo": t.tipo,
        }
        for t in session.query(Transacao).all()
    ]
    return pd.DataFrame(dados, columns=COLUNAS)
