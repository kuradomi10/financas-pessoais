"""Importar extrato ou fatura (só no computador)."""
import pandas as pd
import streamlit as st

from comum import titulo
from extrato import CATEGORIAS, extrair_transacoes, salvar_transacoes

titulo("Importar extrato", "Leia o extrato do banco, revise e salve de uma vez.")

aba_texto, aba_arquivo = st.tabs(["Colar texto", "Enviar arquivo"])
with aba_texto:
    texto_extrato = st.text_area(
        "Cole aqui o texto do extrato",
        height=150,
        placeholder="15/10 iFood *Restaurante R$ 58,90\n16/10 PIX Recebido Cliente R$ 1500,00",
    )
    st.caption("Uma transação por linha, com a data no começo e o valor no fim. "
               "Um C ou D depois do valor indica crédito (receita) ou débito (despesa).")
with aba_arquivo:
    arquivo_extrato = st.file_uploader("Arquivo do extrato (OFX, CSV ou TXT)", type=["ofx", "csv", "txt"])
    st.caption("O OFX é o formato mais confiável: procure por \"exportar extrato\" no app ou site do banco.")

if st.button("Ler extrato", icon=":material/document_scanner:", type="primary"):
    if arquivo_extrato is None and not texto_extrato.strip():
        st.warning("Cole o texto do extrato ou envie um arquivo.")
    else:
        try:
            if arquivo_extrato is not None:
                transacoes = extrair_transacoes(arquivo_bytes=arquivo_extrato.getvalue(),
                                                nome_arquivo=arquivo_extrato.name)
            else:
                transacoes = extrair_transacoes(texto_extrato)
        except Exception as erro:
            st.error(f"Não foi possível ler o extrato: {erro}")
        else:
            if transacoes:
                df_prev = pd.DataFrame(
                    transacoes,
                    columns=["data", "descricao", "categoria", "valor", "tipo", "fonte", "duplicado",
                             "possivel_repetido"],
                )
                df_prev["data"] = pd.to_datetime(df_prev["data"], errors="coerce").dt.date
                duplicado = df_prev.pop("duplicado").fillna(False).astype(bool)
                parecido = df_prev.pop("possivel_repetido").fillna(False).astype(bool)
                # O que já existe (ou parece já existir) no banco vem desmarcado, para não entrar repetido
                df_prev.insert(0, "importar", ~(duplicado | parecido))
                df_prev["aviso"] = [
                    "⚠️ já existe no banco" if d else
                    "⚠️ parece já lançado (mesmo valor, data próxima)" if p else ""
                    for d, p in zip(duplicado, parecido)
                ]
                st.session_state["extrato_preview"] = df_prev
                st.session_state["extrato_duplicados"] = int(duplicado.sum())
                st.session_state["extrato_parecidos"] = int(parecido.sum())
            else:
                st.session_state.pop("extrato_preview", None)
                st.warning("Nenhuma transação encontrada no extrato.")

if "extrato_preview" in st.session_state:
    st.divider()
    st.markdown("**Confira antes de salvar.** Corrija o que precisar e desmarque o que não quiser importar. "
                "O que você salvar aqui o sistema aprende para as próximas importações.")
    n_duplicados = st.session_state.get("extrato_duplicados", 0)
    if n_duplicados:
        st.warning(f"{n_duplicados} lançamento(s) deste extrato já estão no banco e vieram desmarcados. "
                   "Se for mesmo uma compra nova (ex.: duas iguais no mesmo dia), é só marcar.")
    n_parecidos = st.session_state.get("extrato_parecidos", 0)
    if n_parecidos:
        st.warning(f"{n_parecidos} lançamento(s) têm o mesmo valor de algo que você já lançou (por exemplo, "
                   "pelo celular) com data até 2 dias de diferença, e vieram desmarcados. Se for outra compra, "
                   "é só marcar.")
    df_editado = st.data_editor(
        st.session_state["extrato_preview"],
        hide_index=True,
        width="stretch",
        num_rows="dynamic",
        column_config={
            "importar": st.column_config.CheckboxColumn("Importar"),
            "data": st.column_config.DateColumn("Data", format="DD/MM/YYYY", required=True),
            "descricao": st.column_config.TextColumn("Descrição", required=True),
            "categoria": st.column_config.SelectboxColumn("Categoria", options=CATEGORIAS, required=True),
            "valor": st.column_config.NumberColumn("Valor (R$)", min_value=0.0, format="localized",
                                                   step=0.01, required=True),
            "tipo": st.column_config.SelectboxColumn("Tipo", options=["despesa", "receita"], required=True),
            "fonte": st.column_config.TextColumn(
                "Origem", disabled=True,
                help="aprendido = regra das suas correções | palavra-chave = lista fixa | — = não reconhecido",
            ),
            "aviso": st.column_config.TextColumn("Aviso", disabled=True),
        },
        key="editor_extrato",
    )

    selecionadas = df_editado[df_editado["importar"].fillna(False).astype(bool)]
    col_salvar, col_descartar, _ = st.columns([1, 1, 4])

    if col_salvar.button(f"Salvar {len(selecionadas)} lançamento(s)", icon=":material/save:", type="primary",
                         disabled=selecionadas.empty):
        incompletas = selecionadas[["data", "descricao", "categoria", "valor", "tipo"]].isna().any(axis=1)
        if incompletas.any():
            st.error("Há linhas marcadas com campos vazios. Preencha ou desmarque antes de salvar.")
        else:
            total = salvar_transacoes(selecionadas.drop(columns=["importar", "fonte", "aviso"]).to_dict("records"))
            st.session_state.pop("extrato_preview")
            st.session_state["extrato_msg"] = f"{total} lançamento(s) importado(s) do extrato!"
            st.rerun()

    if col_descartar.button("Descartar"):
        st.session_state.pop("extrato_preview")
        st.rerun()
