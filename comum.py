"""Peças usadas por várias páginas do painel: cores, formato de dinheiro, dados e filtros."""
import unicodedata
from datetime import date

import pandas as pd
import streamlit as st

from db import Transacao
from extrato import CATEGORIAS, CATEGORIAS_DESPESA

# --- CORES DOS GRÁFICOS (validadas para daltonismo, uma versão para cada tema) ---
TEMA_ESCURO = st.context.theme.type != "light"
if TEMA_ESCURO:
    COR_FUNDO, COR_TEXTO_2 = "#0e1117", "#c3c2b7"
    PALETA = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"]
else:
    COR_FUNDO, COR_TEXTO_2 = "#ffffff", "#52514e"
    PALETA = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
COR_TIPO = {"receita": PALETA[0], "despesa": PALETA[1]}
# Cada categoria tem sempre a mesma cor, mesmo quando alguma some do filtro
COR_CATEGORIA = dict(zip(CATEGORIAS_DESPESA, PALETA))
# Cores de situação (orçamento): sempre com ícone e texto junto, nunca só a cor
COR_STATUS = {"ok": "#0ca30c", "atencao": "#fab219", "estourou": "#d03b3b"}
MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

OCULTO = "R$ ••••"

# Estados que precisam sobreviver à troca de página
CHAVES_PERSISTENTES = ["filtro_periodo", "filtro_tipo", "filtro_categorias", "filtro_busca",
                       "filtro_de", "filtro_ate", "orcamento_mes"]
PADROES_FILTRO = {"filtro_periodo": "Tudo", "filtro_tipo": "Todos", "filtro_categorias": [], "filtro_busca": ""}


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


def _limpar_filtros():
    for chave, valor in PADROES_FILTRO.items():
        st.session_state[chave] = valor


def filtrar(df: pd.DataFrame) -> pd.DataFrame | None:
    """Desenha os filtros na barra lateral e devolve só os lançamentos que passam neles.

    Devolve None (e mostra um aviso) quando nenhum lançamento passa.
    """
    st.sidebar.header("🔎 Filtros")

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
    for chave, valor in PADROES_FILTRO.items():
        st.session_state.setdefault(chave, valor)

    periodo = st.sidebar.pills("Período", list(periodos), key="filtro_periodo") or "Tudo"
    if periodo == "Personalizado":
        st.session_state.setdefault("filtro_de", min_data)
        st.session_state.setdefault("filtro_ate", max_data)
        c_ini, c_fim = st.sidebar.columns(2)
        data_inicio = c_ini.date_input("De", format="DD/MM/YYYY", key="filtro_de")
        data_fim = c_fim.date_input("Até", format="DD/MM/YYYY", key="filtro_ate")
        if data_inicio > data_fim:
            data_inicio, data_fim = data_fim, data_inicio
    else:
        data_inicio, data_fim = periodos[periodo]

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
    st.sidebar.button("Limpar filtros", on_click=_limpar_filtros)

    mask = (df["Data"].dt.date >= data_inicio) & (df["Data"].dt.date <= data_fim)
    if tipo_filtro != "Todos":
        mask &= df["Tipo"] == ("receita" if tipo_filtro == "Receitas" else "despesa")
    if categorias_filtro:
        mask &= df["Categoria"].isin(categorias_filtro)
    if busca.strip():
        mask &= df["Descrição"].map(sem_acento).str.contains(sem_acento(busca.strip()), regex=False)
    df_filtrado = df.loc[mask].copy()

    resumo = [f"**{periodo}** ({data_inicio:%d/%m/%Y} a {data_fim:%d/%m/%Y})"]
    if tipo_filtro != "Todos":
        resumo.append(f"só {tipo_filtro.lower()}")
    if categorias_filtro:
        resumo.append(", ".join(categorias_filtro))
    if busca.strip():
        resumo.append(f"descrição com \"{busca.strip()}\"")
    st.caption("Mostrando: " + " · ".join(resumo) + f" · {len(df_filtrado)} lançamento(s)")

    if df_filtrado.empty:
        st.info("Nenhum lançamento com esses filtros. Tente outro período ou clique em \"Limpar filtros\" "
                "na barra lateral.")
        return None
    return df_filtrado
