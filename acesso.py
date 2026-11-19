"""
Controle de acesso do painel.

- Quem abre pelo próprio computador (localhost) entra direto no MODO ADMINISTRAÇÃO.
- Quem chega pelo Tailscale (de qualquer lugar) ou pelo Wi-Fi de casa precisa da
  senha e entra no MODO USUÁRIO.
- Qualquer outro endereço é recusado.

A senha não fica guardada em texto: só um "hash" dela, em .streamlit/secrets.toml.
Para criar ou trocar a senha, rode no computador:  python definir_senha.py
"""
import hashlib
import hmac
import ipaddress
import time

import streamlit as st

# Endereços que o Tailscale dá aos seus aparelhos
REDES_TAILSCALE = [ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48")]

# Rede de casa (endereços que o roteador dá aos aparelhos do Wi-Fi). Também pede senha.
# Para voltar a aceitar só o Tailscale, mude para False.
LIBERAR_WIFI_CASA = True
REDES_CASA = [ipaddress.ip_network("192.168.0.0/16"), ipaddress.ip_network("10.0.0.0/8"),
              ipaddress.ip_network("172.16.0.0/12")]

MAX_TENTATIVAS = 5
BLOQUEIO_SEGUNDOS = 5 * 60
ITERACOES = 200_000


def gerar_hash(senha: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES).hex()


def _ip_permitido(ip: str) -> bool:
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    redes = REDES_TAILSCALE + (REDES_CASA if LIBERAR_WIFI_CASA else [])
    return any(endereco in rede for rede in redes)


@st.cache_resource
def _tentativas() -> dict:
    """Erros de senha por endereço, compartilhado entre todas as conexões."""
    return {}


def _senha_correta(senha: str) -> bool:
    try:
        salt = bytes.fromhex(st.secrets["senha_salt"])
        esperado = st.secrets["senha_hash"]
    except (KeyError, FileNotFoundError):
        return False
    return hmac.compare_digest(gerar_hash(senha, salt), esperado)


def _senha_configurada() -> bool:
    try:
        return "senha_hash" in st.secrets and "senha_salt" in st.secrets
    except FileNotFoundError:
        return False


def verificar_acesso() -> bool:
    """Devolve True no modo administração e False no modo usuário.

    Se a pessoa não tiver acesso (ou ainda não digitou a senha), mostra a tela
    adequada e interrompe o painel aqui mesmo.
    """
    ip = st.context.ip_address  # None quando é o próprio computador (localhost)
    if ip is None:
        return True

    if not _ip_permitido(ip):
        st.error("Acesso não permitido a partir deste endereço.", icon=":material/lock:")
        st.markdown(
            "- **Neste computador**, abra: [http://localhost:8501](http://localhost:8501)\n"
            "- **No celular, em casa**, conecte no mesmo Wi-Fi do computador.\n"
            "- **No celular, fora de casa**, ligue o Tailscale e use o endereço do computador que "
            "começa com `100.` (veja o arquivo `COMO_USAR_NO_CELULAR.md`)."
        )
        st.stop()

    if st.session_state.get("autenticado"):
        return False

    st.title("🔒 Painel Financeiro")

    if not _senha_configurada():
        st.warning("A senha do celular ainda não foi criada. No computador, na pasta do projeto, rode o "
                   "comando abaixo e depois reinicie o painel.", icon=":material/key:")
        st.code(r".\.venv\Scripts\python.exe definir_senha.py", language="powershell")
        st.stop()

    tentativas = _tentativas()
    erros, bloqueado_ate = tentativas.get(ip, (0, 0.0))
    if time.time() < bloqueado_ate:
        minutos = int((bloqueado_ate - time.time()) // 60) + 1
        st.error(f"Muitas tentativas erradas. Tente de novo em {minutos} minuto(s).")
        st.stop()

    with st.form("login"):
        senha = st.text_input("Senha", type="password")
        entrar = st.form_submit_button("Entrar", type="primary", width="stretch")

    if entrar:
        if _senha_correta(senha):
            tentativas.pop(ip, None)
            st.session_state["autenticado"] = True
            st.rerun()
        time.sleep(1)  # deixa tentativas em sequência mais lentas
        erros += 1
        if erros >= MAX_TENTATIVAS:
            tentativas[ip] = (0, time.time() + BLOQUEIO_SEGUNDOS)
            st.error("Muitas tentativas erradas. Acesso bloqueado por 5 minutos.")
        else:
            tentativas[ip] = (erros, 0.0)
            st.error(f"Senha incorreta. Restam {MAX_TENTATIVAS - erros} tentativa(s).")
    st.stop()


def endereco_na_rede_de_casa() -> str | None:
    """IP deste computador no Wi-Fi de casa (ex.: 192.168.0.137), para abrir o painel no celular.

    O 'connect' de UDP não envia nada pela rede: só pergunta ao Windows qual placa de rede ele usaria.
    """
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        return None
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ip if any(endereco in rede for rede in REDES_CASA) else None


def sair():
    st.session_state.pop("autenticado", None)
