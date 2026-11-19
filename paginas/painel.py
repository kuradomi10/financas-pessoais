"""Página inicial: orçamento do mês, totais do período e gráficos."""
import html
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from comum import (
    COR_CATEGORIA, COR_FUNDO, COR_STATUS, COR_TEXTO_2, COR_TIPO, OCULTO,
    brl, carregar_lancamentos, filtrar, modo_admin, ocultar, rotulo_mes,
)
from db import Orcamento, Session
from extrato import CATEGORIAS_DESPESA

OCULTAR = ocultar()
session = Session()
df = carregar_lancamentos(session)
limites = {o.categoria: o.limite for o in session.query(Orcamento).all() if o.limite and o.limite > 0}
session.close()

# No celular, atalho direto para lançar (o menu fica escondido no botão » do canto)
if not modo_admin():
    st.page_link("paginas/lancamentos.py", label="Lançar gasto ou receita", icon="➕")

if df.empty:
    st.info("Nenhum lançamento ainda. Comece em **Lançamentos** ou, no computador, em **Importar extrato**.")
    st.stop()


# --- ORÇAMENTO DO MÊS ---
# O orçamento é sempre de um mês inteiro, independente dos filtros da barra lateral.
def barra_orcamento(nome: str, gasto: float, limite: float, fracao_mes: float | None) -> str:
    pct = gasto / limite * 100
    if pct > 100:
        status, icone, texto = "estourou", "🔴", f"Estourou · passou {brl(gasto - limite)}"
    elif pct >= 80:
        status, icone, texto = "atencao", "⚠️", f"Perto do limite · restam {brl(limite - gasto)}"
    else:
        status, icone, texto = "ok", "✅", f"Dentro do limite · restam {brl(limite - gasto)}"
    # Tracinho = onde o gasto "deveria" estar hoje, se fosse distribuído igual pelo mês
    ritmo = (
        f'<div title="Ritmo esperado até hoje" style="position:absolute;left:{fracao_mes * 100:.1f}%;'
        f'top:-4px;bottom:-4px;width:2px;background:currentColor;opacity:.55"></div>'
        if fracao_mes is not None else ""
    )
    return (
        '<div style="margin:0 0 16px 0;font-family:inherit">'
        '<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">'
        f'<strong>{html.escape(nome)}</strong><span>{brl(gasto)} de {brl(limite)}</span></div>'
        '<div style="position:relative;height:10px;border-radius:5px;background:rgba(128,128,128,.25);margin:6px 0 4px">'
        f'<div style="width:{min(pct, 100):.1f}%;height:100%;border-radius:5px;background:{COR_STATUS[status]}"></div>'
        f'{ritmo}</div>'
        f'<div style="font-size:.85em;opacity:.8">{icone} {texto} · {pct:.0f}%</div></div>'
    )


st.subheader("🎯 Orçamento do mês")
mes_atual = pd.Period(date.today(), freq="M")
if not limites:
    if modo_admin():
        st.caption("Nenhum limite definido ainda. Defina em **Orçamento e regras**, no menu de cima.")
    else:
        st.caption("Nenhum orçamento definido ainda. Os limites são definidos pelo computador.")
else:
    meses_disponiveis = sorted(set(df["Data"].dt.to_period("M")) | {mes_atual}, reverse=True)
    if st.session_state.get("orcamento_mes") not in meses_disponiveis:
        st.session_state.pop("orcamento_mes", None)
    mes_orc = st.selectbox("Mês do orçamento", meses_disponiveis, format_func=rotulo_mes,
                           key="orcamento_mes", label_visibility="collapsed")
    gastos_mes = (
        df[(df["Tipo"] == "despesa") & (df["Data"].dt.to_period("M") == mes_orc)]
        .groupby("Categoria")["Valor"].sum()
    )
    fracao = date.today().day / mes_atual.days_in_month if mes_orc == mes_atual else None

    ordem_orc = [c for c in CATEGORIAS_DESPESA if c in limites] + [c for c in limites if c not in CATEGORIAS_DESPESA]
    total_gasto = sum(float(gastos_mes.get(c, 0)) for c in ordem_orc)

    st.html(barra_orcamento("Total do orçamento", total_gasto, sum(limites.values()), fracao))
    colunas_orc = st.columns(2)
    for i, categoria in enumerate(ordem_orc):
        with colunas_orc[i % 2]:
            st.html(barra_orcamento(categoria, float(gastos_mes.get(categoria, 0)), limites[categoria], fracao))

    if fracao is not None:
        st.caption("O tracinho em cada barra mostra o ritmo esperado: até hoje já passou "
                   f"{fracao * 100:.0f}% do mês. Barra além do tracinho = gastando mais rápido que o planejado.")
    sem_limite = gastos_mes[[c for c in gastos_mes.index if c not in limites]]
    if not sem_limite.empty:
        # "\$": sem a barra, dois "R$" na mesma linha viram fórmula matemática no Streamlit
        texto_sem_limite = " · ".join(f"{c} {brl(v)}" for c, v in sem_limite.items()).replace("$", "\\$")
        st.caption("Gastos sem limite definido: " + texto_sem_limite)

st.divider()

# --- PERÍODO FILTRADO ---
df_filtrado = filtrar(df)
if df_filtrado is None:
    st.stop()

total_receitas = df_filtrado[df_filtrado["Tipo"] == "receita"]["Valor"].sum()
total_despesas = df_filtrado[df_filtrado["Tipo"] == "despesa"]["Valor"].sum()
col1, col2, col3 = st.columns(3)
col1.metric("Receitas no Período", brl(total_receitas))
col2.metric("Despesas no Período", brl(total_despesas))
col3.metric("Saldo no Período", brl(total_receitas - total_despesas))

st.divider()

# Proporção receitas x despesas
df_tipo_agrupado = df_filtrado.groupby("Tipo")["Valor"].sum().reset_index()
fig_pizza = px.pie(df_tipo_agrupado, values="Valor", names="Tipo", title="Proporção: Receitas vs Despesas",
                   color="Tipo", color_discrete_map=COR_TIPO)
fig_pizza.update_traces(
    textinfo="label+percent",
    texttemplate=("<b>%{label}</b><br>%{percent}" if OCULTAR
                  else "<b>%{label}</b><br>R$ %{value:,.2f}<br>(%{percent})"),
    hovertemplate="%{label}: " + ("%{percent}" if OCULTAR else "R$ %{value:,.2f} (%{percent})") + "<extra></extra>",
    marker=dict(line=dict(color=COR_FUNDO, width=2)),
)
fig_pizza.update_layout(separators=",.")  # 1.500,00 em vez de 1,500.00
st.plotly_chart(fig_pizza, width="stretch")

# --- MÊS A MÊS ---
st.markdown("### 📈 Mês a mês")

df_filtrado["MesInicio"] = df_filtrado["Data"].dt.to_period("M").dt.to_timestamp()
# Todos os meses do período aparecem, mesmo os sem lançamento (com zero)
meses = pd.date_range(df_filtrado["MesInicio"].min(), df_filtrado["MesInicio"].max(), freq="MS")
rotulos = [rotulo_mes(m) for m in meses]
HOVER_VALOR = OCULTO if OCULTAR else "R$ %{y:,.2f}"


def layout_mensal(fig, titulo):
    fig.update_layout(
        title=titulo,
        separators=",.",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
        bargap=0.35,
        barcornerradius=4,
        margin=dict(t=80),
    )
    fig.update_xaxes(type="category", showgrid=False)
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f", gridcolor="rgba(128,128,128,0.15)", zeroline=False,
                     showticklabels=not OCULTAR)
    return fig


# 1. Receitas x despesas por mês, com o saldo
mensal = (
    df_filtrado.pivot_table(index="MesInicio", columns="Tipo", values="Valor", aggfunc="sum", fill_value=0)
    .reindex(index=meses, columns=["receita", "despesa"], fill_value=0)
)
mensal["saldo"] = mensal["receita"] - mensal["despesa"]

fig_mensal = go.Figure()
fig_mensal.add_bar(x=rotulos, y=mensal["receita"], name="Receitas", marker_color=COR_TIPO["receita"],
                   hovertemplate=HOVER_VALOR)
fig_mensal.add_bar(x=rotulos, y=mensal["despesa"], name="Despesas", marker_color=COR_TIPO["despesa"],
                   hovertemplate=HOVER_VALOR)
fig_mensal.add_scatter(x=rotulos, y=mensal["saldo"], name="Saldo", mode="lines+markers",
                       line=dict(color=COR_TEXTO_2, width=2),
                       marker=dict(size=8, line=dict(color=COR_FUNDO, width=2)),
                       hovertemplate=HOVER_VALOR)
fig_mensal.add_hline(y=0, line_width=1, line_color="rgba(128,128,128,0.5)")
layout_mensal(fig_mensal, "Receitas, despesas e saldo por mês")
fig_mensal.update_layout(barmode="group", bargroupgap=0.08)
st.plotly_chart(fig_mensal, width="stretch")

# 2. Para onde foi o dinheiro: despesas por categoria em cada mês
despesas = df_filtrado[df_filtrado["Tipo"] == "despesa"]
if despesas.empty:
    st.caption("Sem despesas no período para mostrar por categoria.")
else:
    por_categoria = (
        despesas.pivot_table(index="MesInicio", columns="Categoria", values="Valor", aggfunc="sum", fill_value=0)
        .reindex(index=meses, fill_value=0)
    )
    # Ordem fixa das categorias; qualquer categoria fora da lista entra no fim, em cinza
    ordem = [c for c in CATEGORIAS_DESPESA if c in por_categoria.columns]
    ordem += [c for c in por_categoria.columns if c not in ordem]

    fig_cat = go.Figure()
    for categoria in ordem:
        fig_cat.add_bar(
            x=rotulos, y=por_categoria[categoria], name=categoria,
            marker=dict(color=COR_CATEGORIA.get(categoria, "#8a8984"), line=dict(color=COR_FUNDO, width=2)),
            hovertemplate=HOVER_VALOR,
        )
    layout_mensal(fig_cat, "Despesas por categoria em cada mês")
    fig_cat.update_layout(barmode="stack", legend_traceorder="normal")
    st.plotly_chart(fig_cat, width="stretch")

with st.expander("Ver os números por mês"):
    tabela_mes = mensal.rename(columns={"receita": "Receitas", "despesa": "Despesas", "saldo": "Saldo"})
    if not despesas.empty:
        tabela_mes = tabela_mes.join(por_categoria[ordem])
    tabela_mes.index = rotulos
    st.dataframe(tabela_mes.map(brl), width="stretch")
