"""Página inicial: resumo do período, orçamento do mês e gráficos."""
import html
from datetime import date, datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from comum import (
    COR_STATUS, MESES_EXTENSO, OCULTO, PERIODOS_DE_UM_MES, brl, calendario_html, carregar_lancamentos, cartao,
    cores, escuro, filtrar, legenda_periodo, modo_admin, nome_periodo, ocultar, rotulo_mes, titulo,
)
from contas import contas_do_mes
from metas import progresso
from db import ContaFixa, ContaPaga, DepositoMeta, Meta, Orcamento, Session
from extrato import CATEGORIAS_DESPESA

OCULTAR = ocultar()
# Cores do tema de quem está vendo (claro ou escuro)
_cores = cores()
COR_TIPO, COR_CATEGORIA = _cores["tipo"], _cores["categoria"]
session = Session()
df = carregar_lancamentos(session)
limites = {o.categoria: o.limite for o in session.query(Orcamento).all() if o.limite and o.limite > 0}
# Contas fixas e as marcadas como pagas neste mês (para os avisos de vencimento nos Destaques)
contas_fixas = [dict(id=c.id, descricao=c.descricao, categoria=c.categoria, valor=c.valor, tipo=c.tipo,
                     dia_vencimento=c.dia_vencimento, ativa=bool(c.ativa)) for c in session.query(ContaFixa).all()]
contas_marcadas = {p.conta_id: p.transacao_id
                   for p in session.query(ContaPaga).filter(ContaPaga.mes == f"{date.today():%Y-%m}").all()}
# Metas e o progresso de cada uma (para o cartão de metas)
_depositos: dict[int, list] = {}
for _d in session.query(DepositoMeta).all():
    _depositos.setdefault(_d.meta_id, []).append((_d.data.date(), _d.valor))
metas_painel = [
    (m.nome, m.valor_alvo, progresso(dict(valor_alvo=m.valor_alvo, prazo=m.prazo.date() if m.prazo else None,
                                          criada_em=m.criada_em.date()), _depositos.get(m.id, []), date.today()))
    for m in session.query(Meta).order_by(Meta.criada_em).all()
]
session.close()

if df.empty:
    titulo("Painel")
    st.info("Nenhum lançamento ainda. Comece em **Lançamentos** ou, no computador, em **Importar extrato**.",
            icon=":material/info:")
    st.stop()

# No celular, atalho direto para lançar (o menu fica escondido no botão » do canto)
if not modo_admin():
    st.page_link("paginas/lancamentos.py", label="Lançar gasto ou receita", icon=":material/add_circle:")

filtro = filtrar(df)
df_filtrado = filtro["df"]
titulo(nome_periodo(filtro), legenda_periodo(filtro))


# ---------- FUNÇÕES DE APOIO ----------
# ---------- CARTÕES DE RESUMO ----------
def totais_por_mes(base: pd.DataFrame, ate: pd.Period, n: int = 6) -> pd.DataFrame:
    """Receitas, despesas e saldo dos últimos n meses até 'ate' (inclusive), com zero nos meses vazios."""
    meses = pd.period_range(ate - (n - 1), ate, freq="M")
    t = (base.assign(Mes=base["Data"].dt.to_period("M"))
         .pivot_table(index="Mes", columns="Tipo", values="Valor", aggfunc="sum", fill_value=0)
         .reindex(index=meses, columns=["receita", "despesa"], fill_value=0))
    t["saldo"] = t["receita"] - t["despesa"]
    return t


def variacao_pct(atual: float, anterior: float) -> str | None:
    if anterior == 0:
        return None
    pct = round((atual - anterior) / abs(anterior) * 100)
    return "0%" if pct == 0 else f"{pct:+d}%"



# ---------- ORÇAMENTO DO MÊS ----------
# Sempre de um mês inteiro: o mês do período escolhido (ou o atual, se o período tiver vários meses).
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
        '<div style="margin:0 0 14px 0;font-family:inherit">'
        '<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:.95em">'
        f'<span>{html.escape(nome)}</span><span style="opacity:.75">{brl(gasto)} de {brl(limite)}</span></div>'
        '<div style="position:relative;height:8px;border-radius:4px;background:rgba(128,128,128,.22);margin:6px 0 4px">'
        f'<div style="width:{min(pct, 100):.1f}%;height:100%;border-radius:4px;background:{COR_STATUS[status]}"></div>'
        f'{ritmo}</div>'
        f'<div style="font-size:.82em;opacity:.8">{icone} {texto} · {pct:.0f}%</div></div>'
    )


# ---------- CARTÕES DO RESUMO ----------
ESCURO = escuro()
VERDE_BOM = "#5DCAA5" if ESCURO else "#0F6E56"
VERMELHO_RUIM = "#F09595" if ESCURO else "#A32D2D"
TEXTO_2 = "rgba(228,235,232,.65)" if ESCURO else "rgba(31,42,38,.6)"
ICONE = 'font-family:&quot;Material Symbols Rounded&quot;;line-height:1'


def cartao_destaque(saldo: float, diferenca: float | None, comparacao: str | None) -> str:
    """Cartão grande do topo: saudação, saldo em destaque, comparação e quanto do mês já passou."""
    hora = datetime.now().hour
    saudacao = "Bom dia" if 5 <= hora < 12 else "Boa tarde" if hora < 18 else "Boa noite"
    um_mes = filtro["periodo"] in PERIODOS_DE_UM_MES
    nome = MESES_EXTENSO[filtro["inicio"].month - 1].capitalize() if um_mes else filtro["periodo"]
    situacao = "está positivo" if saldo >= 0 else "está no vermelho"
    if filtro["periodo"] == "Mês passado":
        situacao = "fechou positivo" if saldo >= 0 else "fechou no vermelho"
    frase = f"{saudacao}! {nome} {situacao}" if not OCULTAR else f"{saudacao}!"

    pilula = ""
    if diferenca is not None:
        seta = "trending_up" if diferenca >= 0 else "trending_down"
        sinal = "+" if diferenca >= 0 else "−"
        pilula = (f'<div style="background:rgba(255,255,255,.16);border-radius:999px;padding:5px 12px;'
                  f'font-size:.8em;white-space:nowrap;display:flex;align-items:center;gap:5px">'
                  f'<span style="{ICONE};font-size:16px">{seta}</span>{sinal}{brl(abs(diferenca))} {comparacao}</div>')

    progresso = ""
    if filtro["periodo"] == "Este mês":
        hoje = date.today()
        dias_mes = pd.Period(hoje, freq="M").days_in_month
        pct = hoje.day / dias_mes * 100
        faltam = dias_mes - hoje.day
        progresso = (
            '<div style="display:flex;justify-content:space-between;font-size:.78em;opacity:.8;margin-top:16px">'
            f'<span>Mês {pct:.0f}% concluído</span>'
            f'<span>{"último dia" if faltam == 0 else f"faltam {faltam} dia(s)"}</span></div>'
            '<div style="height:6px;background:rgba(0,0,0,.22);border-radius:999px;margin-top:5px">'
            f'<div style="width:{pct:.0f}%;height:6px;background:#9FE1CB;border-radius:999px"></div></div>'
        )
    return (
        '<div style="background:linear-gradient(135deg,#0B5946 0%,#0F6E56 45%,#1D9E75 100%);color:#fff;'
        'border-radius:18px;padding:20px 22px;box-shadow:0 6px 20px rgba(15,110,86,.25);font-family:inherit">'
        '<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap">'
        f'<div><div style="font-size:.9em;opacity:.85">{html.escape(frase)}</div>'
        f'<div style="font-size:.78em;opacity:.75;margin-top:12px">Saldo {"do mês" if um_mes else "do período"}</div>'
        f'<div style="font-size:2.3em;font-weight:700;line-height:1.15;letter-spacing:-.5px">{brl(saldo)}</div></div>'
        f'{pilula}</div>{progresso}</div>'
    )


def cartao_valor(rotulo: str, icone: str, tipo: str, valor: float, delta: str | None,
                 comparacao: str | None, subir_e_bom: bool) -> str:
    """Cartão com ícone num círculo colorido, o valor e a comparação com o mês anterior."""
    cor = COR_TIPO[tipo]
    linha_delta = ""
    if delta:
        bom = delta.startswith("+") == subir_e_bom
        cor_delta = TEXTO_2 if delta == "0%" else VERDE_BOM if bom else VERMELHO_RUIM
        linha_delta = (f'<div style="font-size:.78em;margin-top:2px;color:{cor_delta}">'
                       f'{delta} <span style="color:{TEXTO_2}">{comparacao}</span></div>')
    return (
        '<div style="display:flex;align-items:center;gap:14px;font-family:inherit">'
        f'<div style="width:46px;height:46px;border-radius:50%;background:{cor}26;color:{cor};flex-shrink:0;'
        f'display:flex;align-items:center;justify-content:center"><span style="{ICONE};font-size:24px">{icone}</span></div>'
        f'<div style="min-width:0"><div style="font-size:.82em;color:{TEXTO_2}">{rotulo}</div>'
        f'<div style="font-size:1.45em;font-weight:600;line-height:1.25">{brl(valor)}</div>{linha_delta}</div></div>'
    )


def destaques(mes: pd.Period) -> list[tuple[str, str, str]]:
    """Frases automáticas sobre o mês: (ícone, cor, texto). No máximo 4, as mais úteis primeiro."""
    base = filtro["df_base"]
    gastos = base[base["Tipo"] == "despesa"]
    do_mes = gastos[gastos["Data"].dt.to_period("M") == mes]
    mes_ant = gastos[gastos["Data"].dt.to_period("M") == mes - 1]
    frases = []
    hoje = date.today()

    # 0. Contas fixas atrasadas ou vencendo (só no mês atual; veja a página Contas fixas)
    if mes == pd.Period(hoje, freq="M"):
        situacoes = [c for c in contas_do_mes(contas_fixas, df, contas_marcadas, hoje.year, hoje.month, hoje)
                     if c["tipo"] == "despesa"]
        atrasadas = [c for c in situacoes if c["situacao"] == "atrasada"]
        vencendo = [c for c in situacoes if c["situacao"] in ("hoje", "em_breve")]
        if len(atrasadas) == 1:
            c = atrasadas[0]
            frases.append(("event_busy", VERMELHO_RUIM, f"{c['descricao']} está atrasada há {c['dias']} dia(s)"))
        elif atrasadas:
            frases.append(("event_busy", VERMELHO_RUIM, f"{len(atrasadas)} contas fixas atrasadas"))
        if len(vencendo) == 1:
            c = vencendo[0]
            quando = "hoje" if c["situacao"] == "hoje" else f"em {c['dias']} dia(s)"
            frases.append(("event_upcoming", "#BA7517", f"{c['descricao']} vence {quando} ({brl(c['valor'])})"))
        elif vencendo:
            total = sum(c["valor"] for c in vencendo)
            frases.append(("event_upcoming", "#BA7517",
                           f"{len(vencendo)} contas vencem nos próximos dias ({brl(total)})"))

    # 1. Categorias que estouraram o limite
    por_cat = do_mes.groupby("Categoria")["Valor"].sum()
    for cat, limite in limites.items():
        if por_cat.get(cat, 0) > limite:
            frases.append(("warning", VERMELHO_RUIM, f"{cat} passou {brl(por_cat[cat] - limite)} do limite"))

    # 2. Maior queda e maior alta por categoria, comparando com o mês anterior
    ant_cat = mes_ant.groupby("Categoria")["Valor"].sum()
    variacoes = {c: (por_cat.get(c, 0) - v) / v * 100 for c, v in ant_cat.items() if v >= 50}
    if variacoes:
        cat_queda = min(variacoes, key=variacoes.get)
        if variacoes[cat_queda] <= -10:
            frases.append(("check_circle", VERDE_BOM,
                           f"{cat_queda}: {abs(variacoes[cat_queda]):.0f}% menor que em {MESES_EXTENSO[(mes - 1).month - 1]}"))
        cat_alta = max(variacoes, key=variacoes.get)
        if variacoes[cat_alta] >= 20 and cat_alta not in limites:
            frases.append(("trending_up", VERMELHO_RUIM,
                           f"{cat_alta}: {variacoes[cat_alta]:.0f}% maior que em {MESES_EXTENSO[(mes - 1).month - 1]}"))

    # 3. Previsão: no mês atual, quanto as despesas somam no fim do mês se o ritmo continuar
    if mes == pd.Period(hoje, freq="M") and hoje.day >= 5 and not do_mes.empty:
        previsto = do_mes["Valor"].sum() / hoje.day * mes.days_in_month
        frases.append(("query_stats", COR_TIPO["receita"], f"No ritmo atual, o mês fecha com ~{brl(previsto)} em despesas"))

    # 4. Maior gasto do mês
    if not do_mes.empty:
        maior = do_mes.loc[do_mes["Valor"].idxmax()]
        frases.append(("receipt_long", TEXTO_2, f"Maior gasto: {maior['Descrição']}, {brl(maior['Valor'])}"))
    return frases[:4]


def destaques_html(mes: pd.Period) -> str:
    frases = destaques(mes)
    if not frases:
        return f'<div style="font-size:.88em;color:{TEXTO_2}">Ainda não há o suficiente para comparar este mês.</div>'
    linhas = []
    for i, (icone, cor, texto) in enumerate(frases):
        borda = "border-bottom:1px solid rgba(128,128,128,.15);" if i < len(frases) - 1 else ""
        linhas.append(
            f'<div style="display:flex;gap:10px;align-items:center;padding:8px 0;{borda}font-size:.9em">'
            f'<span style="{ICONE};font-size:20px;color:{cor}">{icone}</span>'
            f'<span>{html.escape(texto)}</span></div>'
        )
    return '<div style="font-family:inherit">' + "".join(linhas) + "</div>"


# Receitas e despesas: por mês, por ano ou desde o início (barras deitadas)
def barras_deitadas(rotulos_y: list[str], receitas_v, despesas_v):
    """Receitas e despesas lado a lado, uma linha por mês/ano, com o valor na ponta da barra."""
    fig = go.Figure()
    for nome, valores, cor in (("Receitas", list(receitas_v), COR_TIPO["receita"]),
                               ("Despesas", list(despesas_v), COR_TIPO["despesa"])):
        fig.add_bar(
            y=rotulos_y, x=valores, name=nome, orientation="h", marker_color=cor,
            text=["" if (OCULTAR or v == 0) else brl(v) for v in valores],
            textposition="auto", insidetextanchor="end", cliponaxis=False,
            hovertemplate=nome + ": " + (OCULTO if OCULTAR else "R$ %{x:,.2f}") + "<extra></extra>",
        )
    maior = max([*receitas_v, *despesas_v, 1])
    fig.update_layout(
        separators=",.", barmode="group", bargap=0.28, bargroupgap=0.06, barcornerradius=4,
        # Altura cresce com o número de linhas; espaço à direita para o valor
        height=80 + 64 * len(rotulos_y), margin=dict(t=6, b=6, l=0, r=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0, traceorder="normal"),
    )
    # A barra maior ocupa ~75% da largura: sobra espaço para o valor sem encostar na barra
    fig.update_xaxes(visible=False, range=[0, maior * 1.35])
    fig.update_yaxes(autorange="reversed", type="category", showgrid=False, ticksuffix="  ", automargin=True)
    return fig


def totais(base: pd.DataFrame, chave) -> pd.DataFrame:
    """Soma receitas e despesas agrupando pela 'chave' (mês, ano...)."""
    return (base.assign(Chave=chave)
            .pivot_table(index="Chave", columns="Tipo", values="Valor", aggfunc="sum", fill_value=0)
            .reindex(columns=["receita", "despesa"], fill_value=0))


# ---------- ABAS ----------
# A aba escolhida fica guardada (key) e continua a mesma depois de qualquer clique
aba_resumo, aba_categorias, aba_evolucao = st.tabs(
    [":material/space_dashboard: Resumo", ":material/donut_large: Categorias", ":material/show_chart: Evolução"],
    key="painel_aba",
)
LAYOUT_BASE = dict(separators=",.", margin=dict(t=10, b=10, l=10, r=10), height=300)

# ===== RESUMO: cartões, orçamento do mês e receitas vs despesas =====
with aba_resumo:
    if df_filtrado.empty:
        st.info("Nenhum lançamento nesse período. Escolha outro período acima ou limpe os filtros na barra lateral.",
                icon=":material/search_off:")
    else:
        receitas = df_filtrado.loc[df_filtrado["Tipo"] == "receita", "Valor"].sum()
        despesas_total = df_filtrado.loc[df_filtrado["Tipo"] == "despesa", "Valor"].sum()
        saldo = receitas - despesas_total

        # Minigráfico: últimos 6 meses até o fim do período. Comparação: só quando o período é um mês.
        mes_ref = pd.Period(filtro["fim"], freq="M")
        historico = totais_por_mes(filtro["df_base"], mes_ref)
        comparar = filtro["periodo"] in PERIODOS_DE_UM_MES
        anterior = historico.iloc[-2] if comparar else None
        descricao = f"vs. {MESES_EXTENSO[(mes_ref - 1).month - 1]}" if comparar else None

        diferenca = saldo - anterior["saldo"] if comparar else None
        st.html(cartao_destaque(saldo, diferenca, descricao))

        # Receitas e despesas: ícone num círculo colorido e a comparação com o mês anterior
        c1, c2 = st.columns(2)
        with c1, cartao():
            st.html(cartao_valor("Receitas", "south_west", "receita", receitas,
                                 variacao_pct(receitas, anterior["receita"]) if comparar else None,
                                 descricao, subir_e_bom=True))
        with c2, cartao():
            # Despesas subindo é ruim: fica vermelho
            st.html(cartao_valor("Despesas", "north_east", "despesa", despesas_total,
                                 variacao_pct(despesas_total, anterior["despesa"]) if comparar else None,
                                 descricao, subir_e_bom=False))

        # Metas: as 3 primeiras, com a barra de progresso (detalhes na página Metas)
        if metas_painel:
            with cartao():
                c_tit, c_link = st.columns([3, 1], vertical_alignment="center")
                c_tit.markdown("**:material/flag: Metas**")
                c_link.page_link("paginas/metas.py", label="Ver metas", icon=":material/arrow_forward:")
                linhas_metas = []
                for nome_meta, alvo, p in metas_painel[:3]:
                    cor = VERDE_BOM if p["situacao"] in ("concluida", "no_ritmo", "sem_prazo") else "#BA7517"
                    linhas_metas.append(
                        '<div style="margin:4px 0 12px;font-family:inherit">'
                        '<div style="display:flex;justify-content:space-between;gap:8px;font-size:.9em">'
                        f'<span>{html.escape(nome_meta)}</span><span style="color:{TEXTO_2}">'
                        f'{brl(p["guardado"])} de {brl(alvo)} · {p["pct"]:.0f}%</span></div>'
                        '<div style="height:8px;border-radius:999px;background:rgba(128,128,128,.18);margin-top:6px">'
                        f'<div style="width:{min(100.0, max(0.0, p["pct"])):.1f}%;height:8px;border-radius:999px;'
                        f'background:{cor}"></div></div></div>')
                st.html("".join(linhas_metas))

        # Destaques do mês (frases tiradas dos dados) e calendário de gastos por dia
        c_dest, c_cal = st.columns([1.15, 1], gap="medium")
        with c_dest, cartao():
            st.markdown("**:material/lightbulb: Destaques**")
            st.html(destaques_html(mes_ref))
        with c_cal, cartao():
            st.markdown(f"**:material/calendar_month: Gastos por dia · {rotulo_mes(mes_ref)}**")
            gastos_mes = filtro["df_base"]
            gastos_mes = gastos_mes[(gastos_mes["Tipo"] == "despesa")
                                    & (gastos_mes["Data"].dt.to_period("M") == mes_ref)]
            st.html(calendario_html(gastos_mes.groupby(gastos_mes["Data"].dt.day)["Valor"].sum().to_dict(),
                                    mes_ref.year, mes_ref.month))

    # Orçamento: sempre de um mês inteiro (o mês do período escolhido, ou o atual)
    with cartao():
        mes_atual = pd.Period(date.today(), freq="M")
        cab_esq, cab_dir = st.columns([3, 2], vertical_alignment="center")
        cab_esq.markdown("**:material/target: Orçamento do mês**")
        if not limites:
            if modo_admin():
                st.caption("Nenhum limite definido ainda. Defina em **Orçamento e regras**, no menu de cima.")
            else:
                st.caption("Nenhum orçamento definido ainda. Os limites são definidos pelo computador.")
        else:
            meses_disponiveis = sorted(set(df["Data"].dt.to_period("M")) | {mes_atual}, reverse=True)
            if st.session_state.get("orcamento_mes") not in meses_disponiveis:
                st.session_state.pop("orcamento_mes", None)
            # Acompanha o período escolhido em cima, quando ele é um mês só
            if filtro["periodo"] in PERIODOS_DE_UM_MES:
                st.session_state["orcamento_mes"] = pd.Period(filtro["inicio"], freq="M")
            mes_orc = cab_dir.selectbox("Mês do orçamento", meses_disponiveis, format_func=rotulo_mes,
                                        key="orcamento_mes", label_visibility="collapsed")
            gastos_mes = (
                df[(df["Tipo"] == "despesa") & (df["Data"].dt.to_period("M") == mes_orc)]
                .groupby("Categoria")["Valor"].sum()
            )
            fracao = date.today().day / mes_atual.days_in_month if mes_orc == mes_atual else None

            ordem_orc = [c for c in CATEGORIAS_DESPESA if c in limites] + [c for c in limites if c not in CATEGORIAS_DESPESA]
            total_gasto = sum(float(gastos_mes.get(c, 0)) for c in ordem_orc)
            total_limite = sum(limites.values())
            resumo = f"{brl(total_gasto)} de {brl(total_limite)} · {total_gasto / total_limite * 100:.0f}% usado"
            if fracao is not None:
                resumo += f" · {fracao * 100:.0f}% do mês já passou"
            st.caption(resumo.replace("$", "\\$"))

            colunas_orc = st.columns(2, gap="large")
            for i, categoria in enumerate(ordem_orc):
                with colunas_orc[i % 2]:
                    st.html(barra_orcamento(categoria, float(gastos_mes.get(categoria, 0)), limites[categoria], fracao))

            sem_limite = gastos_mes[[c for c in gastos_mes.index if c not in limites]]
            if not sem_limite.empty:
                # "\$": sem a barra, dois "R$" na mesma linha viram fórmula matemática no Streamlit
                texto_sem_limite = " · ".join(f"{c} {brl(v)}" for c, v in sem_limite.items()).replace("$", "\\$")
                st.caption("Sem limite definido: " + texto_sem_limite)

    if not df_filtrado.empty:
        # Pizza: quanto do dinheiro do período foi receita e quanto foi despesa
        with cartao():
            st.markdown("**Receitas vs Despesas**")
            por_tipo = df_filtrado.groupby("Tipo")["Valor"].sum().reindex(["receita", "despesa"], fill_value=0)
            fig_pizza = go.Figure(go.Pie(
                labels=["Receitas", "Despesas"], values=por_tipo.values, sort=False, direction="clockwise",
                marker=dict(colors=[COR_TIPO["receita"], COR_TIPO["despesa"]],
                            line=dict(color="rgba(255,255,255,0.9)", width=1.5)),
                textinfo="label+percent" if OCULTAR else "label+value+percent",
                texttemplate=("<b>%{label}</b><br>%{percent}" if OCULTAR
                              else "<b>%{label}</b><br>R$ %{value:,.2f}<br>%{percent}"),
                textposition="inside", insidetextorientation="horizontal",
                hovertemplate="%{label}: " + ("%{percent}" if OCULTAR else "R$ %{value:,.2f} (%{percent})")
                              + "<extra></extra>",
            ))
            fig_pizza.update_layout(**LAYOUT_BASE, showlegend=True,
                                    legend=dict(orientation="v", x=1.02, y=0.5, yanchor="middle"))
            st.plotly_chart(fig_pizza, width="stretch", config={"displayModeBar": False})

if df_filtrado.empty:
    for aba in (aba_categorias, aba_evolucao):
        aba.info("Nenhum lançamento nesse período. Escolha outro período acima.", icon=":material/search_off:")
    st.stop()

# ---------- GRÁFICOS ----------

df_filtrado["MesInicio"] = df_filtrado["Data"].dt.to_period("M").dt.to_timestamp()
# Todos os meses do período aparecem, mesmo os sem lançamento (com zero)
meses = pd.date_range(df_filtrado["MesInicio"].min(), df_filtrado["MesInicio"].max(), freq="MS")
rotulos = [rotulo_mes(m) for m in meses]
despesas = df_filtrado[df_filtrado["Tipo"] == "despesa"]

# ===== CATEGORIAS: para onde foi o dinheiro, ranking e lançamentos de cada categoria =====
with aba_categorias:
    # Para onde foi o dinheiro: despesas por categoria
    with cartao():
        st.markdown("**Para onde foi o dinheiro**")
        if despesas.empty:
            st.caption("Sem despesas no período.")
        else:
            por_cat = despesas.groupby("Categoria")["Valor"].sum()
            ordem_cat = [c for c in CATEGORIAS_DESPESA if c in por_cat.index]
            ordem_cat += [c for c in por_cat.index if c not in ordem_cat]
            fig_rosca = go.Figure(go.Pie(
                labels=ordem_cat, values=[por_cat[c] for c in ordem_cat], hole=0.62, sort=False,
                direction="clockwise",
                marker=dict(colors=[COR_CATEGORIA.get(c, "#8a8984") for c in ordem_cat],
                            # Separador branco fino: fica bom no tema claro e no escuro (o tema informado
                            # pelo Streamlit às vezes não bate com o que aparece, e dava contorno preto)
                            line=dict(color="rgba(255,255,255,0.9)", width=1.5)),
                textinfo="percent", textposition="inside", insidetextorientation="horizontal",
                hovertemplate="%{label}: " + ("%{percent}" if OCULTAR else "R$ %{value:,.2f} (%{percent})")
                              + "<extra></extra>",
            ))
            fig_rosca.update_layout(
                **LAYOUT_BASE, showlegend=True,
                legend=dict(orientation="v", x=1.02, y=0.5, yanchor="middle"),
                annotations=[dict(text=f"total<br><b>{brl(despesas['Valor'].sum())}</b>", showarrow=False,
                                  font=dict(size=14), x=0.5, y=0.5, xref="paper", yref="paper")],
            )
            st.plotly_chart(fig_rosca, width="stretch", config={"displayModeBar": False})

    # Ranking: categorias da que mais gastou para a que menos, no período escolhido
    if not despesas.empty:
        with cartao():
            st.markdown("**Despesas por categoria**")
            ranking = despesas.groupby("Categoria")["Valor"].sum().sort_values(ascending=False)
            pcts = ranking / ranking.sum() * 100
            rotulos_barras = [
                f"{p:.0f}%" if OCULTAR else f"{brl(v)}  ·  {p:.0f}%" for v, p in zip(ranking.values, pcts.values)
            ]
            fig_rank = go.Figure(go.Bar(
                x=ranking.values, y=ranking.index, orientation="h",
                marker=dict(color=[COR_CATEGORIA.get(c, "#8a8984") for c in ranking.index]),
                text=rotulos_barras, textposition="auto", insidetextanchor="end", cliponaxis=False,
                hovertemplate="%{y}: " + ("%{customdata:.0f}%" if OCULTAR else "R$ %{x:,.2f} (%{customdata:.0f}%)")
                              + "<extra></extra>",
                customdata=pcts.values,
            ))
            fig_rank.update_layout(
                separators=",.", barcornerradius=4, bargap=0.35, showlegend=False,
                # Altura cresce com o número de categorias; espaço à direita para o valor
                height=60 + 44 * len(ranking), margin=dict(t=6, b=6, l=0, r=10),
            )
            # A barra maior ocupa ~70% da largura: sobra espaço para o valor sem encostar na barra
            fig_rank.update_xaxes(visible=False, range=[0, ranking.max() * 1.45])
            # automargin: o nome da categoria ganha o espaço que precisar (não corta a primeira letra)
            fig_rank.update_yaxes(autorange="reversed", showgrid=False, ticks="", ticksuffix="  ", automargin=True)
            st.plotly_chart(fig_rank, width="stretch", config={"displayModeBar": False})

    # Lançamentos de uma categoria, escolhida pelos botões
    # (o Streamlit não aceita clique nas fatias da pizza/rosca, por isso os botões)
    if not despesas.empty:
        ordem_det = despesas.groupby("Categoria")["Valor"].sum().sort_values(ascending=False).index.tolist()
        if st.session_state.get("categoria_detalhe") not in ordem_det:
            st.session_state.pop("categoria_detalhe", None)

        with cartao():
            st.markdown("**:material/receipt_long: Ver lançamentos de uma categoria**")
            cat_escolhida = st.pills("Categoria", ordem_det, key="categoria_detalhe", label_visibility="collapsed")
            if not cat_escolhida:
                st.caption("Toque numa categoria para ver os lançamentos dela no período.")
            else:
                itens = despesas[despesas["Categoria"] == cat_escolhida].sort_values("Valor", ascending=False)
                total_cat = itens["Valor"].sum()
                pct_cat = total_cat / despesas["Valor"].sum() * 100
                st.caption((f"{len(itens)} lançamento(s) · total {brl(total_cat)} · "
                            f"{pct_cat:.0f}% das despesas do período").replace("$", "\\$"))
                tabela_cat = itens[["Data", "Descrição", "Valor"]].copy()
                tabela_cat["Data"] = tabela_cat["Data"].dt.date
                tabela_cat["Valor"] = tabela_cat["Valor"].map(brl)
                st.dataframe(tabela_cat, hide_index=True, width="stretch",
                             column_config={"Data": st.column_config.DateColumn("Data", format="DD/MM/YYYY")})

# ===== EVOLUÇÃO: receitas e despesas por mês, por ano e desde o início =====
mensal = totais(df_filtrado, df_filtrado["MesInicio"]).reindex(index=meses, fill_value=0)
base_total = filtro["df_base"]  # todos os lançamentos (respeita tipo, categorias e busca; ignora o período)

with aba_evolucao:
    with cartao():
        cab_esq, cab_dir = st.columns([2, 3], vertical_alignment="center")
        cab_esq.markdown("**Receitas e despesas**")
        st.session_state.setdefault("visao_evolucao", "Por mês")
        visao = cab_dir.segmented_control("Visão", ["Por mês", "Por ano", "Desde o início"], key="visao_evolucao",
                                          label_visibility="collapsed") or "Por mês"

        if visao == "Por mês":
            st.caption("Meses do período escolhido no topo.")
            fig_evo = barras_deitadas(rotulos, mensal["receita"], mensal["despesa"])
            st.plotly_chart(fig_evo, width="stretch", config={"displayModeBar": False})

        elif visao == "Por ano":
            anual = totais(base_total, base_total["Data"].dt.year)
            anos = list(range(int(anual.index.min()), int(anual.index.max()) + 1))
            anual = anual.reindex(index=anos, fill_value=0)
            st.caption("Todos os anos com lançamentos (não depende do período escolhido no topo).")
            fig_evo = barras_deitadas([str(a) for a in anos], anual["receita"], anual["despesa"])
            st.plotly_chart(fig_evo, width="stretch", config={"displayModeBar": False})

        else:  # Desde o início
            inicio = base_total["Data"].min()
            rec_total = base_total.loc[base_total["Tipo"] == "receita", "Valor"].sum()
            desp_total = base_total.loc[base_total["Tipo"] == "despesa", "Valor"].sum()
            st.caption(f"Tudo desde o primeiro lançamento, em {inicio:%d/%m/%Y}.")

            c1, c2, c3 = st.columns(3)
            c1.metric("Receitas desde o início", brl(rec_total), border=True)
            c2.metric("Despesas desde o início", brl(desp_total), border=True)
            c3.metric("Saldo acumulado", brl(rec_total - desp_total), border=True)

            # Saldo acumulado mês a mês: quanto sobrou (ou faltou) somando tudo desde o começo
            meses_tudo = pd.date_range(inicio.to_period("M").to_timestamp(),
                                       base_total["Data"].max().to_period("M").to_timestamp(), freq="MS")
            por_mes = totais(base_total, base_total["Data"].dt.to_period("M").dt.to_timestamp()).reindex(
                index=meses_tudo, fill_value=0)
            acumulado = (por_mes["receita"] - por_mes["despesa"]).cumsum()
            fig_acum = go.Figure(go.Scatter(
                x=[rotulo_mes(m) for m in meses_tudo], y=acumulado.values, mode="lines+markers",
                line=dict(color=COR_TIPO["receita"], width=2), marker=dict(size=8),
                fill="tozeroy", fillcolor="rgba(57,135,229,0.12)",
                hovertemplate="Saldo acumulado: " + (OCULTO if OCULTAR else "R$ %{y:,.2f}") + "<extra></extra>",
            ))
            fig_acum.add_hline(y=0, line_width=1, line_color="rgba(128,128,128,0.5)")
            fig_acum.update_layout(**LAYOUT_BASE, title=dict(text="Saldo acumulado mês a mês", font=dict(size=14)))
            fig_acum.update_layout(margin=dict(t=40, b=10, l=10, r=10))
            fig_acum.update_xaxes(type="category", showgrid=False)
            fig_acum.update_yaxes(tickprefix="R$ ", tickformat=",.0f", gridcolor="rgba(128,128,128,0.15)",
                                  zeroline=False, showticklabels=not OCULTAR)
            st.plotly_chart(fig_acum, width="stretch", config={"displayModeBar": False})

    with st.expander("Ver os números por mês", icon=":material/table_chart:"):
        tabela_mes = mensal.rename(columns={"receita": "Receitas", "despesa": "Despesas"})
        tabela_mes["Saldo"] = tabela_mes["Receitas"] - tabela_mes["Despesas"]
        if not despesas.empty:
            por_cat_mes = (despesas.pivot_table(index="MesInicio", columns="Categoria", values="Valor",
                                                aggfunc="sum", fill_value=0).reindex(index=meses, fill_value=0))
            tabela_mes = tabela_mes.join(por_cat_mes)
        tabela_mes.index = rotulos
        st.dataframe(tabela_mes.map(brl), width="stretch")
