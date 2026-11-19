"""
Cria ou troca a senha que o celular pede para abrir o painel.

Rode no computador, dentro da pasta do projeto:
    .\\.venv\\Scripts\\python.exe definir_senha.py

A senha não é gravada em texto: só um hash dela, em .streamlit/secrets.toml.
Depois de trocar a senha, reinicie o painel para valer.
"""
import os
import secrets
from getpass import getpass

from acesso import gerar_hash

PASTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".streamlit")
ARQUIVO = os.path.join(PASTA, "secrets.toml")

senha = getpass("Nova senha do celular (não aparece enquanto digita): ")
if len(senha) < 8:
    raise SystemExit("Use pelo menos 8 caracteres.")
if getpass("Repita a senha: ") != senha:
    raise SystemExit("As senhas não conferem. Nada foi alterado.")

salt = secrets.token_bytes(16)
os.makedirs(PASTA, exist_ok=True)

# Mantém outras configurações que já existam no arquivo
linhas = []
if os.path.exists(ARQUIVO):
    with open(ARQUIVO, encoding="utf-8") as f:
        linhas = [l for l in f if not l.startswith(("senha_hash", "senha_salt"))]

linhas += [f'senha_salt = "{salt.hex()}"\n', f'senha_hash = "{gerar_hash(senha, salt)}"\n']
with open(ARQUIVO, "w", encoding="utf-8") as f:
    f.writelines(linhas)

print("✅ Senha salva. Reinicie o painel para usar a senha nova.")
