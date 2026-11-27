"""Contas fixas: vencimento do mês, situação (paga, atrasada, vence logo) e detecção automática.

Aqui ficam só as REGRAS (cálculos), sem tela e sem banco de dados. Vantagens:
- dá para testar cada regra com o pytest, sem abrir o painel;
- a mesma regra pode ser usada depois pela API REST (etapa 3) e pela IA (etapa 5).
A página (paginas/contas_fixas.py) só busca os dados, chama estas funções e mostra o resultado.
"""
import calendar
import re
from datetime import date

import pandas as pd

from extrato import chave_descricao

DIAS_AVISO = 5          # "vence em breve" = faltam até 5 dias
TOLERANCIA_VALOR = 0.5  # pagamento reconhecido se o valor estiver entre 50% e 150% do esperado

# Ordem na tela: o que pede atenção primeiro
ORDEM_SITUACAO = {"atrasada": 0, "hoje": 1, "em_breve": 2, "futura": 3, "paga": 4}


def vencimento_no_mes(dia: int, ano: int, mes: int) -> date:
    """Dia 31 em fevereiro vira 28 (ou 29): o vencimento cai no último dia do mês."""
    return date(ano, mes, min(dia, calendar.monthrange(ano, mes)[1]))


def mesma_descricao(a: str, b: str) -> bool:
    """'Netflix' combina com 'NETFLIX.COM 4821'; 'Luz' não combina com 'Luzia Modas'."""
    ka, kb = chave_descricao(a), chave_descricao(b)
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    curta, longa = sorted((ka, kb), key=len)
    # A menor precisa aparecer como palavra(s) inteira(s) dentro da maior
    return len(curta) >= 4 and re.search(rf"\b{re.escape(curta)}\b", longa) is not None


def achar_pagamento(conta: dict, lancamentos_do_mes: pd.DataFrame, ja_usados: set = frozenset()) -> int | None:
    """Procura, nos lançamentos do mês, um que pareça ser o pagamento desta conta. Devolve o ID ou None.

    Precisa ter o mesmo tipo, descrição parecida e valor próximo do esperado.
    Se houver mais de um, fica com o de valor mais próximo.
    """
    if lancamentos_do_mes.empty:
        return None
    minimo, maximo = conta["valor"] * (1 - TOLERANCIA_VALOR), conta["valor"] * (1 + TOLERANCIA_VALOR)
    candidatos = lancamentos_do_mes[
        (lancamentos_do_mes["Tipo"] == conta["tipo"])
        & lancamentos_do_mes["Valor"].between(minimo, maximo)
        & ~lancamentos_do_mes["ID"].isin(ja_usados)
        & lancamentos_do_mes["Descrição"].map(lambda d: mesma_descricao(conta["descricao"], d))
    ]
    if candidatos.empty:
        return None
    mais_perto = (candidatos["Valor"] - conta["valor"]).abs().idxmin()
    return int(candidatos.loc[mais_perto, "ID"])


def situacao(vencimento: date, paga: bool, hoje: date) -> tuple[str, int]:
    """('paga'|'atrasada'|'hoje'|'em_breve'|'futura', dias). Dias = de atraso ou que faltam."""
    if paga:
        return "paga", 0
    dias = (vencimento - hoje).days
    if dias < 0:
        return "atrasada", -dias
    if dias == 0:
        return "hoje", 0
    if dias <= DIAS_AVISO:
        return "em_breve", dias
    return "futura", dias


def contas_do_mes(contas: list[dict], lancamentos: pd.DataFrame, marcadas: dict[int, int | None],
                  ano: int, mes: int, hoje: date) -> list[dict]:
    """A situação de cada conta fixa ativa num mês.

    contas: linhas da tabela contas_fixas (dicts).
    lancamentos: todos os lançamentos (colunas ID, Data, Descrição, Valor, Tipo...).
    marcadas: {conta_id: transacao_id} das contas marcadas como pagas NESTE mês.
    Uma conta está paga se foi marcada (e o lançamento ainda existe) ou se o pagamento
    foi encontrado sozinho nos lançamentos do mês (ex.: veio no extrato importado).
    """
    do_mes = lancamentos[(lancamentos["Data"].dt.year == ano) & (lancamentos["Data"].dt.month == mes)] \
        if not lancamentos.empty else lancamentos
    ids_existentes = set(lancamentos["ID"]) if not lancamentos.empty else set()
    usados: set[int] = {t for t in marcadas.values() if t in ids_existentes}

    resultado = []
    for conta in contas:
        if not conta.get("ativa", True):
            continue
        transacao, origem = marcadas.get(conta["id"]), "marcada"
        if transacao not in ids_existentes:  # lançamento apagado depois: deixa de contar como pago
            transacao = achar_pagamento(conta, do_mes, usados)
            origem = "encontrada" if transacao else None
            if transacao:
                usados.add(transacao)  # o mesmo lançamento não paga duas contas
        venc = vencimento_no_mes(conta["dia_vencimento"], ano, mes)
        status, dias = situacao(venc, transacao is not None, hoje)
        valor_pago = None
        if transacao is not None:
            valor_pago = float(lancamentos.loc[lancamentos["ID"] == transacao, "Valor"].iloc[0])
        resultado.append({**conta, "vencimento": venc, "situacao": status, "dias": dias,
                          "transacao_id": transacao, "origem": origem, "valor_pago": valor_pago})
    resultado.sort(key=lambda c: (ORDEM_SITUACAO[c["situacao"]], c["vencimento"]))
    return resultado


def detectar_recorrentes(lancamentos: pd.DataFrame, hoje: date, ja_cadastradas: list[str],
                         meses: int = 6, minimo_meses: int = 3) -> list[dict]:
    """Sugere contas fixas olhando o histórico: o que aparece quase todo mês, com valor parecido.

    Regras (dá para ajustar):
    - aparece em pelo menos 'minimo_meses' dos últimos 'meses' meses completos;
    - no máximo ~1 vez por mês (Uber e mercado aparecem várias vezes: não são conta fixa);
    - o valor varia pouco (até 35% em relação ao valor típico; a conta de luz passa, o mercado não).
    """
    if lancamentos.empty:
        return []
    mes_atual = pd.Period(hoje, freq="M")
    base = lancamentos.assign(Mes=lancamentos["Data"].dt.to_period("M"),
                              Chave=lancamentos["Descrição"].map(chave_descricao))
    base = base[(base["Mes"] < mes_atual) & (base["Mes"] >= mes_atual - meses) & (base["Chave"] != "")]

    sugestoes = []
    for (chave, tipo), grupo in base.groupby(["Chave", "Tipo"]):
        n_meses = grupo["Mes"].nunique()
        if n_meses < minimo_meses or len(grupo) / n_meses > 1.5:
            continue
        tipico = float(grupo["Valor"].median())
        if tipico <= 0 or (grupo["Valor"] - tipico).abs().max() / tipico > 0.35:
            continue
        descricao = grupo.sort_values("Data")["Descrição"].iloc[-1]  # o nome mais recente
        if any(mesma_descricao(descricao, c) for c in ja_cadastradas):
            continue
        sugestoes.append({
            "descricao": descricao.strip(),
            "categoria": grupo["Categoria"].mode().iloc[0],
            "valor": round(tipico, 2),
            "tipo": tipo,
            "dia_vencimento": int(grupo["Data"].dt.day.median()),
            "meses": n_meses,
        })
    sugestoes.sort(key=lambda s: (-s["meses"], -s["valor"]))
    return sugestoes
