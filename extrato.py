"""
Leitura de extratos e faturas sem IA.

Formatos aceitos:
- Texto colado: uma transação por linha, com data no começo e valor no fim.
    15/10 iFood *Restaurante R$ 58,90
    17/10/2026 PIX Recebido Cliente 1.500,00 C
- CSV exportado pelo banco (precisa ter colunas de data, descrição e valor).
- OFX (formato de extrato que quase todo banco exporta).

A categoria e o tipo (receita/despesa) vêm, nesta ordem:
1. das regras aprendidas com as suas correções (tabela regras_categoria);
2. das palavras-chave de REGRAS_CATEGORIA;
3. senão, "Outros".
O dashboard mostra tudo numa tabela para você corrigir antes de salvar,
e cada lançamento salvo vira (ou reforça) uma regra aprendida.
"""
import csv
import io
import re
import unicodedata
from datetime import date, datetime, time, timedelta

from db import Session, Transacao, RegraCategoria

CATEGORIAS_DESPESA = ["Alimentação", "Moradia", "Transporte", "Lazer", "Saúde", "Assinaturas", "Dívidas", "Outros"]
CATEGORIAS_RECEITA = ["Salário", "Renda extra", "Rendimentos", "Reembolso", "Outras receitas"]
CATEGORIAS = CATEGORIAS_DESPESA + CATEGORIAS_RECEITA
CATEGORIA_PADRAO = {"despesa": "Outros", "receita": "Outras receitas"}

# Palavras-chave por categoria (sem acento e em minúsculas). A primeira categoria que bater vence,
# então a ordem importa. Para ensinar o sistema, é só acrescentar palavras aqui.
REGRAS_RECEITA = {
    "Salário": ["salario", "folha de pagamento", "adiantamento salarial", "decimo terceiro", "ferias"],
    "Rendimentos": ["rendimento", "rend pago", "dividendo", "jcp", "juros sobre capital", "resgate"],
    "Reembolso": ["estorno", "reembolso", "cashback", "devolucao"],
    "Renda extra": ["freela", "freelance", "comissao"],
}

REGRAS_CATEGORIA = {
    "Assinaturas": ["netflix", "spotify", "amazon prime", "prime video", "disney", "hbo", "youtube premium",
                    "apple.com", "icloud", "google one", "globoplay", "deezer", "paramount", "crunchyroll"],
    "Alimentação": ["ifood", "rappi", "restaurante", "supermercado", "mercado", "carrefour", "assai", "atacad",
                    "pao de acucar", "padaria", "lanchonete", "lanches", "pizza", "burger", "mcdonald", "acougue",
                    "hortifruti", "sacolao", "cafe", "doceria"],
    "Transporte": ["uber", "99app", "99 pop", "99 tecnologia", "posto", "combust", "shell", "ipiranga", "petrobras",
                   "estacionamento", "estapar", "pedagio", "sem parar", "conectcar", "metro", "onibus", "bilhete unico"],
    "Moradia": ["aluguel", "condominio", "enel", "cpfl", "light", "cemig", "copel", "sabesp", "energia",
                "conta de luz", "conta de agua", "comgas", "vivo fibra", "claro net", "internet", "iptu"],
    "Saúde": ["farmacia", "drogaria", "droga raia", "drogasil", "pague menos", "hospital", "clinica",
              "laboratorio", "unimed", "amil", "hapvida", "dentista", "odonto"],
    "Lazer": ["cinema", "ingresso", "sympla", "steam", "playstation", "xbox", "hotel", "airbnb", "booking",
              "viagem", "show", "teatro"],
    "Dívidas": ["emprestimo", "financiamento", "juros", "iof", "parcelamento", "pagamento de fatura"],
}

# Palavras que indicam dinheiro entrando
PALAVRAS_RECEITA = ["recebid", "salario", "pagamento de salario", "credito em conta", "deposito", "estorno",
                    "rendimento", "reembolso", "cashback", "ted receb", "doc receb", "pix receb"]

# Linhas de saldo não são transações
PALAVRAS_IGNORAR = ["saldo anterior", "saldo do dia", "saldo final", "saldo disponivel", "saldo em", "total"]


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


def categorizar(descricao: str, tipo: str = "despesa") -> str:
    desc = _normalizar(descricao)
    regras = REGRAS_RECEITA if tipo == "receita" else REGRAS_CATEGORIA
    for categoria, palavras in regras.items():
        if any(re.search(r"\b" + re.escape(p), desc) for p in palavras):
            return categoria
    return CATEGORIA_PADRAO.get(tipo, "Outros")


def _tipo_por_descricao(descricao: str) -> str:
    desc = _normalizar(descricao)
    return "receita" if any(p in desc for p in PALAVRAS_RECEITA) else "despesa"


def parse_valor(texto: str) -> float:
    """'R$ 1.500,00' -> 1500.0 | '-58,90' -> -58.9 | '1500.00' -> 1500.0"""
    t = texto.replace("R$", "").replace(" ", "").replace(" ", "")
    negativo = t.startswith("-") or t.endswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("-()+")
    if "," in t and "." in t:
        # o último separador é o decimal
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    elif t.count(".") >= 1 and len(t.rsplit(".", 1)[1]) == 3:
        t = t.replace(".", "")  # '1.500' = mil e quinhentos
    valor = float(t)
    return -valor if negativo else valor


PADRAO_DATA = re.compile(
    r"(?P<iso>\d{4}-\d{2}-\d{2})"
    r"|(?P<d>\d{1,2})[/.-](?P<m>\d{1,2})(?:[/.-](?P<a>\d{2,4}))?"
)


def parse_data(texto: str, ano_padrao: int | None = None) -> date | None:
    texto = texto.strip()
    m = PADRAO_DATA.match(texto)
    if not m:
        # formato do OFX: 20261015 ou 20261015120000[-3:BRT]
        if re.match(r"\d{8}", texto):
            return datetime.strptime(texto[:8], "%Y%m%d").date()
        return None
    try:
        if m.group("iso"):
            return datetime.strptime(m.group("iso"), "%Y-%m-%d").date()
        ano = m.group("a")
        if ano is None:
            ano = ano_padrao or date.today().year
        else:
            ano = int(ano)
            if ano < 100:
                ano += 2000
        return date(int(ano), int(m.group("m")), int(m.group("d")))
    except ValueError:
        return None


def _montar(data: date, descricao: str, valor: float, tipo: str | None = None) -> dict:
    descricao = re.sub(r"\s+", " ", descricao).strip(" -*|")
    # O tipo é "explícito" quando vem do próprio extrato (sinal do valor, C/D, OFX);
    # aí ele não é trocado pelas regras aprendidas.
    tipo_explicito = tipo is not None or valor < 0
    if tipo is None:
        tipo = "despesa" if valor < 0 else _tipo_por_descricao(descricao)
    categoria = categorizar(descricao, tipo)
    return {
        "data": data.isoformat(),
        "descricao": descricao,
        "categoria": categoria,
        "valor": round(abs(valor), 2),
        "tipo": tipo,
        "fonte": "palavra-chave" if categoria not in CATEGORIA_PADRAO.values() else "—",
        "_tipo_explicito": tipo_explicito,
    }


# ---------- Regras aprendidas ----------

def chave_descricao(descricao: str) -> str:
    """'UBER *TRIP 4821' e 'Uber Trip 1190' viram a mesma chave: 'uber trip'."""
    t = _normalizar(descricao)
    t = re.sub(r"\d+", " ", t)
    t = re.sub(r"[^a-z]+", " ", t)
    return t.strip()


def carregar_regras() -> dict[str, tuple[str, str | None]]:
    session = Session()
    regras = {r.padrao: (r.categoria, r.tipo) for r in session.query(RegraCategoria).all()}
    session.close()
    return regras


def buscar_regra(descricao: str, regras: dict) -> tuple[str, str | None] | None:
    """Procura primeiro a descrição exata; senão, a regra mais longa contida na descrição."""
    chave = chave_descricao(descricao)
    if not chave:
        return None
    if chave in regras:
        return regras[chave]
    candidatas = [p for p in regras if len(p) >= 4 and re.search(rf"\b{re.escape(p)}\b", chave)]
    if candidatas:
        return regras[max(candidatas, key=len)]
    return None


def aplicar_regras(transacoes: list[dict], regras: dict | None = None) -> list[dict]:
    if regras is None:
        regras = carregar_regras()
    for t in transacoes:
        tipo_explicito = t.pop("_tipo_explicito", False)
        regra = buscar_regra(t["descricao"], regras)
        if regra:
            categoria, tipo = regra
            t["categoria"] = categoria
            if tipo and not tipo_explicito:
                t["tipo"] = tipo
            t["fonte"] = "aprendido"
    return transacoes


def aprender_regras(transacoes: list[dict], session=None) -> int:
    """Grava (ou atualiza) uma regra para cada descrição confirmada por você."""
    propria = session is None
    if propria:
        session = Session()

    confirmadas = {}
    for t in transacoes:
        chave = chave_descricao(t["descricao"])
        if chave:
            confirmadas[chave] = (t["categoria"], t["tipo"])  # se repetir, vale a última

    existentes = {r.padrao: r for r in session.query(RegraCategoria)
                  .filter(RegraCategoria.padrao.in_(list(confirmadas))).all()}
    for chave, (categoria, tipo) in confirmadas.items():
        regra = existentes.get(chave)
        if regra:
            regra.categoria, regra.tipo = categoria, tipo
            regra.usos = (regra.usos or 0) + 1
        else:
            session.add(RegraCategoria(padrao=chave, categoria=categoria, tipo=tipo))

    session.commit()
    if propria:
        session.close()
    return len(confirmadas)


# Valor monetário: '1.500,00', '58,90', '-58.90', 'R$ 210,00', '1500.00'
PADRAO_VALOR = re.compile(
    r"(?<![\d.,])-?\s?(?:R\$\s?)?-?"
    r"(?:(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}|\d+\.\d{2}\b)"
    r"-?"
)


def ler_texto(texto: str) -> list[dict]:
    transacoes = []
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha:
            continue
        m_data = PADRAO_DATA.match(linha)
        if not m_data:
            continue
        data = parse_data(m_data.group(0))
        if data is None:
            continue
        resto = linha[m_data.end():]

        valores = list(PADRAO_VALOR.finditer(resto))
        if not valores:
            continue
        m_valor = valores[-1]  # o valor da transação costuma ser o último número da linha
        valor = parse_valor(m_valor.group(0))

        # Marcadores de crédito/débito depois do valor: '1.500,00 C' ou '58,90 D'
        depois = resto[m_valor.end():].strip().upper()
        tipo = None
        if depois.startswith("C"):
            tipo = "receita"
        elif depois.startswith("D"):
            tipo = "despesa"

        descricao = resto[:m_valor.start()]
        if not descricao.strip() or any(p in _normalizar(descricao) for p in PALAVRAS_IGNORAR):
            continue
        transacoes.append(_montar(data, descricao, valor, tipo))
    return transacoes


def _decodificar(arquivo_bytes: bytes) -> str:
    for codificacao in ("utf-8-sig", "cp1252"):
        try:
            return arquivo_bytes.decode(codificacao)
        except UnicodeDecodeError:
            continue
    return arquivo_bytes.decode("latin-1")


def _achar_coluna(cabecalho: list[str], opcoes: list[str]) -> int | None:
    for i, nome in enumerate(cabecalho):
        if any(o in _normalizar(nome) for o in opcoes):
            return i
    return None


def ler_csv(texto: str) -> list[dict]:
    try:
        dialeto = csv.Sniffer().sniff(texto[:2000], delimiters=";,\t")
    except csv.Error:
        dialeto = csv.excel
    linhas = [l for l in csv.reader(io.StringIO(texto), dialeto) if any(c.strip() for c in l)]
    if not linhas:
        return []

    cabecalho = linhas[0]
    col_data = _achar_coluna(cabecalho, ["data", "date"])
    col_desc = _achar_coluna(cabecalho, ["descri", "historico", "lancamento", "estabelecimento", "titulo",
                                         "title", "memo", "detalhe"])
    col_valor = _achar_coluna(cabecalho, ["valor", "amount", "quantia", "montante"])

    if None in (col_data, col_desc, col_valor):
        # Sem cabeçalho reconhecível: trata cada linha como texto
        return ler_texto("\n".join(" ".join(l) for l in linhas))

    transacoes = []
    for linha in linhas[1:]:
        try:
            data = parse_data(linha[col_data])
            valor = parse_valor(linha[col_valor])
        except (IndexError, ValueError):
            continue
        descricao = linha[col_desc]
        if data is None or not descricao.strip() or any(p in _normalizar(descricao) for p in PALAVRAS_IGNORAR):
            continue
        transacoes.append(_montar(data, descricao, valor))
    return transacoes


def ler_ofx(texto: str) -> list[dict]:
    def campo(bloco: str, nome: str) -> str | None:
        m = re.search(rf"<{nome}>([^<\r\n]*)", bloco, re.IGNORECASE)
        return m.group(1).strip() if m else None

    transacoes = []
    for bloco in re.findall(r"<STMTTRN>(.*?)(?:</STMTTRN>|(?=<STMTTRN>)|</BANKTRANLIST>)", texto,
                            re.IGNORECASE | re.DOTALL):
        data_txt, valor_txt = campo(bloco, "DTPOSTED"), campo(bloco, "TRNAMT")
        descricao = campo(bloco, "MEMO") or campo(bloco, "NAME") or ""
        if not data_txt or not valor_txt or not descricao:
            continue
        data = parse_data(data_txt)
        if data is None:
            continue
        valor = parse_valor(valor_txt)
        # No OFX o sinal é confiável: negativo sai, positivo entra
        transacoes.append(_montar(data, descricao, valor, "despesa" if valor < 0 else "receita"))
    return transacoes


def extrair_transacoes(texto_extrato: str | None = None,
                       arquivo_bytes: bytes | None = None,
                       nome_arquivo: str | None = None) -> list[dict]:
    """Lê o extrato (texto colado ou arquivo TXT/CSV/OFX) e devolve a lista de transações, sem gravar nada."""
    if arquivo_bytes is not None:
        texto = _decodificar(arquivo_bytes)
        nome = (nome_arquivo or "").lower()
        if nome.endswith(".ofx") or "<OFX>" in texto.upper():
            transacoes = ler_ofx(texto)
        elif nome.endswith(".csv"):
            transacoes = ler_csv(texto)
        else:
            transacoes = ler_texto(texto)
    elif texto_extrato and texto_extrato.strip():
        transacoes = ler_texto(texto_extrato)
    else:
        raise ValueError("Nenhum extrato informado.")
    return marcar_duplicados(aplicar_regras(transacoes))


def _assinatura(data, descricao: str, valor: float, tipo: str) -> tuple:
    if isinstance(data, str):
        data = datetime.strptime(data, "%Y-%m-%d").date()
    elif isinstance(data, datetime):
        data = data.date()
    return (data, chave_descricao(descricao), round(float(valor), 2), tipo)


DIAS_DE_TOLERANCIA = 2  # para "possível repetido": o banco às vezes registra a compra 1-2 dias depois


def marcar_duplicados(transacoes: list[dict]) -> list[dict]:
    """Marca com duplicado=True o que já existe no banco (mesma data, descrição, valor e tipo).

    Compras iguais no mesmo dia (dois cafés de R$ 5) não são confundidas: se o banco tem
    1 lançamento igual e o extrato tem 2, só 1 é marcado.
    """
    if not transacoes:
        return transacoes
    datas = [_assinatura(t["data"], t["descricao"], t["valor"], t["tipo"])[0] for t in transacoes]
    # Busca uns dias a mais para os lados, por causa dos "possíveis repetidos" (data próxima)
    inicio = datetime.combine(min(datas) - timedelta(days=DIAS_DE_TOLERANCIA), datetime.min.time())
    fim = datetime.combine(max(datas) + timedelta(days=DIAS_DE_TOLERANCIA), datetime.max.time())

    session = Session()
    existentes = session.query(Transacao).filter(Transacao.data >= inicio, Transacao.data <= fim).all()
    session.close()

    contagem: dict[tuple, int] = {}
    for e in existentes:
        chave = _assinatura(e.data, e.descricao or "", e.valor or 0, e.tipo)
        contagem[chave] = contagem.get(chave, 0) + 1

    # 1) Repetido exato: mesma data, descrição, valor e tipo
    for t in transacoes:
        chave = _assinatura(t["data"], t["descricao"], t["valor"], t["tipo"])
        t["possivel_repetido"] = False
        if contagem.get(chave, 0) > 0:
            t["duplicado"] = True
            contagem[chave] -= 1
        else:
            t["duplicado"] = False

    # 2) Possível repetido: mesmo valor e tipo, data até DIAS_DE_TOLERANCIA de distância, mas
    #    descrição diferente. Caso típico: "mercado" lançado no celular e "SUPERMERCADO ASSAI" no extrato.
    #    Cada lançamento do banco só "explica" um do extrato.
    sobras = []
    for (data, _desc, valor, tipo), qtd in contagem.items():
        sobras += [(data, valor, tipo)] * qtd
    for t in transacoes:
        if t["duplicado"]:
            continue
        data_t, _, valor_t, tipo_t = _assinatura(t["data"], t["descricao"], t["valor"], t["tipo"])
        for i, (data_e, valor_e, tipo_e) in enumerate(sobras):
            if valor_e == valor_t and tipo_e == tipo_t and abs((data_e - data_t).days) <= DIAS_DE_TOLERANCIA:
                t["possivel_repetido"] = True
                sobras.pop(i)
                break
    return transacoes


SEM_HORARIO = time(0, 0)  # lançamentos sem horário conhecido ficam à meia-noite (mostrados como "—")


def ler_hora(valor) -> time | None:
    """time, datetime ou texto 'HH:MM[:SS]' -> time. Qualquer outra coisa -> None (sem horário)."""
    if isinstance(valor, datetime):
        return valor.time().replace(microsecond=0)
    if isinstance(valor, time):
        return valor.replace(microsecond=0)
    if isinstance(valor, str):
        m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", valor)
        if m:
            h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
            if h < 24 and mi < 60 and s < 60:
                return time(h, mi, s)
    return None


def tem_horario(momento) -> bool:
    """False para lançamentos sem horário conhecido (guardados como 00:00:00)."""
    return momento is not None and momento.time() != SEM_HORARIO


def salvar_transacoes(transacoes: list[dict], aprender: bool = True) -> int:
    """Grava no banco uma lista de transações (dicts com data, descricao, categoria, valor, tipo).

    Cada item pode ter "hora" (datetime.time ou "HH:MM[:SS]") quando o horário real é conhecido.
    Sem hora, o lançamento fica "sem horário" (guardado como 00:00, mostrado como "—") —
    é o caso do extrato do banco, que quase nunca informa a hora.
    Com aprender=True, cada lançamento salvo também vira uma regra aprendida.
    """
    session = Session()
    novas_transacoes = []

    for item in transacoes:
        data = item["data"]
        if isinstance(data, str):
            data = datetime.strptime(data, "%Y-%m-%d").date()
        elif isinstance(data, datetime):
            data = data.date()
        data_com_hora = datetime.combine(data, ler_hora(item.get("hora")) or SEM_HORARIO)

        novas_transacoes.append(Transacao(
            data=data_com_hora,
            descricao=item["descricao"],
            categoria=item["categoria"],
            valor=round(float(item["valor"]), 2),  # sempre em centavos exatos
            tipo=item["tipo"]
        ))

    session.add_all(novas_transacoes)
    session.commit()
    if aprender:
        aprender_regras(transacoes, session)
    session.close()
    return len(novas_transacoes)


if __name__ == "__main__":
    exemplo = """
    15/10 iFood *Restaurante R$ 58,90
    16/10 Posto Shell Combustivel R$ 210,00
    17/10 PIX Recebido Cliente 1.500,00 C
    18/10 Supermercado Carrefour R$ 430,20
    """
    for t in extrair_transacoes(exemplo):
        print(t)
