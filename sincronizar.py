"""
Lançamentos feitos no celular com o computador desligado.

Como funciona:
1. No celular, você preenche um Formulário Google (funciona sempre, mesmo com o computador desligado).
2. As respostas caem numa planilha Google, publicada como CSV (um link que só você conhece).
3. Quando o painel abre no computador, ele lê esse CSV e cria os lançamentos que ainda não trouxe.

O link fica salvo só neste computador, em .streamlit/formulario.json (fora do Git).
Passo a passo para criar o formulário: veja COMO_LANCAR_COM_O_PC_DESLIGADO.md
"""
import csv
import hashlib
import io
import json
import os
import threading
import urllib.request
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from db import RespostaImportada, Session
from extrato import (
    CATEGORIAS, _achar_coluna, _normalizar, aplicar_regras, categorizar, ler_hora, parse_data, parse_valor,
    salvar_transacoes,
)

ARQUIVO_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".streamlit", "formulario.json")
PREFIXO_VALIDO = "https://docs.google.com/spreadsheets/"
# Uma sincronização por vez (o painel pode estar aberto no computador e no celular ao mesmo tempo)
_TRAVA = threading.Lock()


# ---------- Configuração (link do CSV) ----------

def link_csv() -> str | None:
    try:
        with open(ARQUIVO_CONFIG, encoding="utf-8") as f:
            return json.load(f).get("csv_url") or None
    except (OSError, ValueError):
        return None


def normalizar_link(url: str) -> str:
    """Aceita o link de "Publicar na Web" em qualquer formato (página da web ou CSV) e devolve o do CSV.

    Ex.: .../pubhtml            -> .../pub?output=csv
         .../pub?gid=1&single=true&output=html -> .../pub?gid=1&single=true&output=csv
    """
    url = url.strip()
    partes = urlsplit(url)
    if not url.startswith(PREFIXO_VALIDO):
        raise ValueError("Esse não é um link do Google Planilhas. Use o link que aparece em "
                         "Arquivo → Compartilhar → Publicar na Web.")
    if "/d/e/" not in partes.path:
        raise ValueError("Esse é o link de edição da planilha, que só abre com login. Use o link que aparece "
                         "em Arquivo → Compartilhar → Publicar na Web (ele contém /d/e/).")
    caminho = partes.path
    if caminho.endswith("/pubhtml"):
        caminho = caminho[: -len("html")]
    if not caminho.endswith("/pub"):
        raise ValueError("Não reconheci esse link. Use o link que aparece em "
                         "Arquivo → Compartilhar → Publicar na Web.")
    parametros = [(k, v) for k, v in parse_qsl(partes.query) if k != "output"] + [("output", "csv")]
    return urlunsplit((partes.scheme, partes.netloc, caminho, urlencode(parametros), ""))


def salvar_link_csv(url: str | None):
    if not url:
        if os.path.exists(ARQUIVO_CONFIG):
            os.remove(ARQUIVO_CONFIG)
        return
    url = normalizar_link(url)
    os.makedirs(os.path.dirname(ARQUIVO_CONFIG), exist_ok=True)
    with open(ARQUIVO_CONFIG, "w", encoding="utf-8") as f:
        json.dump({"csv_url": url}, f)


# ---------- Leitura das respostas ----------

def baixar_csv(url: str, timeout: int = 10) -> str:
    requisicao = urllib.request.Request(url, headers={"User-Agent": "painel-financeiro"})
    with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
        return resposta.read().decode("utf-8-sig", errors="replace")


def _categoria_valida(texto: str, tipo: str) -> str | None:
    """Aceita a categoria escrita no formulário, ignorando maiúsculas e acentos."""
    alvo = _normalizar(texto.strip())
    for c in CATEGORIAS:
        if _normalizar(c) == alvo:
            return c
    return None


def ler_respostas(texto_csv: str) -> tuple[list[dict], list[str]]:
    """Transforma o CSV das respostas em lançamentos. Devolve (lançamentos, avisos)."""
    linhas = [l for l in csv.reader(io.StringIO(texto_csv)) if any(c.strip() for c in l)]
    if not linhas:
        return [], []
    cabecalho = linhas[0]
    col_hora = _achar_coluna(cabecalho, ["carimbo", "timestamp", "data/hora"])
    col_desc = _achar_coluna(cabecalho, ["descri", "o que", "gasto com"])
    col_valor = _achar_coluna(cabecalho, ["valor", "quanto"])
    col_tipo = _achar_coluna(cabecalho, ["tipo", "entrou ou saiu"])
    col_cat = _achar_coluna(cabecalho, ["categoria"])
    # "Data" do gasto (opcional); não confundir com o carimbo de data/hora
    col_data = next((i for i, n in enumerate(cabecalho)
                     if "data" in _normalizar(n) and i != col_hora), None)

    if col_desc is None or col_valor is None:
        return [], ["A planilha precisa ter as colunas \"Descrição\" e \"Valor\". Confira os títulos das perguntas."]

    lancamentos, avisos = [], []
    for n, linha in enumerate(linhas[1:], start=2):
        def campo(i):
            return linha[i].strip() if i is not None and i < len(linha) else ""

        descricao, valor_txt = campo(col_desc), campo(col_valor)
        if not descricao and not valor_txt:
            continue
        try:
            valor = abs(parse_valor(valor_txt))
        except ValueError:
            avisos.append(f"Linha {n} da planilha ignorada: valor \"{valor_txt}\" não entendido.")
            continue
        if not descricao or valor <= 0:
            avisos.append(f"Linha {n} da planilha ignorada: falta a descrição ou o valor.")
            continue

        # Data do gasto: a informada; senão, o dia em que a resposta foi enviada
        data_envio = parse_data(campo(col_hora))
        data = parse_data(campo(col_data)) if campo(col_data) else None
        if data is None:
            data = data_envio or datetime.now().date()
        # Horário: o do envio, mas só se o gasto foi no mesmo dia do envio
        # (se você anotou depois um gasto de outro dia, a hora real não é conhecida)
        hora = ler_hora(campo(col_hora)) if data_envio == data else None

        tipo = "receita" if _normalizar(campo(col_tipo)).startswith("receita") else "despesa"
        categoria = _categoria_valida(campo(col_cat), tipo) if campo(col_cat) else None

        chave = hashlib.sha1(f"{campo(col_hora)}|{descricao}|{valor_txt}".encode("utf-8")).hexdigest()
        lancamentos.append({
            "chave": chave, "data": data.isoformat(), "hora": hora, "descricao": descricao, "valor": round(valor, 2),
            "tipo": tipo, "categoria": categoria or categorizar(descricao, tipo),
            "_categoria_informada": categoria is not None, "_tipo_explicito": True,
        })
    return lancamentos, avisos


# ---------- Sincronização ----------

def sincronizar(url: str | None = None) -> dict:
    """Busca as respostas novas e grava como lançamentos.

    Devolve {"novos": int, "avisos": [...], "erro": str|None}.
    """
    url = url or link_csv()
    if not url:
        return {"novos": 0, "avisos": [], "erro": "Nenhum formulário configurado."}
    try:
        texto = baixar_csv(url)
    except Exception as erro:  # sem internet, link errado, planilha despublicada...
        return {"novos": 0, "avisos": [], "erro": f"Não foi possível ler a planilha ({erro})."}

    lancamentos, avisos = ler_respostas(texto)
    with _TRAVA:
        return _gravar_novos(lancamentos, avisos)


def _gravar_novos(lancamentos: list[dict], avisos: list[str]) -> dict:
    session = Session()
    ja_importadas = {c for (c,) in session.query(RespostaImportada.chave).all()}
    novos = [l for l in lancamentos if l["chave"] not in ja_importadas]
    if not novos:
        session.close()
        return {"novos": 0, "avisos": avisos, "erro": None}

    # Categoria não escolhida no formulário: usa as regras aprendidas
    sem_categoria = [l for l in novos if not l["_categoria_informada"]]
    aplicar_regras(sem_categoria)
    registros = [{k: l[k] for k in ("data", "hora", "descricao", "categoria", "valor", "tipo")} for l in novos]
    salvar_transacoes(registros)

    session.add_all([RespostaImportada(chave=l["chave"]) for l in novos])
    session.commit()
    session.close()
    return {"novos": len(novos), "avisos": avisos, "erro": None}
