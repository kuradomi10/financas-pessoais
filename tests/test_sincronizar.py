"""Testes do formulário do celular (sincronizar.py) e do aviso de possível repetido."""
import pytest

import sincronizar
from db import Session, Transacao
from extrato import extrair_transacoes, salvar_transacoes

# CSV no formato que o Google Planilhas publica a partir das respostas de um Formulário
CSV_FORMULARIO = """Carimbo de data/hora,Descrição,Valor,Tipo,Categoria,Data do gasto
22/11/2026 18:05:10,Mercado do bairro,"45,90",Despesa,Alimentação,
22/11/2026 19:30:00,Uber,"23.40",Despesa,,21/11/2026
23/11/2026 08:00:00,Freela site,900,Receita,,
23/11/2026 09:00:00,,,,,
23/11/2026 09:10:00,Padaria,abc,Despesa,,
"""


def todos_lancamentos():
    s = Session()
    itens = [(t.data.date().isoformat(), t.descricao, t.categoria, t.valor, t.tipo) for t in s.query(Transacao)]
    s.close()
    return sorted(itens)


def test_ler_respostas():
    lancamentos, avisos = sincronizar.ler_respostas(CSV_FORMULARIO)
    assert [(l["data"], l["descricao"], l["valor"], l["tipo"], l["categoria"]) for l in lancamentos] == [
        ("2026-11-22", "Mercado do bairro", 45.9, "despesa", "Alimentação"),  # sem data: usa o dia do envio
        ("2026-11-21", "Uber", 23.4, "despesa", "Transporte"),  # data informada; categoria por palavra-chave
        ("2026-11-23", "Freela site", 900.0, "receita", "Renda extra"),
    ]
    assert len(avisos) == 1 and "abc" in avisos[0]  # linha vazia é ignorada sem aviso


def test_sincronizar_nao_importa_duas_vezes(monkeypatch):
    monkeypatch.setattr(sincronizar, "baixar_csv", lambda url, timeout=10: CSV_FORMULARIO)
    url = "https://docs.google.com/spreadsheets/d/e/x/pub?output=csv"

    primeira = sincronizar.sincronizar(url)
    assert primeira["erro"] is None and primeira["novos"] == 3
    segunda = sincronizar.sincronizar(url)
    assert segunda["novos"] == 0
    assert len(todos_lancamentos()) == 3


def test_sincronizar_usa_regras_aprendidas(monkeypatch):
    # O usuário já ensinou que "Loja do Zé" é Lazer
    salvar_transacoes([dict(data="2026-11-01", descricao="Loja do Zé", categoria="Lazer", valor=10, tipo="despesa")])
    csv = "Carimbo de data/hora,Descrição,Valor\n22/11/2026 10:00:00,Loja do Zé,30\n"
    monkeypatch.setattr(sincronizar, "baixar_csv", lambda url, timeout=10: csv)
    sincronizar.sincronizar("https://docs.google.com/spreadsheets/d/e/x/pub?output=csv")
    assert ("2026-11-22", "Loja do Zé", "Lazer", 30.0, "despesa") in todos_lancamentos()


def test_sincronizar_sem_internet(monkeypatch):
    def falha(url, timeout=10):
        raise OSError("sem conexão")
    monkeypatch.setattr(sincronizar, "baixar_csv", falha)
    resultado = sincronizar.sincronizar("https://docs.google.com/spreadsheets/d/e/x/pub?output=csv")
    assert resultado["novos"] == 0 and "sem conexão" in resultado["erro"]


def test_link_invalido_e_recusado(tmp_path, monkeypatch):
    monkeypatch.setattr(sincronizar, "ARQUIVO_CONFIG", str(tmp_path / "formulario.json"))
    with pytest.raises(ValueError):
        sincronizar.salvar_link_csv("https://exemplo.com/planilha.csv")
    sincronizar.salvar_link_csv("https://docs.google.com/spreadsheets/d/e/abc/pub?output=csv")
    assert sincronizar.link_csv().endswith("output=csv")
    sincronizar.salvar_link_csv(None)
    assert sincronizar.link_csv() is None


@pytest.mark.parametrize("colado, esperado", [
    # Publicado como "Página da web" (o padrão do Google)
    ("https://docs.google.com/spreadsheets/d/e/2PACX-abc/pubhtml",
     "https://docs.google.com/spreadsheets/d/e/2PACX-abc/pub?output=csv"),
    ("https://docs.google.com/spreadsheets/d/e/2PACX-abc/pubhtml?gid=638917249&single=true",
     "https://docs.google.com/spreadsheets/d/e/2PACX-abc/pub?gid=638917249&single=true&output=csv"),
    # Já em CSV: fica igual
    ("  https://docs.google.com/spreadsheets/d/e/2PACX-abc/pub?gid=1&single=true&output=csv  ",
     "https://docs.google.com/spreadsheets/d/e/2PACX-abc/pub?gid=1&single=true&output=csv"),
    # Outro formato publicado (ex.: PDF) vira CSV
    ("https://docs.google.com/spreadsheets/d/e/2PACX-abc/pub?output=pdf",
     "https://docs.google.com/spreadsheets/d/e/2PACX-abc/pub?output=csv"),
])
def test_normaliza_link_publicado(colado, esperado):
    assert sincronizar.normalizar_link(colado) == esperado


def test_link_de_edicao_tem_mensagem_clara():
    with pytest.raises(ValueError, match="edição"):
        sincronizar.normalizar_link("https://docs.google.com/spreadsheets/d/1AgxkzOne/edit?gid=0")


def test_extrato_avisa_possivel_repetido():
    # Lançado pelo celular: "mercado" 45,90 no dia 22
    salvar_transacoes([dict(data="2026-11-22", descricao="mercado", categoria="Alimentação",
                            valor=45.90, tipo="despesa")])
    # O extrato traz a mesma compra com outro nome, um dia depois, e outra compra diferente
    t = extrair_transacoes("23/11/2026 SUPERMERCADO ASSAI 45,90\n23/11/2026 POSTO SHELL 45,91")
    assert [(x["descricao"], x["possivel_repetido"]) for x in t] == [
        ("SUPERMERCADO ASSAI", True), ("POSTO SHELL", False)]


def test_possivel_repetido_respeita_distancia_e_quantidade():
    salvar_transacoes([dict(data="2026-11-10", descricao="cafe", categoria="Alimentação", valor=5, tipo="despesa")])
    t = extrair_transacoes("11/11/2026 CAFETERIA X 5,00\n11/11/2026 CAFETERIA Y 5,00\n20/11/2026 CAFETERIA Z 5,00")
    # Só um dos dois do dia 11 "bate" com o lançamento; o do dia 20 está longe demais
    assert [x["possivel_repetido"] for x in t] == [True, False, False]


# ---------- Horário dos lançamentos ----------

def _ultimo_lancamento():
    s = Session()
    t = s.query(Transacao).order_by(Transacao.id.desc()).first()
    s.close()
    return t


def test_formulario_usa_hora_do_envio_no_mesmo_dia(monkeypatch):
    csv = ("Carimbo de data/hora,Descrição,Valor,Tipo,Data do gasto\n"
           "22/11/2026 18:05:10,Mercado,10,Despesa,\n"           # sem data: dia e hora do envio
           "22/11/2026 19:00:00,Padaria,5,Despesa,22/11/2026\n"  # mesmo dia do envio: usa a hora
           "23/11/2026 09:00:00,Farmacia,30,Despesa,20/11/2026\n")  # anotado depois: hora desconhecida
    monkeypatch.setattr(sincronizar, "baixar_csv", lambda url, timeout=10: csv)
    sincronizar.sincronizar("https://docs.google.com/spreadsheets/d/e/x/pub?output=csv")
    s = Session()
    horas = {t.descricao: t.data.strftime("%d/%m %H:%M:%S") for t in s.query(Transacao)}
    s.close()
    assert horas == {"Mercado": "22/11 18:05:10", "Padaria": "22/11 19:00:00", "Farmacia": "20/11 00:00:00"}


def test_extrato_fica_sem_horario():
    from extrato import tem_horario
    salvar_transacoes(extrair_transacoes("15/10/2026 IFOOD 58,90"))
    assert not tem_horario(_ultimo_lancamento().data)


def test_ler_hora():
    from datetime import time
    from extrato import ler_hora
    assert ler_hora("22/11/2026 18:05:10") == time(18, 5, 10)
    assert ler_hora("07:30") == time(7, 30)
    assert ler_hora("25:00") is None
    assert ler_hora(None) is None
