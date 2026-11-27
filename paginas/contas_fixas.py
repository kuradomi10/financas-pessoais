"""Contas fixas: o que se repete todo mês, quando vence, o que já foi pago e sugestões automáticas.

As regras ficam em contas.py; esta página só busca os dados no banco, chama as regras e mostra.
"""
import html
from datetime import date, datetime

import pandas as pd
import streamlit as st

from comum import (
    ICONE_CATEGORIA, MESES_EXTENSO, brl, carregar_lancamentos, cartao, cores, escuro, modo_admin, ocultar, titulo,
)
from contas import contas_do_mes, detectar_recorrentes
from db import ContaFixa, ContaPaga, Session, Transacao
from extrato import CATEGORIAS, CATEGORIAS_DESPESA, CATEGORIAS_RECEITA

titulo("Contas fixas", "O que se repete todo mês: quando vence, o que já foi pago e o que falta.")

ESCURO = escuro()
VERDE = "#5DCAA5" if ESCURO else "#0F6E56"
VERMELHO = "#F09595" if ESCURO else "#A32D2D"
AMBAR = "#FAC775" if ESCURO else "#854F0B"
TEXTO_2 = "rgba(228,235,232,.65)" if ESCURO else "rgba(31,42,38,.6)"
ICONE = 'font-family:&quot;Material Symbols Rounded&quot;;line-height:1'
_cores = cores()

session = Session()
hoje = date.today()


def carregar_contas() -> list[dict]:
    return [dict(id=c.id, descricao=c.descricao, categoria=c.categoria, valor=c.valor, tipo=c.tipo,
                 dia_vencimento=c.dia_vencimento, ativa=bool(c.ativa))
            for c in session.query(ContaFixa).order_by(ContaFixa.dia_vencimento).all()]


contas = carregar_contas()
df = carregar_lancamentos(session)

# ---------- Barra de ações: nova conta (no computador) e escolha do mês ----------
col_nova, col_editar, col_mes = st.columns([1.5, 1.2, 2.3], vertical_alignment="center")

if modo_admin():
    with col_nova.popover("Nova conta fixa", icon=":material/add:", type="primary", width="stretch"):
        with st.form("form_conta_fixa", clear_on_submit=True, border=False):
            descricao = st.text_input("Descrição", placeholder="Ex.: Aluguel, Internet, Netflix")
            c1, c2 = st.columns(2)
            valor = c1.number_input("Valor (R$)", min_value=0.0, step=10.0, format="%.2f",
                                    help="Se varia (como a conta de luz), use um valor médio.")
            dia = c2.number_input("Vence todo dia", min_value=1, max_value=31, value=10, step=1)
            tipo = st.radio("Tipo", ["despesa", "receita"], horizontal=True,
                            help="Receita fixa = algo que você recebe todo mês, como o salário.")
            categoria = st.selectbox("Categoria", CATEGORIAS)
            if st.form_submit_button("Salvar", type="primary", width="stretch"):
                if not descricao.strip():
                    st.error("Preencha a descrição.")
                elif valor <= 0:
                    st.error("O valor precisa ser maior que zero.")
                elif (tipo == "despesa") != (categoria in CATEGORIAS_DESPESA):
                    st.error(f"A categoria \"{categoria}\" não combina com {tipo}.")
                else:
                    session.add(ContaFixa(descricao=descricao.strip(), categoria=categoria, valor=round(valor, 2),
                                          tipo=tipo, dia_vencimento=int(dia)))
                    session.commit()
                    st.session_state["extrato_msg"] = f"Conta fixa \"{descricao.strip()}\" cadastrada!"
                    session.close()
                    st.rerun()

    if contas:
        def _alternar():
            st.session_state["contas_editar"] = not st.session_state.get("contas_editar", False)

        editando = st.session_state.get("contas_editar", False)
        col_editar.button("Concluir edição" if editando else "Editar",
                          icon=":material/check:" if editando else ":material/edit:",
                          on_click=_alternar, width="stretch")

EDITANDO = modo_admin() and bool(contas) and st.session_state.get("contas_editar", False)

# Mês: este, os anteriores (para conferir o que ficou para trás) e o próximo
mes_atual = pd.Period(hoje, freq="M")
opcoes_mes = [mes_atual + 1] + [mes_atual - i for i in range(0, 6)]
mes = col_mes.selectbox("Mês", opcoes_mes, index=1, label_visibility="collapsed", key="contas_mes",
                        format_func=lambda m: f"{MESES_EXTENSO[m.month - 1].capitalize()} de {m.year}"
                        + (" (este mês)" if m == mes_atual else ""))

# ---------- Edição: tabela com todas as contas ----------
if EDITANDO:
    if ocultar():
        st.caption("Desligue \"Ocultar valores\" para editar.")
        session.close()
        st.stop()
    st.caption("Mude o que precisar. **Ativa** desligada = a conta para de aparecer e de gerar alerta "
               "(o histórico continua). Para apagar de vez, marque **Excluir**.")
    tabela = pd.DataFrame(contas)
    tabela["Excluir"] = False
    editada = st.data_editor(
        tabela, hide_index=True, width="stretch", key="contas_editor",
        column_order=["descricao", "valor", "dia_vencimento", "categoria", "tipo", "ativa", "Excluir"],
        column_config={
            "descricao": st.column_config.TextColumn("Descrição", required=True),
            "valor": st.column_config.NumberColumn("Valor (R$)", min_value=0.01, format="localized", required=True),
            "dia_vencimento": st.column_config.NumberColumn("Dia", min_value=1, max_value=31, step=1, required=True),
            "categoria": st.column_config.SelectboxColumn("Categoria", options=CATEGORIAS, required=True),
            "tipo": st.column_config.SelectboxColumn("Tipo", options=["despesa", "receita"], required=True),
            "ativa": st.column_config.CheckboxColumn("Ativa"),
            "Excluir": st.column_config.CheckboxColumn("Excluir"),
        },
    )
    campos = ["descricao", "valor", "dia_vencimento", "categoria", "tipo", "ativa"]
    original, nova = tabela.set_index("id"), editada.set_index("id")
    a_excluir = nova.index[nova["Excluir"].fillna(False).astype(bool)].tolist()
    alteradas = [i for i in nova.index if i not in a_excluir
                 and list(nova.loc[i, campos]) != list(original.loc[i, campos])]
    if alteradas or a_excluir:
        st.info(f"Pendente: {len(alteradas)} alterada(s), {len(a_excluir)} para excluir.")
        c_ok, c_desfazer, _ = st.columns([1, 1, 4])
        if c_ok.button("Salvar alterações", icon=":material/save:", type="primary"):
            for i in alteradas:
                linha, reg = nova.loc[i], session.get(ContaFixa, int(i))
                if reg is None:
                    continue
                reg.descricao, reg.categoria, reg.tipo = linha["descricao"].strip(), linha["categoria"], linha["tipo"]
                reg.valor, reg.dia_vencimento = round(float(linha["valor"]), 2), int(linha["dia_vencimento"])
                reg.ativa = bool(linha["ativa"])
            for i in a_excluir:
                # Apaga a conta e as marcações de "paga" dela; os lançamentos continuam em Lançamentos
                session.query(ContaPaga).filter(ContaPaga.conta_id == int(i)).delete()
                reg = session.get(ContaFixa, int(i))
                if reg is not None:
                    session.delete(reg)
            session.commit()
            st.session_state.pop("contas_editor", None)
            st.session_state["extrato_msg"] = "Contas fixas atualizadas!"
            session.close()
            st.rerun()
        if c_desfazer.button("Desfazer"):
            st.session_state.pop("contas_editor", None)
            st.rerun()
    session.close()
    st.stop()

# ---------- Situação do mês ----------
chave_mes = f"{mes.year}-{mes.month:02d}"
marcadas = {p.conta_id: p.transacao_id
            for p in session.query(ContaPaga).filter(ContaPaga.mes == chave_mes).all()}
do_mes = contas_do_mes(contas, df, marcadas, mes.year, mes.month, hoje)

if not contas:
    with cartao():
        st.markdown("**:material/event_repeat: Cadastre suas contas fixas**")
        st.markdown("Aluguel, internet, celular, assinaturas, salário... Com elas cadastradas, o painel avisa quando "
                    "uma conta está para vencer ou atrasada e reconhece sozinho o pagamento quando ele aparece "
                    "nos seus lançamentos.")
        st.caption("Logo abaixo, se houver, aparecem sugestões tiradas do seu histórico.")
elif not do_mes:
    st.info("Todas as contas fixas estão desativadas. Reative em **Editar**.", icon=":material/info:")
else:
    despesas = [c for c in do_mes if c["tipo"] == "despesa"]
    previsto = sum(c["valor_pago"] if c["valor_pago"] is not None else c["valor"] for c in despesas)
    pago = sum(c["valor_pago"] for c in despesas if c["valor_pago"] is not None)
    atrasadas = [c for c in despesas if c["situacao"] == "atrasada"]

    def numero(rotulo: str, icone: str, cor: str, valor: str, sub: str = "") -> str:
        return (
            '<div style="display:flex;align-items:center;gap:14px;font-family:inherit">'
            f'<div style="width:46px;height:46px;border-radius:50%;background:{cor}26;color:{cor};flex-shrink:0;'
            f'display:flex;align-items:center;justify-content:center"><span style="{ICONE};font-size:24px">{icone}'
            f'</span></div><div style="min-width:0"><div style="font-size:.82em;color:{TEXTO_2}">{rotulo}</div>'
            f'<div style="font-size:clamp(1.1em,1.9vw,1.45em);font-weight:600;line-height:1.25;white-space:nowrap">'
            f'{valor}</div>{sub}</div></div>'
        )

    c1, c2, c3 = st.columns(3)
    with c1, cartao():
        st.html(numero("Contas fixas do mês", "event_repeat", "#378ADD", brl(previsto),
                       f'<div style="font-size:.78em;color:{TEXTO_2}">{len(despesas)} conta(s)</div>'))
    with c2, cartao():
        st.html(numero("Já pago", "check_circle", VERDE, brl(pago)))
    with c3, cartao():
        cor_falta = VERMELHO if atrasadas else AMBAR if previsto - pago > 0 else VERDE
        sub = (f'<div style="font-size:.78em;color:{VERMELHO}">{len(atrasadas)} atrasada(s)</div>'
               if atrasadas else "")
        st.html(numero("Falta pagar", "pending", cor_falta, brl(max(0.0, previsto - pago)), sub))

    # Texto e cor de cada situação (receita fala em "receber" em vez de "pagar")
    def etiqueta(c: dict) -> tuple[str, str]:
        receita = c["tipo"] == "receita"
        if c["situacao"] == "paga":
            texto = "Recebida" if receita else "Paga"
            if c["origem"] == "encontrada":
                texto += " · achada nos lançamentos"
            return texto, VERDE
        if c["situacao"] == "atrasada":
            return f"{'Não recebida' if receita else 'Atrasada'} há {c['dias']} dia(s)", VERMELHO
        if c["situacao"] == "hoje":
            return "Vence hoje" if not receita else "Previsto para hoje", AMBAR
        if c["situacao"] == "em_breve":
            return f"Vence em {c['dias']} dia(s)" if not receita else f"Em {c['dias']} dia(s)", AMBAR
        return f"Dia {c['vencimento']:%d/%m}", TEXTO_2

    def linha_html(c: dict) -> str:
        receita = c["tipo"] == "receita"
        cor = _cores["tipo"]["receita"] if receita else _cores["categoria"].get(c["categoria"], "#888780")
        icone = ICONE_CATEGORIA.get(c["categoria"], "event_repeat")
        texto, cor_et = etiqueta(c)
        valor = c["valor_pago"] if c["valor_pago"] is not None else c["valor"]
        return (
            '<div style="display:flex;align-items:center;gap:12px;font-family:inherit">'
            f'<div style="width:38px;height:38px;border-radius:50%;background:{cor}22;color:{cor};flex-shrink:0;'
            f'display:flex;align-items:center;justify-content:center"><span style="{ICONE};font-size:20px">{icone}'
            '</span></div><div style="flex:1;min-width:0">'
            f'<div style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{html.escape(c["descricao"])}</div>'
            '<div style="font-size:.78em;margin-top:3px;display:flex;gap:8px;flex-wrap:wrap;align-items:center">'
            f'<span style="background:{cor_et}22;color:{cor_et};padding:1px 9px;border-radius:999px;font-weight:600">'
            f'{html.escape(texto)}</span><span style="color:{TEXTO_2}">vence dia {c["dia_vencimento"]} · '
            f'{html.escape(c["categoria"])}</span></div></div>'
            f'<div style="font-weight:600;white-space:nowrap;{"color:#1D9E75;" if receita else ""}">'
            f'{"+ " if receita else ""}{brl(valor)}</div></div>'
        )

    def marcar_paga(c: dict, valor: float, dia_pago: date):
        """Cria o lançamento de verdade e liga ele à conta fixa deste mês."""
        momento = datetime.combine(dia_pago, datetime.now().time().replace(second=0, microsecond=0))
        t = Transacao(data=momento, descricao=c["descricao"], categoria=c["categoria"], valor=round(valor, 2),
                      tipo=c["tipo"])
        session.add(t)
        session.flush()  # gera o ID do lançamento antes de salvar a ligação
        session.query(ContaPaga).filter(ContaPaga.conta_id == c["id"], ContaPaga.mes == chave_mes).delete()
        session.add(ContaPaga(conta_id=c["id"], mes=chave_mes, transacao_id=t.id))
        session.commit()

    with cartao():
        st.markdown(f"**:material/checklist: {MESES_EXTENSO[mes.month - 1].capitalize()} de {mes.year}**")
        for c in do_mes:
            col_info, col_acao = st.columns([5, 1.3], vertical_alignment="center")
            col_info.html(linha_html(c))
            if c["situacao"] != "paga" and mes <= mes_atual:
                rotulo = "Recebi" if c["tipo"] == "receita" else "Paguei"
                with col_acao.popover(rotulo, icon=":material/check:", width="stretch"):
                    st.caption("Cria o lançamento e marca a conta como paga neste mês.")
                    v = st.number_input("Valor (R$)", min_value=0.01, value=float(c["valor"]), step=1.0,
                                        format="%.2f", key=f"pg_valor_{c['id']}_{chave_mes}")
                    padrao = hoje if mes == mes_atual else c["vencimento"]
                    d = st.date_input("Data", value=padrao, format="DD/MM/YYYY", key=f"pg_data_{c['id']}_{chave_mes}")
                    if st.button("Confirmar", type="primary", width="stretch", key=f"pg_ok_{c['id']}_{chave_mes}"):
                        marcar_paga(c, v, d)
                        feito = "recebida" if c["tipo"] == "receita" else "paga"
                        st.session_state["extrato_msg"] = f"\"{c['descricao']}\" marcada como {feito}!"
                        session.close()
                        st.rerun()
        st.caption("Quando o pagamento aparece nos seus lançamentos (por exemplo, no extrato importado), a conta fica "
                   "paga sozinha. Apagou o lançamento em **Lançamentos**? A conta volta a ficar em aberto.")

# ---------- Sugestões automáticas (só no computador) ----------
if modo_admin():
    sugestoes = detectar_recorrentes(df, hoje, [c["descricao"] for c in contas])
    if sugestoes:
        with cartao():
            st.markdown("**:material/auto_awesome: Parecem contas fixas**")
            st.caption("Encontradas no seu histórico: aparecem quase todo mês, com valor parecido.")
            for s in sugestoes[:8]:
                col_info, col_acao = st.columns([5, 1.3], vertical_alignment="center")
                col_info.html(
                    f'<div style="font-family:inherit"><div>{html.escape(s["descricao"])}</div>'
                    f'<div style="font-size:.78em;color:{TEXTO_2}">{"+ " if s["tipo"] == "receita" else ""}'
                    f'{brl(s["valor"])} · por volta do dia {s["dia_vencimento"]} · {html.escape(s["categoria"])} · '
                    f'apareceu em {s["meses"]} dos últimos 6 meses</div></div>')
                if col_acao.button("Adicionar", icon=":material/add:", width="stretch",
                                   key=f"sug_{s['descricao']}_{s['tipo']}"):
                    categoria = s["categoria"]
                    validas = CATEGORIAS_DESPESA if s["tipo"] == "despesa" else CATEGORIAS_RECEITA
                    if categoria not in validas:
                        categoria = validas[-1]
                    session.add(ContaFixa(descricao=s["descricao"], categoria=categoria, valor=s["valor"],
                                          tipo=s["tipo"], dia_vencimento=s["dia_vencimento"]))
                    session.commit()
                    st.session_state["extrato_msg"] = f"\"{s['descricao']}\" virou conta fixa!"
                    session.close()
                    st.rerun()

session.close()
