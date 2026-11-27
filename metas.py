"""Metas financeiras: quanto já foi guardado, quanto falta, quanto guardar por mês e quando termina.

Igual ao contas.py: só regras (sem tela e sem banco), para testar e reaproveitar na API e na IA.
"""
from datetime import date, timedelta

import pandas as pd

DIAS_POR_MES = 30.4375   # média de dias de um mês (365,25 / 12)
JANELA_RITMO = 90        # o "ritmo" olha os depósitos dos últimos 90 dias


def meses_entre(inicio: date, fim: date) -> float:
    return (fim - inicio).days / DIAS_POR_MES


def progresso(meta: dict, depositos: list[tuple[date, float]], hoje: date) -> dict:
    """Situação de uma meta.

    meta: {'nome', 'valor_alvo', 'prazo' (date ou None), 'criada_em' (date)}
    depositos: [(data, valor), ...] (valor negativo = dinheiro tirado da meta)

    Situações: 'concluida', 'no_ritmo' (no ritmo atual termina até o prazo), 'atrasada'
    (no ritmo atual não termina a tempo), 'prazo_vencido' e 'sem_prazo'.
    """
    alvo = meta["valor_alvo"]
    guardado = sum(v for _, v in depositos)
    falta = max(0.0, alvo - guardado)

    # Ritmo: quanto, em média, foi guardado por mês nos últimos 90 dias (ou desde que a meta existe).
    # Pelo menos 30 dias de janela, para um depósito feito ontem não virar "R$ 3.000 por mês".
    inicio_janela = max(hoje - timedelta(days=JANELA_RITMO), meta["criada_em"])
    dias_janela = max(30, (hoje - inicio_janela).days)
    ritmo = sum(v for d, v in depositos if d >= inicio_janela) / dias_janela * DIAS_POR_MES

    prazo = meta.get("prazo")
    por_mes = None          # quanto precisa guardar por mês para terminar no prazo
    if prazo and falta > 0:
        meses = meses_entre(hoje, prazo)
        por_mes = falta / meses if meses >= 1 else falta  # menos de 1 mês: precisa de tudo agora

    previsao = None         # quando termina, se continuar no ritmo atual
    if falta > 0 and ritmo > 0:
        previsao = hoje + timedelta(days=round(falta / ritmo * DIAS_POR_MES))

    if falta == 0:
        situacao = "concluida"
    elif prazo and prazo < hoje:
        situacao = "prazo_vencido"
    elif prazo:
        situacao = "no_ritmo" if previsao and previsao <= prazo else "atrasada"
    else:
        situacao = "sem_prazo"

    return {
        "guardado": guardado, "falta": falta, "pct": guardado / alvo * 100 if alvo else 0.0,
        "ritmo": ritmo, "por_mes": por_mes, "previsao": previsao, "situacao": situacao,
    }


def evolucao(depositos: list[tuple[date, float]]) -> list[tuple[date, float]]:
    """Total guardado ao fim de cada dia com depósito: [(data, total acumulado), ...] em ordem de data."""
    pontos: dict[date, float] = {}
    total = 0.0
    for dia, valor in sorted(depositos):
        total += valor
        pontos[dia] = total  # dois depósitos no mesmo dia: fica o total do fim do dia
    return list(pontos.items())


def sobra_mensal_media(lancamentos: pd.DataFrame, hoje: date, meses: int = 3) -> float | None:
    """Quanto sobra por mês, em média (receitas − despesas), nos últimos meses completos."""
    if lancamentos.empty:
        return None
    mes_atual = pd.Period(hoje, freq="M")
    base = lancamentos.assign(Mes=lancamentos["Data"].dt.to_period("M"))
    base = base[(base["Mes"] < mes_atual) & (base["Mes"] >= mes_atual - meses)]
    if base.empty:
        return None
    sinal = base["Tipo"].map({"receita": 1, "despesa": -1}).fillna(0)
    por_mes = (base["Valor"] * sinal).groupby(base["Mes"]).sum()
    return float(por_mes.mean())


def cabe_no_orcamento(progressos: list[dict], sobra_media: float | None) -> dict:
    """Junta todas as metas: quanto elas pedem por mês e se isso cabe no que costuma sobrar."""
    necessario = sum(p["por_mes"] for p in progressos if p["por_mes"] and p["situacao"] != "prazo_vencido")
    return {
        "necessario_mes": necessario,
        "sobra_media": sobra_media,
        "cabe": None if sobra_media is None or necessario == 0 else sobra_media >= necessario,
    }
