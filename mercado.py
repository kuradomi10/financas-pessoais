"""Dados públicos de mercado, direto do Banco Central (API "SGS", grátis e sem cadastro).

Só BAIXA números públicos (Selic, CDI, IPCA): nada seu é enviado para lugar nenhum.
As páginas guardam o resultado por algumas horas (st.cache_data), para não buscar a cada clique.
"""
import json
import urllib.request
from datetime import date, timedelta

# Códigos das séries no Banco Central
SELIC_META = 432      # Selic meta, % ao ano
CDI_ANUAL = 4389      # CDI, % ao ano
CDI_DIARIO = 12       # CDI, % ao dia (para o acumulado de um período)
IPCA_MENSAL = 433     # IPCA, % no mês
IPCA_12M = 13522      # IPCA acumulado em 12 meses, %

_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"


def _baixar(codigo: int, parametros: str) -> list[tuple[date, float]]:
    pedido = urllib.request.Request(f"{_URL.format(codigo=codigo)}{parametros}",
                                    headers={"User-Agent": "painel-financas", "Accept": "application/json"})
    with urllib.request.urlopen(pedido, timeout=15) as resposta:
        dados = json.load(resposta)
    pontos = []
    for item in dados:
        d, m, a = item["data"].split("/")
        pontos.append((date(int(a), int(m), int(d)), float(item["valor"])))
    return sorted(pontos)


def ultimo_valor(codigo: int) -> tuple[float, date]:
    """O valor mais recente da série.

    A Selic meta já vem marcada para os dias seguintes (vale até a próxima reunião do Copom): nesse caso
    usa o valor de hoje, ou o primeiro dia marcado se todos estiverem no futuro.
    """
    pontos = _baixar(codigo, "/ultimos/10?formato=json")
    ate_hoje = [p for p in pontos if p[0] <= date.today()]
    data, valor = ate_hoje[-1] if ate_hoje else pontos[0]
    return valor, min(data, date.today())


def taxas_atuais() -> dict:
    """{'selic': (13.75, data), 'cdi': (...), 'ipca12': (...)}, todas em % ao ano."""
    return {"selic": ultimo_valor(SELIC_META), "cdi": ultimo_valor(CDI_ANUAL), "ipca12": ultimo_valor(IPCA_12M)}


def serie(codigo: int, desde: date, ate: date) -> list[tuple[date, float]]:
    """Todos os pontos entre duas datas (o Banco Central limita cada pedido a 10 anos: pede em partes)."""
    pontos, inicio = [], desde
    while inicio <= ate:
        fim = min(ate, inicio + timedelta(days=365 * 9))
        pontos += _baixar(codigo, f"?formato=json&dataInicial={inicio:%d/%m/%Y}&dataFinal={fim:%d/%m/%Y}")
        inicio = fim + timedelta(days=1)
    return sorted(set(pontos))


def acumulado(pontos: list[tuple[date, float]], inicio: date, fim: date, mensal: bool = False) -> float:
    """Quanto a série rendeu de 'inicio' até 'fim', em %.

    Diária (CDI): soma os juros de cada dia útil do período.
    Mensal (IPCA): cada mês conta na proporção dos dias dele que caem dentro do período.
    """
    fator = 1.0
    for dia, valor in pontos:
        if mensal:
            prox = date(dia.year + dia.month // 12, dia.month % 12 + 1, 1)
            dentro = (min(fim, prox) - max(inicio, dia)).days
            if dentro > 0:
                fator *= (1 + valor / 100) ** (dentro / (prox - dia).days)
        elif inicio <= dia < fim:
            fator *= 1 + valor / 100
    return (fator - 1) * 100
