"""Histórico: resumo mês a mês de quanto entrou, saiu, sobrou e o saldo acumulado desde o início."""
import pandas as pd
import streamlit as st

from comum import MESES_EXTENSO, brl, carregar_lancamentos, ocultar, titulo
from db import Session

session = Session()
df = carregar_lancamentos(session)
session.close()

if df.empty:
    titulo("Histórico")
    st.info("Nenhum lançamento ainda. O histórico aparece assim que você lançar ou importar algo.",
            icon=":material/info:")
    st.stop()

inicio = df["Data"].min()
titulo("Histórico", f"Mês a mês, desde o primeiro lançamento em {inicio:%d/%m/%Y}.")

# ---------- Resumo de cada mês (inclui meses sem lançamento, com zero) ----------
df["Mes"] = df["Data"].dt.to_period("M")
meses = pd.period_range(df["Mes"].min(), df["Mes"].max(), freq="M")
resumo = (
    df.pivot_table(index="Mes", columns="Tipo", values="Valor", aggfunc="sum", fill_value=0)
    .reindex(index=meses, columns=["receita", "despesa"], fill_value=0)
    .rename(columns={"receita": "entrou", "despesa": "saiu"})
)
resumo["sobrou"] = resumo["entrou"] - resumo["saiu"]
resumo["acumulado"] = resumo["sobrou"].cumsum()
# % guardada = quanto do que entrou sobrou no fim do mês (sem receita no mês, não dá para calcular)
resumo["guardou"] = (resumo["sobrou"] / resumo["entrou"].where(resumo["entrou"] > 0) * 100).round(0)

# ---------- Escolha do ano ----------
anos = sorted({m.year for m in meses}, reverse=True)
opcoes_ano = ["Tudo"] + [str(a) for a in anos]
if st.session_state.get("historico_ano") not in opcoes_ano:
    st.session_state["historico_ano"] = "Tudo"
ano = st.segmented_control("Ano", opcoes_ano, key="historico_ano", label_visibility="collapsed") or "Tudo"
vista = resumo if ano == "Tudo" else resumo[[m.year == int(ano) for m in resumo.index]]

# ---------- Totais do período escolhido ----------
total_entrou, total_saiu = vista["entrou"].sum(), vista["saiu"].sum()
total_sobrou = total_entrou - total_saiu
pct_guardou = (total_sobrou / total_entrou * 100) if total_entrou > 0 else None
meses_com_receita = int((vista["entrou"] > 0).sum())

c1, c2, c3 = st.columns(3)
c1.metric("Entrou", brl(total_entrou), icon=":material/south_west:", border=True)
c2.metric("Saiu", brl(total_saiu), icon=":material/north_east:", border=True)
# A % guardada vai junto do "Sobrou" (verde se sobrou, vermelho se faltou)
c3.metric("Sobrou", brl(total_sobrou), icon=":material/savings:", border=True,
          delta=f"{pct_guardou:.0f}% do que entrou" if pct_guardou is not None else None,
          help="Quanto do que entrou sobrou no período. Ex.: 30% = de cada R$ 100 recebidos, R$ 30 sobraram.")

if meses_com_receita:
    st.caption((f"Média por mês: entrou {brl(total_entrou / len(vista))} · saiu {brl(total_saiu / len(vista))} · "
                f"sobrou {brl(total_sobrou / len(vista))}").replace("$", "\\$"))

# ---------- Tabela mês a mês (mais recente em cima) ----------
tabela = vista.iloc[::-1].copy()
tabela.insert(0, "Mês", [f"{MESES_EXTENSO[m.month - 1].capitalize()} de {m.year}" for m in tabela.index])
for coluna in ("entrou", "saiu", "sobrou", "acumulado"):
    tabela[coluna] = tabela[coluna].map(brl)
# Mês sem receita: não dá para calcular a %, mostra "—"
tabela["guardou"] = [f"{v:.0f}%" if pd.notna(v) else "—" for v in tabela["guardou"]]

with st.container(border=True):
    st.markdown("**Resumo mês a mês**")
    st.dataframe(
        tabela[["Mês", "entrou", "saiu", "sobrou", "guardou", "acumulado"]],
        hide_index=True,
        width="stretch",
        column_config={
            "entrou": st.column_config.TextColumn("Entrou"),
            "saiu": st.column_config.TextColumn("Saiu"),
            "sobrou": st.column_config.TextColumn("Sobrou"),
            "guardou": st.column_config.TextColumn(
                "Guardou",
                help="Quanto do que entrou no mês sobrou. Negativo = gastou mais do que recebeu."),
            "acumulado": st.column_config.TextColumn(
                "Acumulado", help="Soma de tudo o que sobrou (ou faltou) desde o primeiro mês até este."),
        },
    )
    st.caption("O acumulado sempre conta desde o primeiro lançamento, mesmo quando você escolhe um ano só.")

# Melhor e pior mês (só com mais de um mês e valores visíveis)
if len(vista) > 1 and not ocultar():
    melhor, pior = vista["sobrou"].idxmax(), vista["sobrou"].idxmin()
    nome = lambda m: f"{MESES_EXTENSO[m.month - 1]} de {m.year}"  # noqa: E731
    st.caption((f"Melhor mês: **{nome(melhor)}** (sobrou {brl(vista.loc[melhor, 'sobrou'])}) · "
                f"Pior mês: **{nome(pior)}** (sobrou {brl(vista.loc[pior, 'sobrou'])})").replace("$", "\\$"))
