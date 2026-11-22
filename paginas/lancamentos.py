"""Lançar gastos/receitas e ver a lista. No computador, a lista também permite editar e excluir."""
from datetime import date, datetime

import pandas as pd
import streamlit as st

from comum import brl, carregar_lancamentos, filtrar, legenda_periodo, modo_admin, ocultar, titulo
from db import Session, Transacao
from extrato import CATEGORIAS, SEM_HORARIO, aprender_regras, tem_horario

session = Session()
titulo("Lançamentos")

# --- NOVO LANÇAMENTO ---
with st.expander("Novo lançamento", icon=":material/add_circle:", expanded=not modo_admin(),
                 key="secao_novo_lancamento"):
    with st.form("form_adicionar", clear_on_submit=True):
        col_data, col_hora = st.columns(2)
        data_input = col_data.date_input("Data", value=date.today(), format="DD/MM/YYYY")
        # Já vem com a hora de agora; dá para mudar se o gasto foi mais cedo
        hora_input = col_hora.time_input("Hora", value=datetime.now().time().replace(second=0, microsecond=0),
                                         step=60)
        descricao_input = st.text_input("Descrição", placeholder="Ex: Mercado, Salário...")
        categoria_input = st.selectbox("Categoria", CATEGORIAS)
        valor_input = st.number_input("Valor (R$)", min_value=0.0, format="%.2f", step=10.0)
        tipo_input = st.radio("Tipo", ["despesa", "receita"], horizontal=True)
        btn_salvar = st.form_submit_button("Salvar", type="primary", width="stretch")

    if btn_salvar:
        if descricao_input.strip() == "":
            st.error("Preencha a descrição!")
        elif valor_input <= 0:
            st.error("O valor precisa ser maior que zero!")
        else:
            session.add(Transacao(
                data=datetime.combine(data_input, hora_input),
                descricao=descricao_input.strip(),
                categoria=categoria_input,
                valor=round(valor_input, 2),
                tipo=tipo_input,
            ))
            session.commit()
            # O lançamento manual também ensina o sistema
            aprender_regras([{"descricao": descricao_input, "categoria": categoria_input, "tipo": tipo_input}],
                            session)
            st.session_state["extrato_msg"] = f"\"{descricao_input.strip()}\" lançado!"
            session.close()
            st.rerun()

# --- LISTA ---
df = carregar_lancamentos(session)
if df.empty:
    st.info("Nenhum lançamento ainda.")
    session.close()
    st.stop()

filtro = filtrar(df)
df_filtrado = filtro["df"]
st.caption(legenda_periodo(filtro))
if df_filtrado.empty:
    st.info("Nenhum lançamento nesse período. Escolha outro período acima ou limpe os filtros na barra lateral.",
            icon=":material/search_off:")
    session.close()
    st.stop()

# Editar e excluir: só no computador e com os valores visíveis
EDITAVEL = modo_admin() and not ocultar()
if EDITAVEL:
    st.caption("Clique numa célula para editar. Para excluir, marque a última coluna. "
               "Nada muda no banco até você clicar em \"Salvar alterações\".")
elif modo_admin():
    st.caption("Desligue \"Ocultar valores\" para editar ou excluir lançamentos.")

df_tabela = df_filtrado[["ID", "Data", "Descrição", "Categoria", "Valor", "Tipo"]].copy()
# Hora em coluna própria; lançamento sem horário conhecido (ex.: extrato do banco) fica vazio
df_tabela.insert(2, "Hora", [d.time() if tem_horario(d) else None for d in df_tabela["Data"]])
df_tabela["_ordem"] = df_tabela["Data"]
df_tabela["Data"] = df_tabela["Data"].dt.date
df_tabela = df_tabela.sort_values(["_ordem", "ID"], ascending=False).drop(columns="_ordem").reset_index(drop=True)
df_tabela["Excluir"] = False
# A chave muda junto com as linhas mostradas: trocar o filtro descarta edições pendentes,
# para uma edição nunca cair na linha errada
chave_editor = f"editor_lancamentos_{hash(tuple(df_tabela['ID']))}"

if not EDITAVEL:
    df_leitura = df_tabela.drop(columns=["ID", "Excluir"])
    df_leitura["Valor"] = df_leitura["Valor"].map(brl)
    df_leitura["Hora"] = [h.strftime("%H:%M") if h else "—" for h in df_leitura["Hora"]]
    st.dataframe(
        df_leitura, hide_index=True, width="stretch",
        column_config={"Data": st.column_config.DateColumn("Data", format="DD/MM/YYYY")},
    )
else:
    tabela_editada = st.data_editor(
        df_tabela,
        hide_index=True,
        width="stretch",
        column_config={
            "ID": None,
            "Data": st.column_config.DateColumn("Data", format="DD/MM/YYYY", required=True),
            "Hora": st.column_config.TimeColumn(
                "Hora", format="HH:mm", step=60,
                help="Vazio = sem horário conhecido (ex.: veio do extrato do banco)."),
            "Descrição": st.column_config.TextColumn("Descrição", required=True),
            "Categoria": st.column_config.SelectboxColumn("Categoria", options=CATEGORIAS, required=True),
            "Valor": st.column_config.NumberColumn("Valor (R$)", min_value=0.01, format="localized",
                                                   step=0.01, required=True),
            "Tipo": st.column_config.SelectboxColumn("Tipo", options=["despesa", "receita"], required=True),
            "Excluir": st.column_config.CheckboxColumn("Excluir"),
        },
        key=chave_editor,
    )

    colunas_editaveis = ["Data", "Hora", "Descrição", "Categoria", "Valor", "Tipo"]
    original = df_tabela.set_index("ID")
    editada = tabela_editada.set_index("ID")
    a_excluir = editada.index[editada["Excluir"].fillna(False).astype(bool)].tolist()
    def _normal(v):
        # Campo vazio pode voltar da tabela como None ou NaN: trata os dois como "vazio"
        return None if v is None or (not isinstance(v, str) and pd.isna(v)) else v

    alterados = [
        i for i in editada.index
        if i not in a_excluir
        and [_normal(v) for v in editada.loc[i, colunas_editaveis]]
        != [_normal(v) for v in original.loc[i, colunas_editaveis]]
    ]

    if alterados or a_excluir:
        partes = []
        if alterados:
            partes.append(f"{len(alterados)} alterado(s)")
        if a_excluir:
            partes.append(f"{len(a_excluir)} para excluir")
        st.info("Pendente: " + " e ".join(partes) + ".")

        col_ok, col_cancelar, _ = st.columns([1, 1, 4])
        if col_ok.button("Salvar alterações", icon=":material/save:", type="primary"):
            para_aprender = []
            for i in alterados:
                linha = editada.loc[i]
                t = session.get(Transacao, int(i))
                if t is None:
                    continue
                # Hora apagada na tabela = sem horário
                hora = linha["Hora"] if isinstance(linha["Hora"], type(SEM_HORARIO)) else SEM_HORARIO
                t.data = datetime.combine(linha["Data"], hora)
                t.descricao = linha["Descrição"]
                t.categoria = linha["Categoria"]
                t.valor = round(float(linha["Valor"]), 2)
                t.tipo = linha["Tipo"]
                if (linha["Categoria"], linha["Tipo"]) != (original.loc[i, "Categoria"], original.loc[i, "Tipo"]):
                    para_aprender.append({"descricao": t.descricao, "categoria": t.categoria, "tipo": t.tipo})
            for i in a_excluir:
                t = session.get(Transacao, int(i))
                if t is not None:
                    session.delete(t)
            session.commit()
            # Corrigiu categoria ou tipo? O sistema aprende para as próximas importações
            if para_aprender:
                aprender_regras(para_aprender, session)
            st.session_state.pop(chave_editor, None)
            st.session_state["extrato_msg"] = "Lançamentos atualizados!"
            session.close()
            st.rerun()
        if col_cancelar.button("Desfazer"):
            st.session_state.pop(chave_editor, None)
            st.rerun()

session.close()
