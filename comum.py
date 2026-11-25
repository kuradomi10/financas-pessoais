"""Peças usadas por várias páginas do painel: cores, formato de dinheiro, dados e filtros."""
import unicodedata
from datetime import date

import pandas as pd
import streamlit as st

from db import Transacao
from extrato import CATEGORIAS, CATEGORIAS_DESPESA

# --- CORES DOS GRÁFICOS (validadas para daltonismo, uma versão para cada tema) ---
PALETA_ESCURA = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"]
PALETA_CLARA = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]


def cores() -> dict:
    """Cores para o tema de QUEM ESTÁ VENDO (claro ou escuro), calculadas a cada abertura da página.

    Calcular uma vez só, quando o painel liga, faz um celular no tema claro herdar as cores do
    computador no tema escuro (ex.: contornos pretos nos gráficos).
    """
    escuro = st.context.theme.type != "light"
    paleta = PALETA_ESCURA if escuro else PALETA_CLARA
    return {
        "fundo": "#0e1117" if escuro else "#ffffff",
        "texto_2": "#c3c2b7" if escuro else "#52514e",
        "tipo": {"receita": paleta[0], "despesa": paleta[1]},
        # Cada categoria tem sempre a mesma cor, mesmo quando alguma some do filtro
        "categoria": dict(zip(CATEGORIAS_DESPESA, paleta)),
    }


# Cores de situação (orçamento): sempre com ícone e texto junto, nunca só a cor
COR_STATUS = {"ok": "#0ca30c", "atencao": "#fab219", "estourou": "#d03b3b"}
# Ícone de cada categoria (nomes dos ícones "Material Symbols" do Google)
ICONE_CATEGORIA = {
    "Alimentação": "restaurant", "Moradia": "home", "Transporte": "directions_car", "Lazer": "celebration",
    "Saúde": "medical_services", "Assinaturas": "subscriptions", "Dívidas": "credit_card",
    "Outros": "more_horiz", "Salário": "payments", "Renda extra": "work", "Rendimentos": "trending_up",
    "Reembolso": "undo", "Outras receitas": "add_card",
}
DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
MESES_EXTENSO = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                 "setembro", "outubro", "novembro", "dezembro"]

# Espaço do título no cabeçalho (criado pelo dashboard.py; cada página escreve o seu)
AREA_TITULO = None


def titulo(texto: str, legenda: str | None = None):
    area = AREA_TITULO if AREA_TITULO is not None else st
    area.header(texto, anchor=False)
    if legenda:
        area.caption(legenda)

OCULTO = "R$ ••••"

# Estados que precisam sobreviver à troca de página
CHAVES_PERSISTENTES = ["filtro_periodo", "filtro_tipo", "filtro_categorias", "filtro_busca",
                       "filtro_de", "filtro_ate", "orcamento_mes", "visao_evolucao", "categoria_detalhe",
                       "historico_ano", "historico_visao", "historico_mes_dia", "painel_aba", "config_aba"]
PADROES_FILTRO = {"filtro_tipo": "Todos", "filtro_categorias": [], "filtro_busca": ""}
PERIODOS_DE_UM_MES = ("Este mês", "Mês passado")


def manter_estado():
    """O Streamlit apaga o valor de um campo quando a página que o mostra não está aberta.
    Regravar o valor a cada execução faz os filtros continuarem iguais ao trocar de página."""
    for chave in CHAVES_PERSISTENTES:
        if chave in st.session_state:
            st.session_state[chave] = st.session_state[chave]


def modo_admin() -> bool:
    return bool(st.session_state.get("modo_admin"))


def ocultar() -> bool:
    return bool(st.session_state.get("ocultar_valores"))


def brl(valor: float) -> str:
    """1500.5 -> 'R$ 1.500,50' (ou 'R$ ••••' com os valores ocultos)"""
    if ocultar():
        return OCULTO
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def rotulo_mes(p) -> str:
    """Period/Timestamp -> 'nov/26'"""
    return f"{MESES_PT[p.month - 1]}/{p.year % 100:02d}"


def sem_acento(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", str(texto).lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


def carregar_lancamentos(session) -> pd.DataFrame:
    dados = [
        {
            "ID": t.id,
            "Data": pd.to_datetime(t.data),
            "Descrição": t.descricao,
            "Categoria": t.categoria,
            "Valor": t.valor,
            "Tipo": t.tipo,
        }
        for t in session.query(Transacao).all()
    ]
    return pd.DataFrame(dados, columns=["ID", "Data", "Descrição", "Categoria", "Valor", "Tipo"])


def _inicio_mes(d: date, meses_atras: int = 0) -> date:
    ano, mes = d.year, d.month - meses_atras
    while mes <= 0:
        mes += 12
        ano -= 1
    return date(ano, mes, 1)


def _fim_mes(d: date) -> date:
    proximo = _inicio_mes(date(d.year + (d.month == 12), d.month % 12 + 1, 1))
    return date.fromordinal(proximo.toordinal() - 1)


def _periodo_padrao(df: pd.DataFrame) -> str:
    """Abre no mês atual; se ainda não houver nada lançado neste mês, mostra tudo."""
    mes_atual = pd.Period(date.today(), freq="M")
    return "Este mês" if (df["Data"].dt.to_period("M") == mes_atual).any() else "Tudo"


def _limpar_filtros(periodo_padrao: str):
    for chave, valor in PADROES_FILTRO.items():
        st.session_state[chave] = valor
    st.session_state["filtro_periodo"] = periodo_padrao


def filtrar(df: pd.DataFrame) -> dict:
    """Mostra o seletor de período (no topo da página) e os outros filtros (na barra lateral).

    Devolve um dicionário com:
      df        -> lançamentos que passam em todos os filtros (pode estar vazio)
      df_base   -> lançamentos que passam nos filtros, menos o de período (para comparar meses)
      periodo, inicio, fim, extras (texto dos outros filtros ativos, ou "")
    """
    min_data = df["Data"].min().date()
    max_data = df["Data"].max().date()
    hoje = date.today()
    periodos = {
        "Este mês": (_inicio_mes(hoje), _fim_mes(hoje)),
        "Mês passado": (_inicio_mes(hoje, 1), _fim_mes(_inicio_mes(hoje, 1))),
        "Últimos 3 meses": (_inicio_mes(hoje, 2), _fim_mes(hoje)),
        "Últimos 12 meses": (_inicio_mes(hoje, 11), _fim_mes(hoje)),
        "Este ano": (date(hoje.year, 1, 1), date(hoje.year, 12, 31)),
        "Tudo": (min_data, max_data),
        "Personalizado": None,
    }
    periodo_padrao = _periodo_padrao(df)
    st.session_state.setdefault("filtro_periodo", periodo_padrao)
    for chave, valor in PADROES_FILTRO.items():
        st.session_state.setdefault(chave, valor)

    # Período: no topo da página, à vista também no celular
    periodo = st.pills("Período", list(periodos), key="filtro_periodo", label_visibility="collapsed") or "Tudo"
    if periodo == "Personalizado":
        st.session_state.setdefault("filtro_de", min_data)
        st.session_state.setdefault("filtro_ate", max_data)
        c_ini, c_fim, _ = st.columns([1, 1, 3])
        data_inicio = c_ini.date_input("De", format="DD/MM/YYYY", key="filtro_de")
        data_fim = c_fim.date_input("Até", format="DD/MM/YYYY", key="filtro_ate")
        if data_inicio > data_fim:
            data_inicio, data_fim = data_fim, data_inicio
    else:
        data_inicio, data_fim = periodos[periodo]

    # Demais filtros: barra lateral
    st.sidebar.header(":material/filter_alt: Filtros", anchor=False)
    tipo_filtro = st.sidebar.segmented_control("Tipo", ["Todos", "Receitas", "Despesas"], key="filtro_tipo") or "Todos"

    categorias_existentes = [c for c in CATEGORIAS if c in set(df["Categoria"])]
    categorias_existentes += sorted(set(df["Categoria"].dropna()) - set(categorias_existentes))
    # Remove do filtro categorias que deixaram de existir (ex.: depois de excluir lançamentos)
    st.session_state["filtro_categorias"] = [
        c for c in st.session_state["filtro_categorias"] if c in categorias_existentes
    ]
    categorias_filtro = st.sidebar.multiselect(
        "Categorias", categorias_existentes, key="filtro_categorias", placeholder="Todas"
    )
    busca = st.sidebar.text_input("Buscar na descrição", key="filtro_busca", placeholder="Ex: uber, mercado...")
    st.sidebar.button("Limpar filtros", icon=":material/restart_alt:", on_click=_limpar_filtros,
                      args=(periodo_padrao,))

    mask_base = pd.Series(True, index=df.index)
    if tipo_filtro != "Todos":
        mask_base &= df["Tipo"] == ("receita" if tipo_filtro == "Receitas" else "despesa")
    if categorias_filtro:
        mask_base &= df["Categoria"].isin(categorias_filtro)
    if busca.strip():
        mask_base &= df["Descrição"].map(sem_acento).str.contains(sem_acento(busca.strip()), regex=False)
    mask_data = (df["Data"].dt.date >= data_inicio) & (df["Data"].dt.date <= data_fim)

    extras = []
    if tipo_filtro != "Todos":
        extras.append(f"só {tipo_filtro.lower()}")
    if categorias_filtro:
        extras.append(", ".join(categorias_filtro))
    if busca.strip():
        extras.append(f"descrição com \"{busca.strip()}\"")

    return {
        "df": df.loc[mask_base & mask_data].copy(),
        "df_base": df.loc[mask_base].copy(),
        "periodo": periodo,
        "inicio": data_inicio,
        "fim": data_fim,
        "extras": " · ".join(extras),
    }


def nome_periodo(filtro: dict) -> str:
    """'Novembro de 2026' para um mês só; senão o nome do período ('Últimos 3 meses')."""
    if filtro["periodo"] in PERIODOS_DE_UM_MES:
        d = filtro["inicio"]
        return f"{MESES_EXTENSO[d.month - 1].capitalize()} de {d.year}"
    return filtro["periodo"]


def legenda_periodo(filtro: dict) -> str:
    partes = [f"{filtro['inicio']:%d/%m/%Y} a {filtro['fim']:%d/%m/%Y}", f"{len(filtro['df'])} lançamento(s)"]
    if filtro["extras"]:
        partes.append("Filtros: " + filtro["extras"])
    return " · ".join(partes)
