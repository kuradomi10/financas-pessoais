"""Metas: juntar dinheiro para um objetivo, com progresso, ritmo e previsão de quando termina.

As regras ficam em metas.py; esta página só busca os dados, chama as regras e mostra.
"""
import html
from datetime import date, datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from comum import MESES_PT, OCULTO, brl, carregar_lancamentos, cartao, escuro, modo_admin, ocultar, titulo
from db import DepositoMeta, Meta, Session
from metas import cabe_no_orcamento, evolucao, progresso, sobra_mensal_media

titulo("Metas", "Junte dinheiro para o que importa e veja se está no ritmo certo.")

ESCURO = escuro()
OCULTAR = ocultar()
VERDE = "#5DCAA5" if ESCURO else "#0F6E56"
VERMELHO = "#F09595" if ESCURO else "#A32D2D"
AMBAR = "#FAC775" if ESCURO else "#854F0B"
AZUL = "#85B7EB" if ESCURO else "#185FA5"
TEXTO_2 = "rgba(228,235,232,.65)" if ESCURO else "rgba(31,42,38,.6)"
ICONE = 'font-family:&quot;Material Symbols Rounded&quot;;line-height:1'
SITUACOES = {  # texto e cor de cada situação (metas.progresso)
    "concluida": ("Concluída", VERDE), "no_ritmo": ("No ritmo", VERDE), "atrasada": ("Fora do ritmo", AMBAR),
    "prazo_vencido": ("Prazo passou", VERMELHO), "sem_prazo": ("Sem prazo", AZUL),
}

session = Session()
hoje = date.today()


def mes_ano(d: date) -> str:
    return f"{MESES_PT[d.month - 1]}/{d.year % 100:02d}"


metas = [dict(id=m.id, nome=m.nome, valor_alvo=m.valor_alvo, prazo=m.prazo.date() if m.prazo else None,
              criada_em=m.criada_em.date()) for m in session.query(Meta).order_by(Meta.criada_em).all()]
depositos = {}
for d in session.query(DepositoMeta).order_by(DepositoMeta.data).all():
    depositos.setdefault(d.meta_id, []).append((d.data.date(), d.valor, d.id))

# ---------- Barra de ações (criar e editar só no computador) ----------
col_nova, col_editar, _ = st.columns([1.5, 1.2, 2.3], vertical_alignment="center")
if modo_admin():
    with col_nova.popover("Nova meta", icon=":material/add:", type="primary", width="stretch"):
        with st.form("form_meta", clear_on_submit=True, border=False):
            nome = st.text_input("Nome da meta", placeholder="Ex.: Reserva de emergência, Viagem, Notebook")
            c1, c2 = st.columns(2)
            alvo = c1.number_input("Quanto quer juntar (R$)", min_value=0.0, step=100.0, format="%.2f")
            ja_tem = c2.number_input("Já tem guardado (R$)", min_value=0.0, step=100.0, format="%.2f",
                                     help="Se já começou a juntar, coloque aqui; entra como primeiro depósito.")
            prazo = st.date_input("Até quando (opcional)", value=None, format="DD/MM/YYYY", min_value=hoje)
            if st.form_submit_button("Criar meta", type="primary", width="stretch"):
                if not nome.strip():
                    st.error("Dê um nome para a meta.")
                elif alvo <= 0:
                    st.error("O valor da meta precisa ser maior que zero.")
                else:
                    nova = Meta(nome=nome.strip(), valor_alvo=round(alvo, 2),
                                prazo=datetime.combine(prazo, datetime.min.time()) if prazo else None)
                    session.add(nova)
                    session.flush()  # gera o ID da meta para ligar o primeiro depósito
                    if ja_tem > 0:
                        session.add(DepositoMeta(meta_id=nova.id, valor=round(ja_tem, 2), data=datetime.now()))
                    session.commit()
                    st.session_state["extrato_msg"] = f"Meta \"{nome.strip()}\" criada!"
                    session.close()
                    st.rerun()
    if metas:
        def _alternar():
            st.session_state["metas_editar"] = not st.session_state.get("metas_editar", False)

        editando = st.session_state.get("metas_editar", False)
        col_editar.button("Concluir edição" if editando else "Editar",
                          icon=":material/check:" if editando else ":material/edit:", on_click=_alternar,
                          width="stretch")

if not metas:
    with cartao():
        st.markdown("**:material/flag: Crie sua primeira meta**")
        st.markdown("Uma reserva de emergência, uma viagem, um curso... Diga quanto quer juntar e até quando: "
                    "o painel calcula quanto guardar por mês e avisa se você está no ritmo.")
        st.caption("Dica: uma reserva de emergência costuma ser de 3 a 6 meses dos seus gastos.")
    session.close()
    st.stop()

# ---------- Edição: metas e depósitos ----------
if modo_admin() and st.session_state.get("metas_editar", False):
    if ocultar():
        st.caption("Desligue \"Ocultar valores\" para editar.")
        session.close()
        st.stop()

    def diferencas(original: pd.DataFrame, editada: pd.DataFrame, campos: list[str]):
        """Compara a tabela editada com a original: quais IDs mudaram e quais foram marcados para excluir."""
        o, n = original.set_index("id"), editada.set_index("id")
        excluir = n.index[n["Excluir"].fillna(False).astype(bool)].tolist()
        alterar = [i for i in n.index if i not in excluir and list(n.loc[i, campos]) != list(o.loc[i, campos])]
        return alterar, excluir, n

    st.markdown("**Metas**")
    t_metas = pd.DataFrame(metas).drop(columns=["criada_em"])
    t_metas["Excluir"] = False
    e_metas = st.data_editor(t_metas, hide_index=True, width="stretch", key="metas_editor",
                             column_order=["nome", "valor_alvo", "prazo", "Excluir"], column_config={
                                 "nome": st.column_config.TextColumn("Meta", required=True),
                                 "valor_alvo": st.column_config.NumberColumn("Valor da meta (R$)", min_value=0.01,
                                                                             format="localized", required=True),
                                 "prazo": st.column_config.DateColumn("Prazo", format="DD/MM/YYYY"),
                                 "Excluir": st.column_config.CheckboxColumn(
                                     "Excluir", help="Apaga a meta e todos os depósitos dela."),
                             })
    st.markdown("**Depósitos**")
    nomes = {m["id"]: m["nome"] for m in metas}
    t_dep = pd.DataFrame([dict(id=i, meta=nomes[mid], data=d, valor=v)
                          for mid, lista in depositos.items() for d, v, i in lista],
                         columns=["id", "meta", "data", "valor"]).sort_values("data", ascending=False)
    t_dep["Excluir"] = False
    e_dep = st.data_editor(t_dep, hide_index=True, width="stretch", key="depositos_editor",
                           column_order=["meta", "data", "valor", "Excluir"], column_config={
                               "meta": st.column_config.TextColumn("Meta", disabled=True),
                               "data": st.column_config.DateColumn("Data", format="DD/MM/YYYY", required=True),
                               "valor": st.column_config.NumberColumn(
                                   "Valor (R$)", format="localized", required=True,
                                   help="Negativo = dinheiro que você tirou da meta."),
                               "Excluir": st.column_config.CheckboxColumn("Excluir"),
                           })

    alt_m, exc_m, nova_m = diferencas(t_metas, e_metas, ["nome", "valor_alvo", "prazo"])
    alt_d, exc_d, nova_d = diferencas(t_dep, e_dep, ["data", "valor"])
    if alt_m or exc_m or alt_d or exc_d:
        st.info(f"Pendente: {len(alt_m) + len(alt_d)} alteração(ões), {len(exc_m) + len(exc_d)} para excluir.")
        c_ok, c_desfazer, _ = st.columns([1, 1, 4])
        if c_ok.button("Salvar alterações", icon=":material/save:", type="primary"):
            for i in alt_d:
                dep, linha = session.get(DepositoMeta, int(i)), nova_d.loc[i]
                dep.data = datetime.combine(linha["data"], datetime.min.time())
                dep.valor = round(float(linha["valor"]), 2)
            for i in exc_d:
                session.query(DepositoMeta).filter(DepositoMeta.id == int(i)).delete()
            for i in alt_m:
                meta_reg, linha = session.get(Meta, int(i)), nova_m.loc[i]
                meta_reg.nome, meta_reg.valor_alvo = linha["nome"].strip(), round(float(linha["valor_alvo"]), 2)
                meta_reg.prazo = (None if pd.isna(linha["prazo"])
                                  else datetime.combine(linha["prazo"], datetime.min.time()))
            for i in exc_m:
                # Primeiro os depósitos da meta (o SQLite não apaga "em cascata" sozinho), depois a meta
                session.query(DepositoMeta).filter(DepositoMeta.meta_id == int(i)).delete()
                session.query(Meta).filter(Meta.id == int(i)).delete()
            session.commit()
            for chave in ("metas_editor", "depositos_editor"):
                st.session_state.pop(chave, None)
            st.session_state["extrato_msg"] = "Metas atualizadas!"
            session.close()
            st.rerun()
        if c_desfazer.button("Desfazer"):
            for chave in ("metas_editor", "depositos_editor"):
                st.session_state.pop(chave, None)
            st.rerun()
    session.close()
    st.stop()

# ---------- Resumo: as metas cabem no que sobra por mês? ----------
progressos = [progresso(m, [(d, v) for d, v, _ in depositos.get(m["id"], [])], hoje) for m in metas]
total_guardado = sum(p["guardado"] for p in progressos)
total_alvo = sum(m["valor_alvo"] for m in metas)
conta = cabe_no_orcamento(progressos, sobra_mensal_media(carregar_lancamentos(session), hoje))

with cartao():
    c1, c2 = st.columns([1, 1.6], vertical_alignment="center", gap="medium")
    pct_total = min(100.0, total_guardado / total_alvo * 100) if total_alvo else 0
    c1.html(
        f'<div style="font-family:inherit"><div style="font-size:.82em;color:{TEXTO_2}">Guardado nas metas</div>'
        f'<div style="font-size:1.6em;font-weight:700;line-height:1.2">{brl(total_guardado)}</div>'
        f'<div style="font-size:.8em;color:{TEXTO_2}">de {brl(total_alvo)} · {pct_total:.0f}%</div></div>')
    if conta["necessario_mes"] > 0 and conta["sobra_media"] is not None:
        cor = VERDE if conta["cabe"] else VERMELHO
        icone = "check_circle" if conta["cabe"] else "warning"
        frase = ("Cabe no que costuma sobrar." if conta["cabe"]
                 else "É mais do que costuma sobrar: vale rever prazos ou valores.")
        c2.html(
            f'<div style="display:flex;gap:10px;align-items:flex-start;font-family:inherit">'
            f'<span style="{ICONE};font-size:22px;color:{cor}">{icone}</span><div style="font-size:.92em">'
            f'Para cumprir os prazos, suas metas pedem <b>{brl(conta["necessario_mes"])} por mês</b>. '
            f'Nos últimos 3 meses sobraram, em média, <b>{brl(conta["sobra_media"])} por mês</b>. '
            f'<span style="color:{cor}">{frase}</span></div></div>')
    else:
        c2.caption("Coloque um prazo nas metas para o painel calcular quanto guardar por mês e comparar com o que "
                   "costuma sobrar.")

# ---------- Uma caixa por meta ----------


def caixa_meta(m: dict, p: dict) -> str:
    texto, cor = SITUACOES[p["situacao"]]
    largura = min(100.0, max(0.0, p["pct"]))
    linhas = []
    if p["situacao"] == "concluida":
        linhas.append("Meta alcançada! 🎉")
    else:
        prazo = f" · prazo {m['prazo']:%d/%m/%Y}" if m["prazo"] else ""
        linhas.append(f"Faltam <b>{brl(p['falta'])}</b>{prazo}")
        if p["por_mes"] and p["situacao"] != "prazo_vencido":
            linhas.append(f"Para chegar no prazo: guarde <b>{brl(p['por_mes'])}/mês</b>")
        if p["ritmo"] > 0:
            quando = f", termina em {mes_ano(p['previsao'])}" if p["previsao"] else ""
            linhas.append(f"Seu ritmo: {brl(p['ritmo'])}/mês{quando}")
        else:
            linhas.append("Nenhum depósito nos últimos 3 meses")
    return (
        '<div style="font-family:inherit">'
        '<div style="display:flex;justify-content:space-between;gap:8px;align-items:center">'
        f'<b style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{html.escape(m["nome"])}</b>'
        f'<span style="background:{cor}22;color:{cor};padding:1px 10px;border-radius:999px;font-size:.75em;'
        f'font-weight:600;white-space:nowrap">{texto}</span></div>'
        f'<div style="margin-top:10px;font-size:1.35em;font-weight:700">{brl(p["guardado"])}'
        f'<span style="font-size:.6em;font-weight:400;color:{TEXTO_2}"> de {brl(m["valor_alvo"])}</span></div>'
        '<div style="height:10px;border-radius:999px;background:rgba(128,128,128,.18);margin:8px 0 4px">'
        f'<div style="width:{largura:.1f}%;height:10px;border-radius:999px;background:{cor}"></div></div>'
        f'<div style="font-size:.78em;color:{TEXTO_2};text-align:right">{p["pct"]:.0f}%</div>'
        f'<div style="font-size:.85em;line-height:1.7;margin-top:4px">{"<br>".join(linhas)}</div></div>'
    )


def grafico_evolucao(m: dict, deps: list[tuple[date, float]]) -> go.Figure:
    """Linha do total guardado ao longo do tempo, com a linha tracejada do valor da meta."""
    pontos = evolucao(deps)
    if pontos and pontos[-1][0] < hoje:
        pontos.append((hoje, pontos[-1][1]))  # a linha vai até hoje
    datas, totais = [d for d, _ in pontos], [v for _, v in pontos]
    fig = go.Figure(go.Scatter(
        x=datas, y=totais, mode="lines+markers", line=dict(shape="hv", color=VERDE, width=2.5),
        fill="tozeroy", fillcolor="rgba(29,158,117,.12)", marker=dict(size=6),
        hovertemplate="%{x|%d/%m/%Y}: " + (OCULTO if OCULTAR else "R$ %{y:,.2f}") + "<extra></extra>",
    ))
    fig.add_hline(y=m["valor_alvo"], line_dash="dash", line_color=TEXTO_2,
                  annotation_text="meta", annotation_position="top left")
    if m["prazo"]:
        fig.add_vline(x=datetime.combine(m["prazo"], datetime.min.time()).timestamp() * 1000,
                      line_dash="dot", line_color=TEXTO_2, annotation_text="prazo", annotation_position="top")
    fig.update_layout(height=200, margin=dict(t=20, b=10, l=0, r=10), showlegend=False, separators=",.")
    fig.update_yaxes(range=[0, max(m["valor_alvo"], max(totais, default=0)) * 1.12], showticklabels=not OCULTAR,
                     tickprefix="R$ ", tickformat=",.0f", gridcolor="rgba(128,128,128,.15)")
    fig.update_xaxes(tickformat="%m/%y", showgrid=False)  # "%b" sairia em inglês (Sep, Oct...)
    return fig


colunas = st.columns(2, gap="medium")
for i, (m, p) in enumerate(zip(metas, progressos)):
    with colunas[i % 2], cartao():
        st.html(caixa_meta(m, p))
        deps = [(d, v) for d, v, _ in depositos.get(m["id"], [])]
        with st.expander("Histórico e evolução", icon=":material/show_chart:"):
            if not deps:
                st.caption("Nenhum depósito ainda.")
            else:
                st.plotly_chart(grafico_evolucao(m, deps), width="stretch", config={"displayModeBar": False},
                                key=f"graf_meta_{m['id']}")
                # Últimos depósitos, do mais recente para o mais antigo
                st.html("".join(
                    '<div style="display:flex;justify-content:space-between;padding:5px 0;font-size:.88em;'
                    'border-bottom:1px solid rgba(128,128,128,.14);font-family:inherit">'
                    f'<span style="color:{TEXTO_2}">{d:%d/%m/%Y}</span>'
                    f'<span style="color:{VERDE if v >= 0 else VERMELHO};font-weight:600">'
                    f'{"+ " if v >= 0 else "− "}{brl(abs(v))}</span></div>'
                    for d, v in sorted(deps, reverse=True)[:8]))
                if len(deps) > 8:
                    st.caption(f"Mostrando os 8 mais recentes de {len(deps)}. Todos aparecem em **Editar**.")
        with st.popover("Guardar dinheiro", icon=":material/savings:", width="stretch"):
            tirar = st.toggle("Tirar dinheiro da meta", key=f"tirar_{m['id']}")
            valor = st.number_input("Valor (R$)", min_value=0.01, value=100.0, step=10.0, format="%.2f",
                                    key=f"dep_valor_{m['id']}")
            dia = st.date_input("Data", value=hoje, max_value=hoje, format="DD/MM/YYYY", key=f"dep_data_{m['id']}")
            if st.button("Confirmar", type="primary", width="stretch", key=f"dep_ok_{m['id']}"):
                session.add(DepositoMeta(meta_id=m["id"], valor=round(-valor if tirar else valor, 2),
                                         data=datetime.combine(dia, datetime.now().time())))
                session.commit()
                st.session_state["extrato_msg"] = (f"{brl(valor)} {'tirados de' if tirar else 'guardados em'} "
                                                   f"\"{m['nome']}\"!")
                session.close()
                st.rerun()

st.caption("O dinheiro das metas é separado dos lançamentos: guardar numa meta não conta como gasto. "
           "\"Seu ritmo\" é a média do que você guardou por mês nos últimos 3 meses.")
session.close()
