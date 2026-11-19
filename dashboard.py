"""
Painel Financeiro: porta de entrada.

Rodar:  .\\.venv\\Scripts\\streamlit.exe run dashboard.py

Este arquivo só verifica o acesso, faz o backup do dia e monta o menu.
O conteúdo de cada página fica na pasta "paginas/"; o que elas compartilham, em comum.py.
"""
import streamlit as st

import comum
from acesso import sair, verificar_acesso
from db import fazer_backup

st.set_page_config(page_title="Painel Financeiro", page_icon="📊", layout="wide")

# --- ACESSO ---
# Computador = administração (tudo). Celular pelo Tailscale = usuário (com senha):
# vê o painel e lança gastos; importar, editar, excluir e configurações ficam só no computador.
MODO_ADMIN = verificar_acesso()
st.session_state["modo_admin"] = MODO_ADMIN
comum.manter_estado()

# Uma cópia de segurança do banco por dia (pasta "backups")
try:
    fazer_backup()
except OSError as erro:
    st.toast(f"Não foi possível fazer o backup de hoje: {erro}", icon="⚠️")

# No celular os valores começam ocultos; no computador, visíveis
st.session_state.setdefault("ocultar_valores", not MODO_ADMIN)

# --- MENU ---
paginas = [
    st.Page("paginas/painel.py", title="Painel", icon="📊", default=True),
    st.Page("paginas/lancamentos.py", title="Lançamentos", icon="📋"),
]
if MODO_ADMIN:
    paginas += [
        st.Page("paginas/importar.py", title="Importar extrato", icon="📄"),
        st.Page("paginas/configuracoes.py", title="Orçamento e regras", icon="⚙️"),
    ]
pagina = st.navigation(paginas, position="top")

col_titulo, col_ocultar = st.columns([4, 1], vertical_alignment="center")
col_titulo.title(f"{pagina.icon} {pagina.title}")
col_ocultar.toggle("🙈 Ocultar valores", key="ocultar_valores")

if "extrato_msg" in st.session_state:
    st.success(st.session_state.pop("extrato_msg"))

if not MODO_ADMIN:
    st.sidebar.button("🚪 Sair", on_click=sair)

pagina.run()
