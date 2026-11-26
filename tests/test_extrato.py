"""Testes do leitor de extratos (extrato.py) e do backup (db.py).

Rodar:  .\\.venv\\Scripts\\python.exe -m pytest
"""
import os
from datetime import date

import pytest

import db
from extrato import (
    categorizar, chave_descricao, extrair_transacoes, parse_data, parse_valor, salvar_transacoes,
)


# ---------- Valores e datas ----------

@pytest.mark.parametrize("texto, esperado", [
    ("R$ 1.500,00", 1500.0),
    ("58,90", 58.9),
    ("-58,90", -58.9),
    ("1500.00", 1500.0),
    ("1.500", 1500.0),
    ("58,90-", -58.9),
    ("(23,40)", -23.4),
])
def test_parse_valor(texto, esperado):
    assert parse_valor(texto) == pytest.approx(esperado)


def test_parse_data_formatos():
    assert parse_data("15/10/2026") == date(2026, 10, 15)
    assert parse_data("15/10/26") == date(2026, 10, 15)
    assert parse_data("2026-10-15") == date(2026, 10, 15)
    assert parse_data("20261015120000[-3:BRT]") == date(2026, 10, 15)
    assert parse_data("15/10", ano_padrao=2025) == date(2025, 10, 15)
    assert parse_data("31/02/2026") is None


# ---------- Texto colado ----------

def test_texto_com_credito_debito_e_saldo():
    texto = """SALDO ANTERIOR 01/10/2026 2.000,00
05/10/2026 PAGAMENTO DE SALARIO EMPRESA X 4.250,00 C
06/10/2026 NETFLIX.COM 55,90 D
2026-10-08 Uber *Trip -23,40
linha sem data 10,00"""
    t = extrair_transacoes(texto)
    assert [x["descricao"] for x in t] == ["PAGAMENTO DE SALARIO EMPRESA X", "NETFLIX.COM", "Uber *Trip"]
    assert [x["tipo"] for x in t] == ["receita", "despesa", "despesa"]
    assert [x["categoria"] for x in t] == ["Salário", "Assinaturas", "Transporte"]
    assert t[0]["valor"] == 4250.0
    assert t[2]["valor"] == 23.4  # valor sempre positivo; o sinal vira o tipo


def test_valor_sem_separador_de_milhar():
    t = extrair_transacoes("07/10/2026 DROGARIA SAO PAULO 1500,00")
    assert t[0]["valor"] == 1500.0
    assert t[0]["categoria"] == "Saúde"


# ---------- CSV e OFX ----------

def test_csv_virgula_com_valor_negativo():
    csv = ("Data,Valor,Identificador,Descrição\n"
           "15/10/2026,-58.90,abc,Compra no débito - iFood\n"
           "17/10/2026,1500.00,def,Transferência recebida pelo Pix\n").encode("utf-8")
    t = extrair_transacoes(arquivo_bytes=csv, nome_arquivo="nubank.csv")
    assert [(x["tipo"], x["valor"], x["categoria"]) for x in t] == [
        ("despesa", 58.9, "Alimentação"), ("receita", 1500.0, "Outras receitas")]


def test_csv_ponto_e_virgula_em_cp1252():
    csv = "Data;Lançamento;Valor (R$)\n18/10/2026;Supermercado Assaí;-1.430,20\n".encode("cp1252")
    t = extrair_transacoes(arquivo_bytes=csv, nome_arquivo="banco.csv")
    assert t[0]["descricao"] == "Supermercado Assaí"
    assert t[0]["valor"] == 1430.2


def test_ofx_sem_tags_de_fechamento():
    ofx = b"""OFXHEADER:100
<OFX><BANKTRANLIST>
<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20261015120000[-3:BRT]<TRNAMT>-58.90<MEMO>IFOOD RESTAURANTE
<STMTTRN><TRNTYPE>CREDIT<DTPOSTED>20261017<TRNAMT>1500.00<MEMO>PIX RECEBIDO CLIENTE
</BANKTRANLIST></OFX>"""
    t = extrair_transacoes(arquivo_bytes=ofx, nome_arquivo="extrato.ofx")
    assert [(x["data"], x["tipo"], x["valor"]) for x in t] == [
        ("2026-10-15", "despesa", 58.9), ("2026-10-17", "receita", 1500.0)]


# ---------- Categorias ----------

def test_categoria_depende_do_tipo():
    assert categorizar("ESTORNO COMPRA", "receita") == "Reembolso"
    assert categorizar("RENDIMENTO POUPANCA", "receita") == "Rendimentos"
    assert categorizar("LOJA QUALQUER", "receita") == "Outras receitas"
    assert categorizar("LOJA QUALQUER", "despesa") == "Outros"


def test_chave_ignora_numeros_acentos_e_simbolos():
    assert chave_descricao("UBER *TRIP 4821") == chave_descricao("Uber Trip 1190") == "uber trip"
    assert chave_descricao("Farmácia São João") == "farmacia sao joao"


# ---------- Regras aprendidas ----------

def test_aprende_com_correcao():
    t = extrair_transacoes("07/10/2026 LOJA DO ZE 120,00")
    assert t[0]["categoria"] == "Outros"
    t[0]["categoria"] = "Lazer"  # o usuário corrige na revisão
    salvar_transacoes(t)

    proximo = extrair_transacoes("08/11/2026 LOJA DO ZE FILIAL CENTRO 30,00")
    assert proximo[0]["categoria"] == "Lazer"
    assert proximo[0]["fonte"] == "aprendido"


def test_regra_nao_troca_tipo_explicito_do_extrato():
    salvar_transacoes([dict(data="2026-10-01", descricao="PIX JOAO", categoria="Renda extra",
                            valor=50, tipo="receita")])
    t = extrair_transacoes("02/10/2026 PIX JOAO 50,00 D")  # o extrato diz débito
    assert t[0]["tipo"] == "despesa"


# ---------- Duplicados ----------

def test_duplicados_respeitam_quantidade():
    texto = "06/10/2026 CAFE DA ESQUINA 5,00\n06/10/2026 CAFE DA ESQUINA 5,00"
    t = extrair_transacoes(texto)
    salvar_transacoes(t[:1])  # só um dos dois cafés foi salvo

    de_novo = extrair_transacoes(texto + "\n09/10/2026 MERCADO NOVO 80,00")
    assert [x["duplicado"] for x in de_novo] == [True, False, False]


# ---------- Backup ----------

def test_backup_uma_vez_por_dia():
    salvar_transacoes([dict(data="2026-10-01", descricao="X", categoria="Outros", valor=1, tipo="despesa")])
    primeiro = db.fazer_backup()
    assert primeiro and os.path.exists(primeiro)
    assert db.fazer_backup() is None  # no mesmo dia não copia de novo


def test_backup_vai_para_a_nuvem(tmp_path, monkeypatch):
    nuvem = tmp_path / "nuvem"
    monkeypatch.setattr(db, "PASTA_NUVEM", str(nuvem))
    salvar_transacoes([dict(data="2026-10-01", descricao="X", categoria="Outros", valor=1, tipo="despesa")])
    db.fazer_backup()
    copia = db.copiar_para_nuvem()
    assert copia and os.path.exists(copia)
    assert os.path.basename(copia) == f"financeiro_{date.today():%Y-%m-%d}.db"
    assert db.copiar_para_nuvem() is None  # já está lá
    assert db.situacao_backup()["qtd_nuvem"] == 1


def test_sem_nuvem_nos_testes():
    # Com DB_PATH (banco de teste), nada vai para o OneDrive de verdade
    assert db.PASTA_NUVEM is None
