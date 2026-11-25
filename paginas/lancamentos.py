"""Lançamentos: a lista no estilo extrato do banco, o botão de novo lançamento e (no computador) a edição."""
import html
from datetime import date, datetime

import pandas as pd
import streamlit as st

from comum import (
    DIAS_SEMANA, ICONE_CATEGORIA, brl, carregar_lancamentos, cores, filtrar, legenda_periodo, modo_admin,
    ocultar, titulo,
)
from db import Session, Transacao
from extrato import CATEGORIAS, CATEGORIAS_RECEITA, SEM_HORARIO, aprender_regras, tem_horario

session = Session()
titulo("Lançamentos")

# --- BARRA DE AÇÕES: Novo (todos) e Editar (só no computador) ---
col_novo, col_editar, _ = st.columns([1.5, 1.2, 2.3], vertical_alignment="center")
with col_novo.popover("Novo lançamento", icon=":material/add:", type="primary", width="stretch"):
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

def _alternar_edicao():
    st.session_state["lanc_editar"] = not st.session_state.get("lanc_editar", False)


EDITANDO = False
if modo_admin():
    EDITANDO = st.session_state.get("lanc_editar", False)
    # Botão que muda de nome: "Editar" abre a tabela; "Concluir edição" volta para a lista
    col_editar.button(
        "Concluir edição" if EDITANDO else "Editar",
        icon=":material/check:" if EDITANDO else ":material/edit:",
        on_click=_alternar_edicao, width="stretch",
        help=None if EDITANDO else "Mostra a tabela para editar ou excluir lançamentos",
    )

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

if EDITANDO:
    if ocultar():
        st.caption("Desligue \"Ocultar valores\" para editar ou excluir lançamentos.")
        session.close()
        st.stop()
    st.caption("Clique numa célula para editar. Para excluir, marque a última coluna. "
               "Nada muda no banco até você clicar em \"Salvar alterações\".")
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
    st.stop()


# ---------- Extrato: agrupado por dia, como no app do banco ----------
_cores = cores()


def cor_de(categoria: str, tipo: str) -> str:
    if tipo == "receita" or categoria in CATEGORIAS_RECEITA:
        return _cores["tipo"]["receita"]
    return _cores["categoria"].get(categoria, "#8a8984")


def linha_html(r) -> str:
    cor = cor_de(r["Categoria"], r["Tipo"])
    icone = ICONE_CATEGORIA.get(r["Categoria"], "payments")
    hora = r["Data"].strftime("%H:%M") if tem_horario(r["Data"]) else "—"
    receita = r["Tipo"] == "receita"
    valor = ("+ " if receita else "− ") + brl(r["Valor"])
    estilo_valor = "color:#1D9E75;" if receita else ""
    return (
        '<div style="display:flex;align-items:center;gap:12px;padding:10px 2px;'
        'border-bottom:1px solid rgba(128,128,128,.16)">'
        f'<div style="width:38px;height:38px;border-radius:50%;background:{cor}22;color:{cor};flex-shrink:0;'
        'display:flex;align-items:center;justify-content:center">'
        f'<span style="font-family:&quot;Material Symbols Rounded&quot;;font-size:20px;line-height:1">{icone}</span></div>'
        '<div style="flex:1;min-width:0">'
        f'<div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{html.escape(r["Descrição"])}</div>'
        '<div style="font-size:.78em;margin-top:3px;display:flex;gap:8px;align-items:center;opacity:.9">'
        f'<span style="background:{cor}22;color:{cor};padding:1px 9px;border-radius:999px;font-weight:600">'
        f'{html.escape(r["Categoria"])}</span><span style="opacity:.7">{hora}</span></div></div>'
        f'<div style="font-weight:600;white-space:nowrap;{estilo_valor}">{valor}</div></div>'
    )


def nome_dia(d: date) -> str:
    hoje = date.today()
    base = f"{DIAS_SEMANA[d.weekday()]}, {d:%d/%m}"
    if d == hoje:
        return f"Hoje · {base}"
    if (hoje - d).days == 1:
        return f"Ontem · {base}"
    return base


ordenado = df_filtrado.sort_values(["Data", "ID"], ascending=False)
# Mostra aos poucos para a página não ficar pesada com centenas de lançamentos
st.session_state.setdefault("lanc_limite", 60)
visiveis = ordenado.head(st.session_state["lanc_limite"])

partes = []
for dia, grupo in visiveis.groupby(visiveis["Data"].dt.date, sort=False):
    total_dia = grupo.loc[grupo["Tipo"] == "receita", "Valor"].sum() - grupo.loc[grupo["Tipo"] == "despesa", "Valor"].sum()
    sinal = "+ " if total_dia >= 0 else "− "
    partes.append(
        '<div style="display:flex;justify-content:space-between;font-size:.8em;font-weight:600;opacity:.7;'
        f'margin:16px 2px 2px;text-transform:none">'
        f'<span>{nome_dia(dia)}</span><span>{sinal}{brl(abs(total_dia))}</span></div>'
    )
    partes += [linha_html(r) for _, r in grupo.iterrows()]

with st.container(border=True):
    st.html("".join(partes))

if len(ordenado) > len(visiveis):
    faltam = len(ordenado) - len(visiveis)
    if st.button(f"Mostrar mais ({faltam} restante(s))", icon=":material/expand_more:"):
        st.session_state["lanc_limite"] += 60
        st.rerun()

session.close()
