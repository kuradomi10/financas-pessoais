"""Histórico: quanto entrou, saiu e sobrou por dia, por mês ou por ano, e o saldo acumulado desde o início."""
from datetime import date

import pandas as pd
import streamlit as st

from comum import MESES_EXTENSO, brl, calendario_html, carregar_lancamentos, cartao, ocultar, rotulo_mes, titulo
from db import Session
from extrato import tem_horario

DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]

session = Session()
df = carregar_lancamentos(session)
session.close()

if df.empty:
    titulo("Histórico")
    st.info("Nenhum lançamento ainda. O histórico aparece assim que você lançar ou importar algo.",
            icon=":material/info:")
    st.stop()

inicio = df["Data"].min()
titulo("Histórico", f"Desde o primeiro lançamento, em {inicio:%d/%m/%Y}.")


def resumir(chave: pd.Series, indice) -> pd.DataFrame:
    """Entrou, saiu, sobrou, % guardada e acumulado para cada valor de 'chave' (dia, mês ou ano).

    'indice' lista todos os períodos, na ordem do tempo (os sem lançamento entram com zero).
    O acumulado soma desde o primeiro período da lista.
    """
    r = (df.assign(Chave=chave)
         .pivot_table(index="Chave", columns="Tipo", values="Valor", aggfunc="sum", fill_value=0)
         .reindex(index=indice, columns=["receita", "despesa"], fill_value=0)
         .rename(columns={"receita": "entrou", "despesa": "saiu"}))
    r["sobrou"] = r["entrou"] - r["saiu"]
    r["acumulado"] = r["sobrou"].cumsum()
    # % guardada = quanto do que entrou sobrou (sem receita no período, não dá para calcular)
    r["guardou"] = (r["sobrou"] / r["entrou"].where(r["entrou"] > 0) * 100).round(0)
    return r


def cartoes(vista: pd.DataFrame, nome_periodo: str):
    total_entrou, total_saiu = vista["entrou"].sum(), vista["saiu"].sum()
    total_sobrou = total_entrou - total_saiu
    pct = (total_sobrou / total_entrou * 100) if total_entrou > 0 else None
    c1, c2, c3 = st.columns(3)
    c1.metric("Entrou", brl(total_entrou), icon=":material/south_west:", border=True)
    c2.metric("Saiu", brl(total_saiu), icon=":material/north_east:", border=True)
    # A % guardada vai junto do "Sobrou" (verde se sobrou, vermelho se faltou)
    c3.metric("Sobrou", brl(total_sobrou), icon=":material/savings:", border=True,
              delta=f"{pct:.0f}% do que entrou" if pct is not None else None,
              help="Quanto do que entrou sobrou. Ex.: 30% = de cada R$ 100 recebidos, R$ 30 sobraram.")
    if len(vista) > 1:
        n = len(vista)
        st.caption((f"Média por {nome_periodo}: entrou {brl(total_entrou / n)} · saiu {brl(total_saiu / n)} · "
                    f"sobrou {brl(total_sobrou / n)}").replace("$", "\\$"))


def tabela(vista: pd.DataFrame, rotulos: list[str], coluna_periodo: str, titulo_tabela: str,
           com_guardou: bool = True):
    t = vista.copy()
    t.insert(0, coluna_periodo, rotulos)
    t = t.iloc[::-1]  # mais recente em cima
    for coluna in ("entrou", "saiu", "sobrou", "acumulado"):
        t[coluna] = t[coluna].map(brl)
    # Período sem receita: não dá para calcular a %, mostra "—"
    t["guardou"] = [f"{v:.0f}%" if pd.notna(v) else "—" for v in t["guardou"]]
    colunas = [coluna_periodo, "entrou", "saiu", "sobrou"] + (["guardou"] if com_guardou else []) + ["acumulado"]
    with cartao():
        st.markdown(f"**{titulo_tabela}**")
        st.dataframe(
            t[colunas], hide_index=True, width="stretch",
            column_config={
                "entrou": st.column_config.TextColumn("Entrou"),
                "saiu": st.column_config.TextColumn("Saiu"),
                "sobrou": st.column_config.TextColumn("Sobrou"),
                "guardou": st.column_config.TextColumn(
                    "Guardou", help="Quanto do que entrou sobrou. Negativo = gastou mais do que recebeu."),
                "acumulado": st.column_config.TextColumn(
                    "Acumulado", help="Soma de tudo o que sobrou (ou faltou) desde o primeiro lançamento até aqui."),
            },
        )


def melhor_e_pior(vista: pd.DataFrame, nome):
    if len(vista) > 1 and not ocultar():
        melhor, pior = vista["sobrou"].idxmax(), vista["sobrou"].idxmin()
        st.caption((f"Melhor: **{nome(melhor)}** (sobrou {brl(vista.loc[melhor, 'sobrou'])}) · "
                    f"Pior: **{nome(pior)}** (sobrou {brl(vista.loc[pior, 'sobrou'])})").replace("$", "\\$"))


# ---------- Escolha da visão ----------
st.session_state.setdefault("historico_visao", "Por mês")
visao = st.segmented_control("Visão", ["Por dia", "Por mês", "Por ano"], key="historico_visao",
                             label_visibility="collapsed") or "Por mês"

meses_tudo = pd.period_range(df["Data"].min().to_period("M"), df["Data"].max().to_period("M"), freq="M")

if visao == "Por mês":
    resumo = resumir(df["Data"].dt.to_period("M"), meses_tudo)
    anos = sorted({m.year for m in meses_tudo}, reverse=True)
    opcoes_ano = ["Tudo"] + [str(a) for a in anos]
    if st.session_state.get("historico_ano") not in opcoes_ano:
        st.session_state["historico_ano"] = "Tudo"
    ano = st.pills("Ano", opcoes_ano, key="historico_ano", label_visibility="collapsed") or "Tudo"
    vista = resumo if ano == "Tudo" else resumo[[m.year == int(ano) for m in resumo.index]]

    cartoes(vista, "mês")
    tabela(vista, [f"{MESES_EXTENSO[m.month - 1].capitalize()} de {m.year}" for m in vista.index],
           "Mês", "Resumo mês a mês")
    st.caption("O acumulado sempre conta desde o primeiro lançamento, mesmo quando você escolhe um ano só.")
    melhor_e_pior(vista, lambda m: f"{MESES_EXTENSO[m.month - 1]} de {m.year}")

elif visao == "Por ano":
    anos_tudo = list(range(df["Data"].dt.year.min(), df["Data"].dt.year.max() + 1))
    vista = resumir(df["Data"].dt.year, anos_tudo)
    cartoes(vista, "ano")
    hoje = date.today()
    rotulos = [f"{a} (até {MESES_EXTENSO[hoje.month - 1]})" if a == hoje.year else str(a) for a in anos_tudo]
    tabela(vista, rotulos, "Ano", "Resumo ano a ano")
    melhor_e_pior(vista, str)

else:  # Por dia
    # Escolhe o mês; mostra só os dias com algum lançamento
    meses_desc = list(meses_tudo[::-1])
    if st.session_state.get("historico_mes_dia") not in meses_desc:
        st.session_state["historico_mes_dia"] = meses_desc[0]
    col_mes, _ = st.columns([1, 3])
    mes = col_mes.selectbox("Mês", meses_desc, key="historico_mes_dia", label_visibility="collapsed",
                            format_func=lambda m: f"{MESES_EXTENSO[m.month - 1].capitalize()} de {m.year}")

    dias_com_movimento = sorted(df["Data"].dt.normalize().unique())
    resumo_dias = resumir(df["Data"].dt.normalize(), dias_com_movimento)  # acumulado desde o 1º lançamento
    vista = resumo_dias[[pd.Timestamp(d).to_period("M") == mes for d in resumo_dias.index]]

    if vista.empty:
        st.info(f"Nenhum lançamento em {MESES_EXTENSO[mes.month - 1]} de {mes.year}.", icon=":material/info:")
    else:
        cartoes(vista, "dia com movimento")
        # Calendário: quanto mais escuro o dia, mais se gastou
        with cartao():
            st.markdown(f"**:material/calendar_month: Gastos por dia em {MESES_EXTENSO[mes.month - 1]}**")
            gastos_mes = df[(df["Tipo"] == "despesa") & (df["Data"].dt.to_period("M") == mes)]
            col_cal, _ = st.columns([1, 1])
            col_cal.html(calendario_html(gastos_mes.groupby(gastos_mes["Data"].dt.day)["Valor"].sum().to_dict(),
                                         mes.year, mes.month))
        rotulos = [f"{DIAS_SEMANA[pd.Timestamp(d).weekday()]}, {pd.Timestamp(d):%d/%m}" for d in vista.index]
        tabela(vista, rotulos, "Dia", f"Dia a dia em {rotulo_mes(mes)}", com_guardou=False)
        st.caption("Aparecem só os dias com algum lançamento. O acumulado conta desde o primeiro lançamento.")
        melhor_e_pior(vista, lambda d: f"{pd.Timestamp(d):%d/%m}")

        # Movimentos de um dia, com o horário de cada um
        dias_do_mes = [pd.Timestamp(d) for d in vista.index[::-1]]  # mais recente primeiro
        with cartao():
            st.markdown("**:material/schedule: Movimentos do dia**")
            dia = st.selectbox(
                "Dia", dias_do_mes, label_visibility="collapsed",
                format_func=lambda d: f"{DIAS_SEMANA[d.weekday()]}, {d:%d/%m/%Y}",
            )
            do_dia = df[df["Data"].dt.normalize() == dia].copy()
            # Com horário primeiro (em ordem), depois os sem horário (ex.: vindos do extrato)
            do_dia["_tem_hora"] = do_dia["Data"].map(tem_horario)
            do_dia = do_dia.sort_values(["_tem_hora", "Data"], ascending=[False, True])
            st.dataframe(
                pd.DataFrame({
                    "Hora": [d.strftime("%H:%M") if tem_horario(d) else "—" for d in do_dia["Data"]],
                    "Descrição": do_dia["Descrição"],
                    "Categoria": do_dia["Categoria"],
                    "Valor": [("+ " if t == "receita" else "− ") + brl(v)
                              for v, t in zip(do_dia["Valor"], do_dia["Tipo"])],
                }),
                hide_index=True, width="stretch",
            )
            st.caption("\"—\" = sem horário conhecido (por exemplo, lançamentos vindos do extrato do banco).")
