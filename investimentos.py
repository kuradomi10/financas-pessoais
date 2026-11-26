"""Contas dos investimentos: imposto de renda, simulação, comparação e análise da carteira.

Tudo aqui é cálculo puro (sem tela e sem internet), para poder ser testado.
Os números são ESTIMATIVAS para comparar opções: o valor exato é sempre o do app do banco ou da corretora.
Simplificações: ano de 365 dias (252 dias úteis para o CDI), sem IOF (só existe nos primeiros 30 dias)
e poupança sem a TR (hoje perto de zero).
"""
from dataclasses import dataclass
from datetime import date

# ir: True = tabela regressiva da renda fixa · False = isento · None = regra própria (não calculada aqui)
# garantia: quem cobre se a instituição quebrar
TIPOS = {
    "Tesouro Selic": dict(indexador="Selic +", ir=True, garantia="Tesouro Nacional", icone="account_balance"),
    "Tesouro IPCA+": dict(indexador="IPCA +", ir=True, garantia="Tesouro Nacional", icone="account_balance"),
    "Tesouro Prefixado": dict(indexador="Prefixado", ir=True, garantia="Tesouro Nacional", icone="account_balance"),
    "CDB": dict(indexador="% do CDI", ir=True, garantia="FGC", icone="savings"),
    "LCI/LCA": dict(indexador="% do CDI", ir=False, garantia="FGC", icone="home_work"),
    "Poupança": dict(indexador="Poupança", ir=False, garantia="FGC", icone="savings"),
    "Fundo": dict(indexador="Sem taxa fixa", ir=True, garantia=None, icone="pie_chart"),
    "Ações/FIIs": dict(indexador="Sem taxa fixa", ir=None, garantia=None, icone="candlestick_chart"),
    "Outro": dict(indexador="Sem taxa fixa", ir=None, garantia=None, icone="more_horiz"),
}
INDEXADORES = ["% do CDI", "Selic +", "IPCA +", "Prefixado", "Poupança", "Sem taxa fixa"]
LIMITE_FGC = 250_000           # garantia do FGC por CPF e por instituição
CUSTODIA_TESOURO = 0.20        # taxa da B3 no Tesouro Direto, % ao ano
TESOURO_SELIC_ISENTO_ATE = 10_000  # no Tesouro Selic, até esse valor não há taxa de custódia

# Imposto de renda da renda fixa: quanto mais tempo aplicado, menor (até X dias corridos -> alíquota)
FAIXAS_IR = [(180, 22.5), (360, 20.0), (720, 17.5)]
ALIQUOTA_MINIMA = 15.0


def num(valor: float, casas: int = 1) -> str:
    """17.5 -> '17,5' (número no jeito brasileiro)"""
    return f"{valor:.{casas}f}".replace(".", ",")


def aliquota_ir(dias: int) -> float:
    for limite, aliquota in FAIXAS_IR:
        if dias <= limite:
            return aliquota
    return ALIQUOTA_MINIMA


def proxima_faixa_ir(dias: int) -> tuple[int, float] | None:
    """(dias que faltam, alíquota nova) para o imposto cair de faixa; None se já está na menor."""
    aliquotas = [a for _, a in FAIXAS_IR] + [ALIQUOTA_MINIMA]
    for i, (limite, _) in enumerate(FAIXAS_IR):
        if dias <= limite:
            return limite + 1 - dias, aliquotas[i + 1]
    return None


@dataclass
class Cenario:
    """Taxas da economia usadas nas contas, em % ao ano (vêm do Banco Central; dá para mudar na tela)."""
    selic: float
    cdi: float
    ipca: float


def taxa_bruta_anual(indexador: str, taxa: float | None, c: Cenario) -> float | None:
    """Rendimento bruto esperado, em % ao ano. None quando não dá para prever (ações, fundos...)."""
    taxa = taxa or 0.0
    if indexador == "% do CDI":
        cdi_dia = (1 + c.cdi / 100) ** (1 / 252) - 1
        return ((1 + cdi_dia * taxa / 100) ** 252 - 1) * 100
    if indexador == "Selic +":
        return ((1 + c.selic / 100) * (1 + taxa / 100) - 1) * 100
    if indexador == "IPCA +":
        return ((1 + c.ipca / 100) * (1 + taxa / 100) - 1) * 100
    if indexador == "Prefixado":
        return taxa
    if indexador == "Poupança":
        # Selic acima de 8,5%: 0,5% ao mês; abaixo: 70% da Selic
        return ((1.005 ** 12) - 1) * 100 if c.selic > 8.5 else c.selic * 0.7
    return None


def simular(valor: float, dias: int, tipo: str, indexador: str, taxa: float | None, c: Cenario) -> dict | None:
    """Quanto 'valor' vira em 'dias', já tirando taxa de custódia e imposto de renda."""
    anual = taxa_bruta_anual(indexador, taxa, c)
    if anual is None or valor <= 0 or dias <= 0:
        return None
    anos = dias / 365
    bruto = valor * ((1 + anual / 100) ** anos - 1)

    custodia = 0.0
    if tipo.startswith("Tesouro"):
        base = max(0.0, valor - TESOURO_SELIC_ISENTO_ATE) if tipo == "Tesouro Selic" else valor
        custodia = base * ((1 + CUSTODIA_TESOURO / 100) ** anos - 1)

    aliquota = aliquota_ir(dias) if TIPOS.get(tipo, {}).get("ir") else 0.0
    imposto = max(0.0, bruto - custodia) * aliquota / 100
    liquido = bruto - custodia - imposto
    anual_liquida = ((1 + liquido / valor) ** (1 / anos) - 1) * 100
    return {
        "bruto": bruto, "custodia": custodia, "aliquota": aliquota, "imposto": imposto, "liquido": liquido,
        "final": valor + liquido, "pct_liquido": liquido / valor * 100, "anual_liquida": anual_liquida,
        # Ganho de verdade: quanto o dinheiro cresceu acima da inflação, por ano
        "acima_inflacao": ((1 + anual_liquida / 100) / (1 + c.ipca / 100) - 1) * 100,
    }


# Opções do comparador. Taxa None = a pessoa digita a do dia (Prefixado e IPCA+ mudam todo dia).
OPCOES_COMPARADOR = [
    dict(nome="Poupança", tipo="Poupança", indexador="Poupança", taxa=None,
         liquidez="Saque a qualquer hora"),
    dict(nome="Tesouro Selic", tipo="Tesouro Selic", indexador="Selic +", taxa=0.0,
         liquidez="Saque em 1 dia útil"),
    dict(nome="CDB 100% do CDI", tipo="CDB", indexador="% do CDI", taxa=100.0,
         liquidez="Depende do CDB (muitos têm saque diário)"),
    dict(nome="CDB 110% do CDI", tipo="CDB", indexador="% do CDI", taxa=110.0,
         liquidez="Costuma ficar preso até o vencimento"),
    dict(nome="LCI/LCA 90% do CDI", tipo="LCI/LCA", indexador="% do CDI", taxa=90.0,
         liquidez="Carência mínima (geralmente 90 dias ou mais)"),
    dict(nome="Tesouro Prefixado", tipo="Tesouro Prefixado", indexador="Prefixado", taxa=None,
         liquidez="Pode vender antes, mas o preço oscila"),
    dict(nome="Tesouro IPCA+", tipo="Tesouro IPCA+", indexador="IPCA +", taxa=None,
         liquidez="Pode vender antes, mas o preço oscila"),
]


# ---------- Análise da carteira ----------

def analisar(inv: dict, hoje: date, cdi_periodo: float | None = None, ipca_periodo: float | None = None) -> dict:
    """Números de UMA aplicação. 'inv' tem as colunas da tabela investimentos.

    cdi_periodo / ipca_periodo: quanto o CDI e a inflação renderam desde a data da aplicação (em %).
    """
    dias = max(0, (hoje - inv["data_aplicacao"]).days)
    aplicado, atual = inv["valor_aplicado"], inv["valor_atual"]
    rendeu = atual - aplicado
    pct = rendeu / aplicado * 100 if aplicado else 0.0
    regra_ir = TIPOS.get(inv["tipo"], {}).get("ir")
    aliquota = aliquota_ir(dias) if regra_ir else 0.0 if regra_ir is False else None
    imposto = max(0.0, rendeu) * aliquota / 100 if aliquota else 0.0
    r = {
        "dias": dias, "rendeu": rendeu, "pct": pct, "aliquota": aliquota, "imposto": imposto,
        "liquido_hoje": atual - imposto,
        "pct_do_cdi": pct / cdi_periodo * 100 if cdi_periodo and cdi_periodo > 0 and dias >= 30 else None,
        "acima_inflacao": ((1 + pct / 100) / (1 + ipca_periodo / 100) - 1) * 100 if ipca_periodo is not None else None,
        "proxima_faixa": proxima_faixa_ir(dias) if regra_ir else None,
        "dias_para_vencer": (inv["vencimento"] - hoje).days if inv.get("vencimento") else None,
    }
    return r


def analisar_carteira(invs: list[dict], analises: list[dict], gasto_mensal: float | None, hoje: date) -> dict:
    """Visão do todo + pontos de atenção (ícone, texto, nível: 'alerta', 'dica' ou 'ok')."""
    total_aplicado = sum(i["valor_aplicado"] for i in invs)
    total_atual = sum(i["valor_atual"] for i in invs)
    por_tipo: dict[str, float] = {}
    por_instituicao_fgc: dict[str, float] = {}
    saque_rapido = 0.0
    for i in invs:
        por_tipo[i["tipo"]] = por_tipo.get(i["tipo"], 0) + i["valor_atual"]
        if TIPOS.get(i["tipo"], {}).get("garantia") == "FGC" and i.get("instituicao"):
            nome = i["instituicao"].strip()
            por_instituicao_fgc[nome] = por_instituicao_fgc.get(nome, 0) + i["valor_atual"]
        if i.get("liquidez_diaria"):
            saque_rapido += i["valor_atual"]

    pontos = []
    for nome, valor in por_instituicao_fgc.items():
        if valor > LIMITE_FGC:
            pontos.append(("shield", f"Em {nome} há mais que os R$ 250 mil cobertos pelo FGC.", "alerta"))

    meses_reserva = saque_rapido / gasto_mensal if gasto_mensal else None
    if meses_reserva is not None:
        if meses_reserva < 3:
            pontos.append(("savings", f"O dinheiro de saque rápido cobre {num(meses_reserva)} mês(es) dos seus "
                                      "gastos. Uma reserva de emergência costuma ser de 3 a 6 meses.", "alerta"))
        elif meses_reserva >= 6:
            pontos.append(("verified", f"Reserva de emergência: o saque rápido cobre {meses_reserva:.0f} meses "
                                       "dos seus gastos.", "ok"))
        else:
            pontos.append(("savings", f"O saque rápido cobre {num(meses_reserva)} meses dos seus gastos "
                                      "(o comum é ter de 3 a 6).", "dica"))

    if total_atual > 0 and len(invs) > 1:
        tipo_maior, valor_maior = max(por_tipo.items(), key=lambda kv: kv[1])
        if valor_maior / total_atual > 0.7:
            pontos.append(("pie_chart", f"{valor_maior / total_atual * 100:.0f}% da carteira está em {tipo_maior}.",
                           "dica"))

    for inv, a in zip(invs, analises):
        nome = inv["nome"]
        # Só para quem paga IR: isento (LCI/LCA) rende menos que o CDI no bruto e mesmo assim pode valer a pena
        if a["pct_do_cdi"] is not None and a["dias"] >= 90 and inv.get("indexador") in ("% do CDI", "Selic +") \
                and TIPOS.get(inv["tipo"], {}).get("ir") and a["pct_do_cdi"] < 85:
            pontos.append(("trending_down", f"{nome} rendeu {a['pct_do_cdi']:.0f}% do CDI no período. "
                                            "Vale comparar com outras opções na aba Comparar.", "alerta"))
        if a["dias_para_vencer"] is not None and 0 <= a["dias_para_vencer"] <= 30:
            pontos.append(("event", f"{nome} vence em {a['dias_para_vencer']} dia(s).", "dica"))
        if a["proxima_faixa"] and a["proxima_faixa"][0] <= 30 and a["aliquota"]:
            faltam, nova = a["proxima_faixa"]
            pontos.append(("schedule", f"Se esperar {faltam} dia(s), o imposto de {nome} cai de "
                                       f"{num(a['aliquota'])}% para {num(nova)}%.", "dica"))
        conferido = inv.get("atualizado_em")
        if conferido and (hoje - conferido).days > 45:
            pontos.append(("update", f"O valor de {nome} não é atualizado desde {conferido:%d/%m}.", "dica"))

    ordem = {"alerta": 0, "dica": 1, "ok": 2}
    pontos.sort(key=lambda p: ordem[p[2]])
    return {
        "aplicado": total_aplicado, "atual": total_atual, "rendeu": total_atual - total_aplicado,
        "pct": (total_atual - total_aplicado) / total_aplicado * 100 if total_aplicado else 0.0,
        "por_tipo": dict(sorted(por_tipo.items(), key=lambda kv: -kv[1])),
        "por_instituicao_fgc": por_instituicao_fgc, "saque_rapido": saque_rapido,
        "meses_reserva": meses_reserva, "pontos": pontos,
    }
