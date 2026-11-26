"""Limites do orçamento e regras aprendidas (só no computador)."""
import os
from datetime import date

import pandas as pd
import streamlit as st

import acesso
import db
import sincronizar
from comum import carregar_lancamentos, cartao, ocultar, titulo
from db import Orcamento, RegraCategoria, Session
from extrato import CATEGORIAS, CATEGORIAS_DESPESA

session = Session()
titulo("Orçamento e regras")
# Cada assunto numa aba (a aba escolhida fica guardada, mesmo depois de salvar algo)
aba_orc, aba_regras, aba_celular, aba_form, aba_backup = st.tabs(
    [":material/target: Orçamento", ":material/psychology: Regras", ":material/smartphone: Celular",
     ":material/edit_note: Formulário", ":material/backup: Backup"],
    key="config_aba",
)

with aba_orc:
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

with aba_regras:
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

with aba_celular:
    # --- ACESSO PELO CELULAR ---
    st.subheader(":material/smartphone: Acesso pelo celular", anchor=False)
    casa = acesso.nome_wifi_casa()
    atual = acesso.wifi_atual()

    col_a, col_b = st.columns(2)
    col_a.markdown(f"**Wi-Fi da sua casa:** {casa or '_não definido_'}")
    col_b.markdown(f"**Wi-Fi conectado agora:** {atual or '_nenhum (cabo ou desconectado)_'}")

    if casa and atual == casa:
        ip_casa = acesso.endereco_na_rede_de_casa()
        st.success(f"Você está em casa: o celular entra pelo Wi-Fi em **http://{ip_casa}:8501** (com senha).",
                   icon=":material/home:")
    else:
        st.info("O celular só entra pelo **Tailscale** agora. Aparelhos deste Wi-Fi são recusados, "
                "porque esta não é a rede da sua casa.", icon=":material/lock:")

    st.caption("O celular só pode entrar pelo Wi-Fi quando o computador está na rede da sua casa. "
               "Em qualquer outra rede (trabalho, faculdade, café), só pelo Tailscale.")

    if atual and atual != casa:
        if st.button(f"Marcar \"{atual}\" como a rede da minha casa", icon=":material/home:"):
            acesso.definir_wifi_casa(atual)
            st.session_state["extrato_msg"] = f"\"{atual}\" marcada como a rede da sua casa."
            st.rerun()
        st.caption("Só clique se você estiver em casa agora.")

    with st.form("form_wifi_casa", clear_on_submit=True, border=False):
        col_nome, col_ok = st.columns([3, 1], vertical_alignment="bottom")
        nome_digitado = col_nome.text_input("Ou digite o nome do Wi-Fi da sua casa",
                                            placeholder="Exatamente como aparece no celular")
        if col_ok.form_submit_button("Salvar nome", icon=":material/save:", width="stretch"):
            if nome_digitado.strip():
                acesso.definir_wifi_casa(nome_digitado.strip())
                st.session_state["extrato_msg"] = f"\"{nome_digitado.strip()}\" marcada como a rede da sua casa."
                st.rerun()

    if casa and st.button("Esquecer a rede de casa", icon=":material/delete:"):
        acesso.definir_wifi_casa(None)
        st.session_state["extrato_msg"] = "Rede de casa esquecida. O celular agora só entra pelo Tailscale."
        st.rerun()

with aba_form:
    # --- FORMULÁRIO DO CELULAR (lançar com o computador desligado) ---
    st.subheader(":material/edit_note: Lançar com o computador desligado", anchor=False)
    st.caption("Um Formulário Google no celular guarda os gastos numa planilha. Quando o computador liga, "
               "o painel traz os novos lançamentos sozinho (no máximo a cada 5 minutos).")

    link_atual = sincronizar.link_csv()
    if link_atual:
        st.success("Formulário configurado.", icon=":material/check_circle:")
        col_sync, col_tirar, _ = st.columns([1, 1, 2])
        if col_sync.button("Sincronizar agora", icon=":material/sync:", type="primary"):
            with st.spinner("Buscando respostas do formulário..."):
                resultado = sincronizar.sincronizar()
            if resultado["erro"]:
                st.error(resultado["erro"], icon=":material/error:")
            else:
                st.session_state["extrato_msg"] = (f"{resultado['novos']} lançamento(s) novo(s) do formulário."
                                                   if resultado["novos"] else "Nenhuma resposta nova no formulário.")
                for aviso in resultado["avisos"]:
                    st.warning(aviso)
                if not resultado["avisos"]:
                    st.rerun()
        if col_tirar.button("Desligar formulário", icon=":material/link_off:"):
            sincronizar.salvar_link_csv(None)
            st.session_state["extrato_msg"] = "Formulário desligado. As respostas já importadas continuam no painel."
            st.rerun()
    else:
        st.info("Nenhum formulário configurado ainda.", icon=":material/info:")

    with st.form("form_link_csv", clear_on_submit=True, border=False):
        col_link, col_ok = st.columns([3, 1], vertical_alignment="bottom")
        novo_link = col_link.text_input(
            "Link de \"Publicar na Web\" da planilha" if not link_atual else "Trocar o link da planilha",
            placeholder="https://docs.google.com/spreadsheets/d/e/...  (página da web ou CSV, tanto faz)",
        )
        if col_ok.form_submit_button("Salvar link", icon=":material/save:", width="stretch") and novo_link.strip():
            try:
                sincronizar.salvar_link_csv(novo_link)
            except ValueError as erro:
                st.error(str(erro), icon=":material/error:")
            else:
                teste = sincronizar.sincronizar()
                if teste["erro"]:
                    st.error(f"Link salvo, mas a leitura falhou: {teste['erro']}", icon=":material/error:")
                else:
                    st.session_state["extrato_msg"] = (f"Formulário configurado. {teste['novos']} lançamento(s) "
                                                       "trazido(s) da planilha.")
                    st.rerun()

with aba_backup:
    # --- CÓPIAS DE SEGURANÇA (no computador e no OneDrive) ---
    st.subheader(":material/backup: Cópias de segurança", anchor=False)
    st.caption("Todo dia, na primeira vez que o painel abre, o banco é copiado para a pasta \"backups\" do projeto "
               "e para o OneDrive. Ficam guardadas as cópias dos últimos 30 dias em cada lugar.")

    def _quando(arquivo: str | None) -> str:
        if not arquivo:
            return "nenhuma cópia ainda"
        dia = date.fromisoformat(os.path.basename(arquivo)[len("financeiro_"):-len(".db")])
        return "hoje" if dia == date.today() else f"{dia:%d/%m/%Y}"

    situacao = db.situacao_backup()
    col_pc, col_nuvem = st.columns(2)
    with col_pc, cartao():
        st.markdown("**:material/computer: Neste computador**")
        st.markdown(f"Última cópia: **{_quando(situacao['ultimo_local'])}** · {situacao['qtd_local']} guardada(s)")
        if st.button("Abrir pasta", icon=":material/folder_open:", key="abrir_backup_local",
                     disabled=not os.path.isdir(situacao["pasta_local"])):
            os.startfile(situacao["pasta_local"])
    with col_nuvem, cartao():
        st.markdown("**:material/cloud_done: No OneDrive**")
        if situacao["pasta_nuvem"]:
            st.markdown(f"Última cópia: **{_quando(situacao['ultimo_nuvem'])}** · "
                        f"{situacao['qtd_nuvem']} guardada(s)")
            if st.button("Abrir pasta", icon=":material/folder_open:", key="abrir_backup_nuvem",
                         disabled=not os.path.isdir(situacao["pasta_nuvem"])):
                os.startfile(situacao["pasta_nuvem"])
        else:
            st.markdown("Desligado: o OneDrive não foi encontrado neste computador.")

    with st.expander("Como recuperar os dados de uma cópia", icon=":material/settings_backup_restore:"):
        st.markdown(
            "1. Feche o painel (feche a janela preta ou aperte **Ctrl + C** no terminal).\n"
            "2. Abra a pasta das cópias e escolha a do dia que você quer (o nome tem a data: "
            "`financeiro_AAAA-MM-DD.db`).\n"
            "3. Copie esse arquivo para a pasta do projeto e renomeie para **financeiro.db**, substituindo o atual.\n"
            "4. Abra o painel de novo.\n\n"
            "Em um computador novo: instale o projeto, entre no OneDrive com a mesma conta e faça o passo 3 "
            "com a cópia mais recente da pasta **Backup Finanças**.")

session.close()
