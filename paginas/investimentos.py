"""Investimentos: suas aplicações, a análise da carteira e o comparador de opções.

As contas ficam em investimentos.py; as taxas do dia vêm do Banco Central (mercado.py).
"""
import html
from datetime import date, datetime

import pandas as pd
import streamlit as st

import mercado
from comum import brl, carregar_lancamentos, cartao, escuro, modo_admin, ocultar, titulo
from db import Investimento, Session
from investimentos import (
    INDEXADORES, OPCOES_COMPARADOR, TIPOS, Cenario, analisar, analisar_carteira, num, simular,
)

titulo("Investimentos", "Sua carteira analisada com as taxas do dia do Banco Central.")

OCULTAR = ocultar()
ESCURO = escuro()
VERDE = "#5DCAA5" if ESCURO else "#0F6E56"
VERMELHO = "#F09595" if ESCURO else "#A32D2D"
AMBAR = "#FAC775" if ESCURO else "#854F0B"
TEXTO_2 = "rgba(228,235,232,.65)" if ESCURO else "rgba(31,42,38,.6)"
ICONE = 'font-family:&quot;Material Symbols Rounded&quot;;line-height:1'
# Uma cor por tipo de investimento (verdes para renda fixa, outras cores para o resto)
CORES_TIPO = dict(zip(TIPOS, ["#0F6E56", "#1D9E75", "#5DCAA5", "#378ADD", "#9FE1CB", "#85B7EB",
                              "#7F77DD", "#D85A30", "#888780"]))
AVISO = ("Os números são estimativas para comparar opções; o valor exato é sempre o do app do banco ou da "
         "corretora. Isto não é uma recomendação de investimento: a decisão é sua.")


def reais(valor: float) -> str:
    """Como brl(), mas sempre visível: no comparador os valores são de simulação, não seus."""
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def sinal_pct(valor: float, casas: int = 1) -> str:
    return ("+" if valor >= 0 else "−") + num(abs(valor), casas) + "%"


# ---------- Dados do Banco Central (guardados por 6 horas) ----------
# Se a busca falhar (sem internet), o erro não fica guardado: tenta de novo na próxima abertura.
@st.cache_data(ttl=6 * 3600, show_spinner="Buscando as taxas do dia no Banco Central...")
def _taxas_bcb() -> dict:
    return mercado.taxas_atuais()


@st.cache_data(ttl=6 * 3600, show_spinner="Buscando o histórico do CDI e da inflação...")
def _serie_bcb(codigo: int, desde: date) -> list:
    return mercado.serie(codigo, desde, date.today())


def taxas() -> dict | None:
    try:
        return _taxas_bcb()
    except Exception:  # sem internet, site fora do ar, resposta estranha: segue sem as taxas
        return None


def serie(codigo: int, desde: date) -> list | None:
    try:
        return _serie_bcb(codigo, desde)
    except Exception:
        return None


TAXAS = taxas()
if TAXAS:
    CENARIO_BCB = Cenario(selic=TAXAS["selic"][0], cdi=TAXAS["cdi"][0], ipca=TAXAS["ipca12"][0])
else:
    # Valores só para a tela funcionar; o aviso abaixo pede para conferir
    CENARIO_BCB = Cenario(selic=14.0, cdi=13.9, ipca=4.5)

# ---------- Suas aplicações ----------
session = Session()
registros = session.query(Investimento).all()
invs = [
    dict(id=r.id, nome=r.nome, tipo=r.tipo, instituicao=r.instituicao or "",
         indexador=r.indexador or TIPOS.get(r.tipo, {}).get("indexador", "Sem taxa fixa"), taxa=r.taxa,
         data_aplicacao=r.data_aplicacao.date(), vencimento=r.vencimento.date() if r.vencimento else None,
         liquidez_diaria=bool(r.liquidez_diaria), valor_aplicado=r.valor_aplicado, valor_atual=r.valor_atual,
         atualizado_em=r.atualizado_em.date() if r.atualizado_em else None)
    for r in registros
]
invs.sort(key=lambda i: -i["valor_atual"])


def gasto_mensal_medio() -> float | None:
    """Média das despesas dos últimos 3 meses completos (para a reserva de emergência)."""
    df = carregar_lancamentos(session)
    if df.empty:
        return None
    gastos = df[df["Tipo"] == "despesa"]
    mes_atual = pd.Period(date.today(), freq="M")
    por_mes = gastos.groupby(gastos["Data"].dt.to_period("M"))["Valor"].sum()
    ultimos = por_mes[(por_mes.index < mes_atual) & (por_mes.index >= mes_atual - 3)]
    return float(ultimos.mean()) if len(ultimos) else None


aba_carteira, aba_comparar = st.tabs(
    [":material/account_balance_wallet: Carteira", ":material/compare_arrows: Comparar opções"],
    key="invest_aba",
)

# ===================== CARTEIRA =====================
with aba_carteira:
    # --- Barra de ações (só no computador) ---
    EDITANDO = False
    if modo_admin():
        col_novo, col_editar, _ = st.columns([1.5, 1.5, 2], vertical_alignment="center")
        with col_novo.popover("Nova aplicação", icon=":material/add:", type="primary", width="stretch"):
            nome = st.text_input("Nome", placeholder="Ex.: CDB Banco X 2028", key="inv_nome")
            c_tipo, c_inst = st.columns(2)
            tipo = c_tipo.selectbox("Tipo", list(TIPOS), key="inv_tipo")
            instituicao = c_inst.text_input("Banco ou corretora", placeholder="Ex.: Nubank", key="inv_inst")
            c_idx, c_taxa = st.columns(2)
            # O jeito da taxa já vem certo para o tipo escolhido (dá para trocar)
            indexador = c_idx.selectbox("Como rende", INDEXADORES, key=f"inv_idx_{tipo}",
                                        index=INDEXADORES.index(TIPOS[tipo]["indexador"]))
            taxa = c_taxa.number_input(
                "Taxa", min_value=0.0, step=0.5, format="%.2f", key="inv_taxa",
                disabled=indexador in ("Poupança", "Sem taxa fixa"),
                help="CDB de 110% do CDI → 110 · IPCA + 6,5% → 6,5 · Prefixado de 13% ao ano → 13 · "
                     "Tesouro Selic → 0 (ou o pouquinho a mais que aparece no título)")
            c_data, c_venc = st.columns(2)
            data_aplicacao = c_data.date_input("Data da aplicação", value=date.today(), format="DD/MM/YYYY",
                                               key="inv_data")
            vencimento = c_venc.date_input("Vencimento (se tiver)", value=None, format="DD/MM/YYYY",
                                           key="inv_venc")
            c_apl, c_atual = st.columns(2)
            valor_aplicado = c_apl.number_input("Valor aplicado (R$)", min_value=0.0, step=100.0, format="%.2f",
                                                key="inv_apl")
            valor_atual = c_atual.number_input("Vale hoje (R$)", min_value=0.0, step=100.0, format="%.2f",
                                               key="inv_atual", help="Olhe no app. Vazio (zero) = o mesmo que aplicou.")
            liquidez = st.checkbox("Dá para sacar a qualquer dia (liquidez diária)", key="inv_liq",
                                   value=tipo in ("Poupança", "Tesouro Selic"))
            if st.button("Salvar", type="primary", width="stretch", key="inv_salvar"):
                if not nome.strip():
                    st.error("Dê um nome para a aplicação.")
                elif valor_aplicado <= 0:
                    st.error("O valor aplicado precisa ser maior que zero.")
                elif vencimento and vencimento <= data_aplicacao:
                    st.error("O vencimento precisa ser depois da data da aplicação.")
                else:
                    session.add(Investimento(
                        nome=nome.strip(), tipo=tipo, instituicao=instituicao.strip() or None, indexador=indexador,
                        taxa=taxa if indexador not in ("Poupança", "Sem taxa fixa") else None,
                        data_aplicacao=datetime.combine(data_aplicacao, datetime.min.time()),
                        vencimento=datetime.combine(vencimento, datetime.min.time()) if vencimento else None,
                        liquidez_diaria=liquidez, valor_aplicado=round(valor_aplicado, 2),
                        valor_atual=round(valor_atual or valor_aplicado, 2), atualizado_em=datetime.now(),
                    ))
                    session.commit()
                    for chave in [k for k in st.session_state if str(k).startswith("inv_")]:
                        del st.session_state[chave]
                    st.session_state["extrato_msg"] = f"\"{nome.strip()}\" adicionado à carteira!"
                    session.close()
                    st.rerun()

        if invs:
            EDITANDO = st.session_state.get("inv_editando", False)

            def _alternar():
                st.session_state["inv_editando"] = not st.session_state.get("inv_editando", False)

            col_editar.button("Concluir edição" if EDITANDO else "Atualizar valores",
                              icon=":material/check:" if EDITANDO else ":material/edit:", on_click=_alternar,
                              width="stretch")

    if not invs:
        with cartao():
            st.markdown("**:material/savings: Cadastre sua primeira aplicação**")
            st.markdown("Clique em **Nova aplicação** (no computador) e informe o que você tem: Tesouro, CDB, "
                        "poupança, ações... Com isso o painel mostra quanto rendeu, compara com o CDI e a "
                        "inflação e aponta o que merece atenção.")
            st.caption("Enquanto isso, a aba **Comparar opções** já funciona.")

    elif EDITANDO:
        if OCULTAR:
            st.caption("Desligue \"Ocultar valores\" para editar.")
        else:
            st.caption("Mude o que precisar (para atualizar, troque a coluna **Vale hoje**). Para excluir, marque a "
                       "última coluna. Nada muda até você clicar em \"Salvar alterações\".")
            tabela = pd.DataFrame(invs).drop(columns=["atualizado_em"])
            tabela["Excluir"] = False
            editada = st.data_editor(
                tabela, hide_index=True, width="stretch", key="inv_editor",
                column_order=["nome", "valor_atual", "valor_aplicado", "tipo", "instituicao", "indexador", "taxa",
                              "data_aplicacao", "vencimento", "liquidez_diaria", "Excluir"],
                column_config={
                    "nome": st.column_config.TextColumn("Nome", required=True),
                    "valor_atual": st.column_config.NumberColumn("Vale hoje (R$)", min_value=0.0, format="localized",
                                                                 required=True),
                    "valor_aplicado": st.column_config.NumberColumn("Aplicado (R$)", min_value=0.01,
                                                                    format="localized", required=True),
                    "tipo": st.column_config.SelectboxColumn("Tipo", options=list(TIPOS), required=True),
                    "instituicao": st.column_config.TextColumn("Banco/corretora"),
                    "indexador": st.column_config.SelectboxColumn("Como rende", options=INDEXADORES, required=True),
                    "taxa": st.column_config.NumberColumn("Taxa", min_value=0.0, format="%.2f"),
                    "data_aplicacao": st.column_config.DateColumn("Aplicado em", format="DD/MM/YYYY", required=True),
                    "vencimento": st.column_config.DateColumn("Vencimento", format="DD/MM/YYYY"),
                    "liquidez_diaria": st.column_config.CheckboxColumn("Saque diário"),
                    "Excluir": st.column_config.CheckboxColumn("Excluir"),
                },
            )
            campos = ["nome", "valor_atual", "valor_aplicado", "tipo", "instituicao", "indexador", "taxa",
                      "data_aplicacao", "vencimento", "liquidez_diaria"]
            original = tabela.set_index("id")
            nova = editada.set_index("id")
            a_excluir = nova.index[nova["Excluir"].fillna(False).astype(bool)].tolist()

            def _igual(a, b):
                vazio_a = a is None or (not isinstance(a, str) and pd.isna(a))
                vazio_b = b is None or (not isinstance(b, str) and pd.isna(b))
                return (vazio_a and vazio_b) or (not vazio_a and not vazio_b and a == b)

            alterados = [i for i in nova.index if i not in a_excluir
                         and not all(_igual(nova.loc[i, c], original.loc[i, c]) for c in campos)]
            if alterados or a_excluir:
                st.info(f"Pendente: {len(alterados)} alterada(s), {len(a_excluir)} para excluir.")
                c_ok, c_desfazer, _ = st.columns([1, 1, 4])
                if c_ok.button("Salvar alterações", icon=":material/save:", type="primary"):
                    for i in alterados:
                        linha, reg = nova.loc[i], session.get(Investimento, int(i))
                        if reg is None:
                            continue
                        if not _igual(linha["valor_atual"], original.loc[i, "valor_atual"]):
                            reg.atualizado_em = datetime.now()  # valor conferido hoje
                        reg.nome, reg.tipo, reg.indexador = linha["nome"], linha["tipo"], linha["indexador"]
                        reg.instituicao = linha["instituicao"] or None
                        reg.taxa = None if pd.isna(linha["taxa"]) else float(linha["taxa"])
                        reg.valor_atual = round(float(linha["valor_atual"]), 2)
                        reg.valor_aplicado = round(float(linha["valor_aplicado"]), 2)
                        reg.data_aplicacao = datetime.combine(linha["data_aplicacao"], datetime.min.time())
                        reg.vencimento = (None if pd.isna(linha["vencimento"]) or linha["vencimento"] is None
                                          else datetime.combine(linha["vencimento"], datetime.min.time()))
                        reg.liquidez_diaria = bool(linha["liquidez_diaria"])
                    for i in a_excluir:
                        reg = session.get(Investimento, int(i))
                        if reg is not None:
                            session.delete(reg)
                    session.commit()
                    st.session_state.pop("inv_editor", None)
                    st.session_state["extrato_msg"] = "Carteira atualizada!"
                    session.close()
                    st.rerun()
                if c_desfazer.button("Desfazer"):
                    st.session_state.pop("inv_editor", None)
                    st.rerun()

    else:
        hoje = date.today()
        # CDI e inflação desde a aplicação mais antiga (uma busca só, guardada por 6 horas)
        desde = min(i["data_aplicacao"] for i in invs)
        cdi_diario = serie(mercado.CDI_DIARIO, desde)
        ipca_mensal = serie(mercado.IPCA_MENSAL, desde.replace(day=1))
        analises = [
            analisar(i, hoje,
                     cdi_periodo=mercado.acumulado(cdi_diario, i["data_aplicacao"], hoje) if cdi_diario else None,
                     ipca_periodo=(mercado.acumulado(ipca_mensal, i["data_aplicacao"], hoje, mensal=True)
                                   if ipca_mensal else None))
            for i in invs
        ]
        carteira = analisar_carteira(invs, analises, gasto_mensal_medio(), hoje)
        if cdi_diario is None:
            st.caption(":material/cloud_off: Sem conexão com o Banco Central agora: a comparação com o CDI e a "
                       "inflação aparece quando a internet voltar.")

        # --- Resumo ---
        def numero(rotulo: str, icone: str, cor: str, valor: str, sub: str = "") -> str:
            return (
                '<div style="display:flex;align-items:center;gap:14px;font-family:inherit">'
                f'<div style="width:46px;height:46px;border-radius:50%;background:{cor}26;color:{cor};flex-shrink:0;'
                f'display:flex;align-items:center;justify-content:center"><span style="{ICONE};font-size:24px">'
                f'{icone}</span></div><div style="min-width:0"><div style="font-size:.82em;color:{TEXTO_2}">'
                f'{rotulo}</div><div style="font-size:clamp(1.1em,1.9vw,1.45em);font-weight:600;line-height:1.25;'
                f'white-space:nowrap">{valor}</div>{sub}</div></div>'
            )

        cor_rend = VERDE if carteira["rendeu"] >= 0 else VERMELHO
        c1, c2, c3 = st.columns(3)
        with c1, cartao():
            st.html(numero("Aplicado", "savings", "#378ADD", brl(carteira["aplicado"])))
        with c2, cartao():
            st.html(numero("Vale hoje", "account_balance_wallet", "#1D9E75", brl(carteira["atual"])))
        with c3, cartao():
            sinal = "+" if carteira["rendeu"] >= 0 else "−"
            st.html(numero("Rendeu", "trending_up" if carteira["rendeu"] >= 0 else "trending_down", cor_rend,
                           f'<span style="color:{cor_rend}">{sinal}{brl(abs(carteira["rendeu"]))}</span>',
                           f'<div style="font-size:.78em;color:{cor_rend}">{sinal_pct(carteira["pct"])}</div>'))

        # --- Pontos de atenção | Divisão da carteira ---
        c_pontos, c_div = st.columns([1.15, 1], gap="medium")
        with c_pontos, cartao():
            st.markdown("**:material/lightbulb: Pontos de atenção**")
            cor_nivel = {"alerta": VERMELHO, "dica": AMBAR, "ok": VERDE}
            itens = carteira["pontos"] or [("check_circle", "Nada importante para apontar agora.", "ok")]
            st.html("".join(
                f'<div style="display:flex;gap:10px;align-items:flex-start;padding:7px 0;font-family:inherit;'
                f'border-bottom:1px solid rgba(128,128,128,.14)"><span style="{ICONE};font-size:20px;'
                f'color:{cor_nivel[nivel]}">{icone}</span><span style="font-size:.92em">{html.escape(texto)}</span></div>'
                for icone, texto, nivel in itens[:6]))
        with c_div, cartao():
            st.markdown("**:material/pie_chart: Divisão da carteira**")
            total = carteira["atual"] or 1
            barra = "".join(f'<div title="{html.escape(t)}" style="width:{v / total * 100:.2f}%;background:{CORES_TIPO[t]}">'
                            '</div>' for t, v in carteira["por_tipo"].items())
            legenda = "".join(
                '<div style="display:flex;justify-content:space-between;gap:8px;padding:4px 0;font-size:.9em">'
                f'<span><span style="display:inline-block;width:10px;height:10px;border-radius:50%;'
                f'background:{CORES_TIPO[t]};margin-right:7px"></span>{html.escape(t)}</span>'
                f'<span style="color:{TEXTO_2}">{brl(v)} · {v / total * 100:.0f}%</span></div>'
                for t, v in carteira["por_tipo"].items())
            st.html(f'<div style="font-family:inherit"><div style="display:flex;height:14px;border-radius:999px;'
                    f'overflow:hidden;margin:4px 0 10px">{barra}</div>{legenda}'
                    f'<div style="font-size:.8em;color:{TEXTO_2};margin-top:8px">Saque rápido (liquidez diária): '
                    f'{brl(carteira["saque_rapido"])}</div></div>')

        # --- Cada aplicação ---
        def linha(inv: dict, a: dict) -> str:
            cor = CORES_TIPO.get(inv["tipo"], "#888780")
            icone = TIPOS.get(inv["tipo"], {}).get("icone", "savings")
            cor_pct = VERDE if a["rendeu"] >= 0 else VERMELHO
            chips = []
            if a["pct_do_cdi"] is not None and inv["indexador"] != "Sem taxa fixa":
                if a["aliquota"] == 0:
                    # Isento de IR: comparar com o CDI bruto não é justo, então fica sem cor de "bom/ruim"
                    chips.append((f"{a['pct_do_cdi']:.0f}% do CDI, sem IR", TEXTO_2))
                else:
                    cor_chip = VERDE if a["pct_do_cdi"] >= 95 else AMBAR if a["pct_do_cdi"] >= 85 else VERMELHO
                    chips.append((f"{a['pct_do_cdi']:.0f}% do CDI", cor_chip))
            if a["acima_inflacao"] is not None and a["dias"] >= 30:
                chips.append((f"{num(a['acima_inflacao'])}% acima da inflação" if a["acima_inflacao"] >= 0
                              else f"perdeu {num(abs(a['acima_inflacao']))}% para a inflação",
                              VERDE if a["acima_inflacao"] >= 0 else VERMELHO))
            if a["aliquota"]:
                chips.append((f"IR hoje {num(a['aliquota'])}%", TEXTO_2))
            if inv["vencimento"]:
                chips.append((f"vence {inv['vencimento']:%d/%m/%Y}", TEXTO_2))
            if inv["liquidez_diaria"]:
                chips.append(("saque diário", TEXTO_2))
            chips_html = "".join(f'<span style="border:1px solid {c}55;color:{c};padding:1px 8px;border-radius:999px;'
                                 f'white-space:nowrap">{html.escape(t)}</span>' for t, c in chips)
            detalhe = " · ".join(x for x in [inv["tipo"], inv["instituicao"],
                                             f"aplicado {brl(inv['valor_aplicado'])} em {inv['data_aplicacao']:%d/%m/%y}"] if x)
            liquido = (f' · se sacar hoje ≈ {brl(a["liquido_hoje"])}' if a["imposto"] > 0 else "")
            # Nome e valor na mesma linha; detalhes e etiquetas embaixo, ocupando a largura toda (cabe no celular)
            return (
                '<div style="display:flex;align-items:flex-start;gap:12px;padding:12px 2px;font-family:inherit;'
                'border-bottom:1px solid rgba(128,128,128,.16)">'
                f'<div style="width:40px;height:40px;border-radius:50%;background:{cor}26;color:{cor};flex-shrink:0;'
                f'display:flex;align-items:center;justify-content:center"><span style="{ICONE};font-size:21px">{icone}'
                '</span></div><div style="flex:1;min-width:0">'
                '<div style="display:flex;justify-content:space-between;gap:10px;align-items:baseline">'
                f'<div style="min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">'
                f'{html.escape(inv["nome"])}</div>'
                f'<div style="font-weight:600;white-space:nowrap">{brl(inv["valor_atual"])}</div></div>'
                f'<div style="font-size:.78em;color:{TEXTO_2};margin-top:2px">'
                f'<span style="color:{cor_pct};font-weight:600">{sinal_pct(a["pct"])}</span>{liquido}</div>'
                f'<div style="font-size:.78em;color:{TEXTO_2};margin-top:2px">{html.escape(detalhe)}</div>'
                f'<div style="display:flex;flex-wrap:wrap;gap:6px;font-size:.74em;margin-top:6px">{chips_html}</div>'
                '</div></div>'
            )

        with cartao():
            st.markdown("**:material/list: Suas aplicações**")
            st.html("".join(linha(i, a) for i, a in zip(invs, analises)))
            st.caption("\"% do CDI\" = quanto rendeu comparado ao CDI no mesmo período (100% = igual ao CDI). "
                       "\"Se sacar hoje\" já tira o imposto de renda estimado.")
        st.caption(AVISO)

# ===================== COMPARAR =====================
with aba_comparar:
    st.markdown("Quanto cada opção deixa **no seu bolso** no fim do prazo, já descontando imposto e taxas.")
    c_valor, c_prazo, _ = st.columns([1, 1, 1])
    valor = c_valor.number_input("Quanto quer investir (R$)", min_value=1.0, value=1000.0, step=100.0,
                                 format="%.2f", key="comp_valor")
    PRAZOS = {"6 meses": 182, "1 ano": 365, "2 anos": 730, "3 anos": 1095, "5 anos": 1825}
    prazo = c_prazo.selectbox("Por quanto tempo", list(PRAZOS), index=1, key="comp_prazo")
    dias = PRAZOS[prazo]

    if TAXAS:
        st.caption(f":material/account_balance: Taxas do Banco Central: Selic {num(TAXAS['selic'][0], 2)}% · "
                   f"CDI {num(TAXAS['cdi'][0], 2)}% · inflação dos últimos 12 meses {num(TAXAS['ipca12'][0], 2)}% "
                   f"(atualizado em {TAXAS['cdi'][1]:%d/%m/%Y}).")
    else:
        st.warning("Sem conexão com o Banco Central agora. Confira as taxas em \"Mudar as taxas\" antes de comparar.",
                   icon=":material/cloud_off:")
    with st.expander("Mudar as taxas (para simular outro cenário)", icon=":material/tune:"):
        st.caption("A conta supõe que essas taxas fiquem iguais durante todo o prazo, o que quase nunca acontece. "
                   "Mude para ver o que acontece se os juros caírem ou a inflação subir.")
        t1, t2, t3 = st.columns(3)
        cen = Cenario(
            selic=t1.number_input("Selic (% ao ano)", min_value=0.0, value=CENARIO_BCB.selic, step=0.25, format="%.2f"),
            cdi=t2.number_input("CDI (% ao ano)", min_value=0.0, value=CENARIO_BCB.cdi, step=0.25, format="%.2f"),
            ipca=t3.number_input("Inflação (% ao ano)", min_value=0.0, value=CENARIO_BCB.ipca, step=0.25,
                                 format="%.2f"),
        )

    # Opções: dá para mudar as taxas, desligar ou incluir outras (ex.: o CDB que o seu banco ofereceu)
    exemplos = {"Prefixado": 13.0, "IPCA +": 7.0}
    opcoes = pd.DataFrame([
        dict(Comparar=True, Opção=o["nome"], Tipo=o["tipo"], Rende=o["indexador"],
             Taxa=o["taxa"] if o["taxa"] is not None else exemplos.get(o["indexador"]), Liquidez=o["liquidez"])
        for o in OPCOES_COMPARADOR
    ])
    with st.expander("Opções comparadas (mude as taxas ou inclua a oferta do seu banco)", icon=":material/edit:"):
        st.caption("Tesouro Prefixado e IPCA+ mudam de taxa todo dia: os valores aqui são exemplos. Troque pela taxa "
                   "que aparece no site do Tesouro Direto ou no app. Para incluir uma oferta, use a última linha.")
        opcoes = st.data_editor(
            opcoes, hide_index=True, width="stretch", num_rows="dynamic", key="comp_opcoes",
            column_config={
                "Comparar": st.column_config.CheckboxColumn("Comparar", default=True),
                "Opção": st.column_config.TextColumn("Opção", required=True),
                "Tipo": st.column_config.SelectboxColumn(
                    "Tipo", options=[t for t in TIPOS if TIPOS[t]["indexador"] != "Sem taxa fixa"], required=True),
                "Rende": st.column_config.SelectboxColumn(
                    "Como rende", options=[i for i in INDEXADORES if i != "Sem taxa fixa"], required=True),
                "Taxa": st.column_config.NumberColumn(
                    "Taxa", min_value=0.0, format="%.2f",
                    help="% do CDI → 110 · IPCA + 7% → 7 · Prefixado 13% ao ano → 13 · Selic + 0,1% → 0,1"),
                "Liquidez": st.column_config.TextColumn("Quando dá para sacar"),
            },
        )

    resultados = []
    for _, o in opcoes.iterrows():
        if not o.get("Comparar") or not o.get("Opção") or not o.get("Tipo") or not o.get("Rende"):
            continue
        taxa_o = None if pd.isna(o["Taxa"]) else float(o["Taxa"])
        r = simular(valor, dias, o["Tipo"], o["Rende"], taxa_o, cen)
        if r:
            resultados.append((o, r))
    resultados.sort(key=lambda x: -x[1]["final"])

    if not resultados:
        st.info("Marque pelo menos uma opção para comparar.", icon=":material/info:")
    else:
        melhor = resultados[0][1]["final"]
        poupanca = next((r for o, r in resultados if o["Tipo"] == "Poupança"), None)
        partes = []
        for pos, (o, r) in enumerate(resultados, start=1):
            garantia = TIPOS.get(o["Tipo"], {}).get("garantia")
            largura = max(4.0, (r["final"] - valor) / (melhor - valor) * 100) if melhor > valor else 100
            topo = (f'<span style="background:{VERDE}22;color:{VERDE};padding:1px 9px;border-radius:999px;'
                    'font-size:.75em;margin-left:8px;white-space:nowrap">rende mais nesse prazo</span>') if pos == 1 else ""
            vs_poup = ""
            if poupanca and o["Tipo"] != "Poupança":
                dif = r["final"] - poupanca["final"]
                vs_poup = f" · {'+' if dif >= 0 else '−'}{reais(abs(dif))} que a poupança"
            imposto = f"IR {reais(r['imposto'])} ({num(r['aliquota'])}%)" if r["aliquota"] else "isento de IR"
            custodia = f" · custódia {reais(r['custodia'])}" if r["custodia"] > 0.005 else ""
            partes.append(
                '<div style="padding:12px 2px;border-bottom:1px solid rgba(128,128,128,.16);font-family:inherit">'
                '<div style="display:flex;justify-content:space-between;gap:10px;align-items:baseline;flex-wrap:wrap">'
                f'<div><span style="color:{TEXTO_2};margin-right:6px">{pos}º</span>'
                f'<b>{html.escape(str(o["Opção"]))}</b>{topo}</div>'
                f'<div style="font-weight:600">{reais(r["final"])}</div></div>'
                f'<div style="height:7px;border-radius:999px;background:rgba(128,128,128,.15);margin:7px 0">'
                f'<div style="width:{largura:.1f}%;height:7px;border-radius:999px;background:{VERDE}"></div></div>'
                f'<div style="font-size:.8em;color:{TEXTO_2}">Ganho líquido {reais(r["liquido"])} '
                f'({num(r["anual_liquida"])}% ao ano · {sinal_pct(r["acima_inflacao"])} acima da inflação){vs_poup}</div>'
                f'<div style="font-size:.78em;color:{TEXTO_2};margin-top:2px">{imposto}{custodia}'
                f'{" · garantia: " + garantia if garantia else ""}'
                f'{" · " + html.escape(str(o["Liquidez"])) if o.get("Liquidez") and not pd.isna(o["Liquidez"]) else ""}'
                '</div></div>'
            )
        with cartao():
            st.markdown(f"**:material/leaderboard: {reais(valor)} por {prazo}: quanto você teria no fim**")
            st.html("".join(partes))
        st.caption("O ranking olha só o rendimento. Antes de escolher, pense também em **quando você pode precisar "
                   "do dinheiro** (dinheiro da reserva de emergência precisa de saque rápido) e na **garantia**. "
                   + AVISO)

session.close()
