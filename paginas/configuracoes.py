"""Limites do orçamento e regras aprendidas (só no computador)."""
from datetime import date

import pandas as pd
import streamlit as st

from comum import carregar_lancamentos, ocultar, titulo
from db import Orcamento, RegraCategoria, Session
from extrato import CATEGORIAS, CATEGORIAS_DESPESA

session = Session()
titulo("Orçamento e regras")

# --- LIMITES DO ORÇAMENTO ---
st.subheader(":material/target: Limites mensais do orçamento", anchor=False)
if ocultar():
    st.caption("Desligue \"Ocultar valores\" para ver e editar os limites.")
else:
    df = carregar_lancamentos(session)
    limites_db = {o.categoria: o.limite for o in session.query(Orcamento).all()}
    mes_atual = pd.Period(date.today(), freq="M")
    ultimos_3 = [mes_atual - i for i in (1, 2, 3)]
    if df.empty:
        media_3m = pd.Series(dtype=float)
    else:
        media_3m = (
            df[(df["Tipo"] == "despesa") & (df["Data"].dt.to_period("M").isin(ultimos_3))]
            .groupby("Categoria")["Valor"].sum() / 3
        )
    df_orc = pd.DataFrame({
        "categoria": CATEGORIAS_DESPESA,
        "limite": [float(limites_db.get(c, 0.0)) for c in CATEGORIAS_DESPESA],
        "media": [float(media_3m.get(c, 0.0)) for c in CATEGORIAS_DESPESA],
    })
    st.caption("Coloque quanto quer gastar por mês em cada categoria. 0 = sem limite. "
               "A média dos últimos 3 meses ajuda a escolher um valor realista.")
    orc_editado = st.data_editor(
        df_orc,
        hide_index=True,
        width="stretch",
        disabled=["categoria", "media"],
        column_config={
            "categoria": st.column_config.TextColumn("Categoria"),
            "limite": st.column_config.NumberColumn("Limite mensal (R$)", min_value=0.0,
                                                    format="localized", step=10.0),
            "media": st.column_config.NumberColumn("Média últimos 3 meses (R$)", format="localized"),
        },
        key="editor_orcamento",
    )
    if st.button("Salvar limites", icon=":material/save:", type="primary"):
        for linha in orc_editado.itertuples():
            limite = round(float(linha.limite or 0), 2)
            registro = session.query(Orcamento).filter_by(categoria=linha.categoria).first()
            if limite <= 0:
                if registro:
                    session.delete(registro)
            elif registro:
                registro.limite = limite
            else:
                session.add(Orcamento(categoria=linha.categoria, limite=limite))
        session.commit()
        st.session_state.pop("editor_orcamento", None)
        st.session_state["extrato_msg"] = "Limites do orçamento salvos!"
        session.close()
        st.rerun()

st.divider()

# --- REGRAS APRENDIDAS ---
regras_db = session.query(RegraCategoria).order_by(RegraCategoria.padrao).all()
st.subheader(f":material/psychology: Regras aprendidas ({len(regras_db)})", anchor=False)
if not regras_db:
    st.caption("Ainda não há regras. Elas aparecem conforme você salva lançamentos.")
else:
    st.caption("Cada lançamento salvo ensina o sistema qual categoria e tipo usar para aquela descrição. "
               "Aqui você pode corrigir uma regra ou marcar para excluir.")
    df_regras = pd.DataFrame([
        {"id": r.id, "excluir": False, "padrao": r.padrao, "categoria": r.categoria, "tipo": r.tipo, "usos": r.usos}
        for r in regras_db
    ])
    regras_editadas = st.data_editor(
        df_regras,
        hide_index=True,
        width="stretch",
        disabled=["padrao", "usos"],
        column_config={
            "id": None,
            "excluir": st.column_config.CheckboxColumn("Excluir"),
            "padrao": st.column_config.TextColumn("Descrição reconhecida"),
            "categoria": st.column_config.SelectboxColumn("Categoria", options=CATEGORIAS, required=True),
            "tipo": st.column_config.SelectboxColumn("Tipo", options=["despesa", "receita"]),
            "usos": st.column_config.NumberColumn("Vezes confirmada"),
        },
        key="editor_regras",
    )
    if st.button("Salvar alterações nas regras", icon=":material/save:"):
        for linha in regras_editadas.itertuples():
            regra = session.get(RegraCategoria, int(linha.id))
            if regra is None:
                continue
            if linha.excluir:
                session.delete(regra)
            else:
                regra.categoria, regra.tipo = linha.categoria, linha.tipo
        session.commit()
        st.session_state.pop("editor_regras", None)
        st.session_state["extrato_msg"] = "Regras atualizadas!"
        session.close()
        st.rerun()

session.close()
