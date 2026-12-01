"""
Painel Financeiro: porta de entrada.

Rodar:  .\\.venv\\Scripts\\streamlit.exe run dashboard.py

Este arquivo só verifica o acesso, faz o backup do dia e monta o menu.
O conteúdo de cada página fica na pasta "paginas/"; o que elas compartilham, em comum.py.
"""
import os
import time

import streamlit as st

# --- CÓDIGO ATUALIZADO? ---
# O Streamlit relê as páginas a cada clique, mas guarda na memória os módulos (db, extrato, comum...)
# do jeito que estavam quando o painel foi aberto. Se eles mudarem com o painel aberto, as páginas
# novas procuram coisas que a versão antiga não tem e dá erro. Aqui o painel percebe isso e pede
# para reiniciar, em vez de mostrar um erro confuso.
_PASTA = os.path.dirname(os.path.abspath(__file__))
_MODULOS = ["acesso.py", "comum.py", "contas.py", "db.py", "extrato.py", "metas.py", "sincronizar.py"]


@st.cache_resource
def _momento_em_que_o_painel_abriu() -> float:
    return time.time()


_abriu_em = _momento_em_que_o_painel_abriu()
_mudados = [m for m in _MODULOS
            if os.path.exists(os.path.join(_PASTA, m)) and os.path.getmtime(os.path.join(_PASTA, m)) > _abriu_em]
if _mudados:
    st.warning("O sistema foi atualizado enquanto o painel estava aberto. Para usar a versão nova, "
               "**feche e abra o painel de novo**:", icon=":material/system_update:")
    st.markdown("- Se abriu pelo **Abrir painel.bat**: feche a janela preta e dê dois cliques nele de novo.\n"
                "- Se abriu pelo terminal: aperte **Ctrl + C** e rode de novo o comando abaixo.")
    st.code(r".\.venv\Scripts\streamlit.exe run dashboard.py", language="powershell")
    st.caption("Arquivos alterados: " + ", ".join(_mudados))
    st.stop()

import acesso
import comum
import sincronizar
from acesso import sair, verificar_acesso
from db import copiar_para_nuvem, fazer_backup

# Caminhos a partir da pasta do projeto (funciona mesmo rodando de outra pasta)
ASSETS = os.path.join(os.path.dirname(os.path.abspath(comum.__file__)), "assets")

st.set_page_config(page_title="Finanças", page_icon=os.path.join(ASSETS, "icone.svg"), layout="wide")

# Acabamento: menos espaço vazio no topo (sem ficar atrás da barra de 60 px do Streamlit),
# largura confortável em telas grandes e cartões compactos no celular (sem o minigráfico).
# Cartões (comum.cartao e st.metric): fundo próprio, cantos mais redondos e sombra suave.
st.session_state["_n_cartoes"] = 0  # numeração dos cartões desta execução (veja comum.cartao)
if comum.escuro():
    _fundo_cartao, _borda_cartao, _sombra = "#18211E", "rgba(255,255,255,.06)", "0 1px 2px rgba(0,0,0,.4)"
else:
    _fundo_cartao, _borda_cartao, _sombra = "#FFFFFF", "rgba(15,61,51,.08)", \
        "0 1px 2px rgba(15,61,51,.06), 0 4px 14px rgba(15,61,51,.06)"
st.html(f"""<style>
[class*="st-key-cartao"], [data-testid="stMetric"] {{
  background: {_fundo_cartao}; border: 1px solid {_borda_cartao} !important;
  border-radius: 16px !important; box-shadow: {_sombra};
}}
[class*="st-key-cartao"] {{ padding: 1.1rem 1.2rem !important; }}
</style>""")
st.html("""<style>
[data-testid="stMainBlockContainer"] { padding-top: 4.5rem; padding-bottom: 3rem; max-width: 1180px; }
/* Valor dos cartões diminui um pouco em telas médias, para "R$ 48.070,00" não virar "R$ 48.070,..." */
[data-testid="stMetricValue"] { font-size: clamp(1.5rem, 2.3vw, 2.25rem); }
@media (max-width: 640px) {
  [data-testid="stMainBlockContainer"] { padding-top: 4.25rem; }
  [data-testid="stMetricChart"] { display: none !important; }
}
</style>""")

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
# ...e uma cópia dele na pasta do OneDrive (veja db.copiar_para_nuvem)
try:
    copiar_para_nuvem()
except OSError as erro:
    st.toast(f"Não foi possível copiar o backup para o OneDrive: {erro}", icon="⚠️")

# No celular os valores começam ocultos; no computador, visíveis
st.session_state.setdefault("ocultar_valores", not MODO_ADMIN)


# Lançamentos feitos no formulário do celular enquanto o computador estava desligado.
# Busca no máximo a cada 5 minutos (para todas as telas abertas juntas).
# Com DB_PATH (banco de teste ou de demonstração) fica desligada: as respostas de verdade do
# formulário nunca devem cair num banco de mentira (nem aparecer em prints).
@st.cache_data(ttl=300, show_spinner=False)
def _sincronizar_formulario() -> dict | None:
    if os.getenv("DB_PATH") or not sincronizar.link_csv():
        return None
    resultado = sincronizar.sincronizar()
    resultado["quando"] = time.time()
    return resultado


_resultado_sync = _sincronizar_formulario()
if _resultado_sync and _resultado_sync["novos"]:
    # Avisa uma vez por tela, não a cada clique
    if st.session_state.get("_sync_avisado") != _resultado_sync["quando"]:
        st.session_state["_sync_avisado"] = _resultado_sync["quando"]
        st.toast(f"{_resultado_sync['novos']} lançamento(s) do formulário do celular adicionado(s).",
                 icon=":material/phone_iphone:")

# --- MENU ---
st.logo(os.path.join(ASSETS, "logo.svg"), icon_image=os.path.join(ASSETS, "icone.svg"), size="large")
paginas = [
    st.Page("paginas/painel.py", title="Painel", icon=":material/dashboard:", default=True),
    st.Page("paginas/lancamentos.py", title="Lançamentos", icon=":material/receipt_long:"),
    st.Page("paginas/contas_fixas.py", title="Contas fixas", icon=":material/event_repeat:"),
    st.Page("paginas/metas.py", title="Metas", icon=":material/flag:"),
    st.Page("paginas/historico.py", title="Histórico", icon=":material/history:"),
]
if MODO_ADMIN:
    paginas += [
        st.Page("paginas/importar.py", title="Importar extrato", icon=":material/upload_file:"),
        st.Page("paginas/configuracoes.py", title="Orçamento e regras", icon=":material/tune:"),
    ]
pagina = st.navigation(paginas, position="top")

# --- CABEÇALHO --- (o título é escrito por cada página, em comum.titulo)
col_titulo, col_ocultar = st.columns([4, 1], vertical_alignment="center")
comum.AREA_TITULO = col_titulo.container()
col_ocultar.toggle("Ocultar valores", key="ocultar_valores", help="Troca todos os valores por R$ ••••")

if "extrato_msg" in st.session_state:
    st.success(st.session_state.pop("extrato_msg"), icon=":material/check_circle:")

if not MODO_ADMIN:
    st.sidebar.button("Sair", icon=":material/logout:", on_click=sair)
elif acesso.em_casa() and (ip_casa := acesso.endereco_na_rede_de_casa()):
    # O celular precisa deste endereço (o terminal só mostra o do próprio computador)
    st.sidebar.caption(f":material/smartphone: No celular, no Wi-Fi de casa: **http://{ip_casa}:8501**")
else:
    st.sidebar.caption(":material/lock: Fora do Wi-Fi de casa: o celular só entra pelo Tailscale. "
                       "Ajuste em **Orçamento e regras**.")

pagina.run()
