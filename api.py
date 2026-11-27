"""API REST do painel de finanças, feita com FastAPI.

Rodar (no terminal, na pasta do projeto):
    .\\.venv\\Scripts\\uvicorn.exe api:app --port 8000

Depois abra http://127.0.0.1:8000/docs: o FastAPI gera sozinho uma página (Swagger) com todas as rotas,
onde dá para testar cada uma. A explicação completa está em API.md.

Como funciona, em uma frase: um programa (Postman, n8n, navegador...) manda um PEDIDO HTTP para um
endereço ("rota"), a API consulta o MESMO banco do painel e devolve a RESPOSTA em JSON.

Segurança:
- O Uvicorn escuta só em 127.0.0.1 (este computador). Ninguém da rede consegue chamar a API.
- Toda rota (menos /saude) exige o cabeçalho X-API-Key com a chave guardada no arquivo .api_chave,
  criado na primeira vez que a API roda. Esse arquivo fica fora do Git (.gitignore).
- As regras (contas fixas, metas) são as mesmas do painel: vêm de contas.py e metas.py.
"""
import os
import secrets
from datetime import date, datetime
from typing import Literal

import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Response, Security, status
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, model_validator

from contas import contas_do_mes
from dados import carregar_lancamentos
from db import PASTA_PROJETO, ContaFixa, ContaPaga, DepositoMeta, Meta, Orcamento, Session, Transacao
from extrato import CATEGORIAS_DESPESA, CATEGORIAS_RECEITA
from metas import progresso

# ---------- Chave de acesso ----------
ARQUIVO_CHAVE = os.path.join(PASTA_PROJETO, ".api_chave")


def chave_da_api() -> str:
    """A chave vem da variável FINANCAS_API_CHAVE (usada nos testes) ou do arquivo .api_chave.

    Se o arquivo não existe, cria uma chave aleatória e segura (secrets.token_urlsafe).
    """
    if os.getenv("FINANCAS_API_CHAVE"):
        return os.environ["FINANCAS_API_CHAVE"]
    if not os.path.exists(ARQUIVO_CHAVE):
        with open(ARQUIVO_CHAVE, "w", encoding="utf-8") as arquivo:
            arquivo.write(secrets.token_urlsafe(32))
    with open(ARQUIVO_CHAVE, encoding="utf-8") as arquivo:
        return arquivo.read().strip()


CHAVE = chave_da_api()
_cabecalho_chave = APIKeyHeader(name="X-API-Key", auto_error=False, description="Chave do arquivo .api_chave")


def exigir_chave(chave: str | None = Security(_cabecalho_chave)):
    # compare_digest compara em tempo constante: não dá para descobrir a chave medindo o tempo da resposta
    if not chave or not secrets.compare_digest(chave, CHAVE):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            "Chave da API ausente ou errada. Envie no cabeçalho X-API-Key.")


def sessao():
    """Uma conexão com o banco por pedido, fechada no fim (o 'yield' entrega e depois fecha)."""
    s = Session()
    try:
        yield s
    finally:
        s.close()


# ---------- Formatos dos dados (Pydantic) ----------
# Cada classe descreve um JSON. O FastAPI usa isso para validar o que chega e documentar o que sai.
Tipo = Literal["despesa", "receita"]
FILTRO_MES = Query(None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$", description="Mês no formato AAAA-MM. Vazio = mês atual.",
                   examples=["2026-11"])


class Lancamento(BaseModel):
    id: int
    data: datetime
    descricao: str
    categoria: str
    valor: float
    tipo: Tipo


class LancamentoNovo(BaseModel):
    data: datetime | None = Field(None, description="Vazio = agora")
    descricao: str = Field(min_length=1, max_length=200, examples=["Mercado"])
    categoria: str = Field(examples=["Alimentação"])
    valor: float = Field(gt=0, le=10_000_000, description="Sempre positivo; o 'tipo' diz se entra ou sai",
                         examples=[85.9])
    tipo: Tipo = Field(examples=["despesa"])

    @model_validator(mode="after")
    def categoria_combina_com_tipo(self):
        validas = CATEGORIAS_DESPESA if self.tipo == "despesa" else CATEGORIAS_RECEITA
        if self.categoria not in validas:
            raise ValueError(f"Categoria '{self.categoria}' não vale para {self.tipo}. Use uma de: {', '.join(validas)}")
        return self


class TotalCategoria(BaseModel):
    categoria: str
    valor: float
    pct: float = Field(description="% das despesas do mês")


class Totais(BaseModel):
    receitas: float
    despesas: float
    saldo: float


class Resumo(Totais):
    mes: str
    economia_pct: float | None = Field(description="Quanto das receitas sobrou, em %")
    por_categoria: list[TotalCategoria]
    mes_anterior: Totais


class ItemOrcamento(BaseModel):
    categoria: str
    limite: float
    gasto: float
    pct: float
    situacao: Literal["ok", "atencao", "estourou"]


class ContaDoMes(BaseModel):
    id: int
    descricao: str
    categoria: str
    tipo: Tipo
    valor: float
    vencimento: date
    situacao: Literal["paga", "atrasada", "hoje", "em_breve", "futura"]
    dias: int = Field(description="Dias de atraso ou que faltam para vencer")
    transacao_id: int | None = Field(description="Lançamento que pagou a conta")


class MetaProgresso(BaseModel):
    id: int
    nome: str
    valor_alvo: float
    prazo: date | None
    guardado: float
    falta: float
    pct: float
    ritmo_mensal: float
    por_mes_para_o_prazo: float | None
    previsao: date | None
    situacao: Literal["concluida", "no_ritmo", "atrasada", "prazo_vencido", "sem_prazo"]


class Alerta(BaseModel):
    tipo: Literal["orcamento", "conta", "meta"]
    nivel: Literal["alerta", "aviso"]
    mensagem: str


# ---------- Funções de apoio ----------

def _mes(mes: str | None) -> pd.Period:
    return pd.Period(mes, freq="M") if mes else pd.Period(date.today(), freq="M")


def _totais(df: pd.DataFrame, mes: pd.Period) -> tuple[pd.DataFrame, Totais]:
    do_mes = df[df["Data"].dt.to_period("M") == mes] if not df.empty else df
    # round(…, 2): somas de decimais no computador dão coisas como 2824.4300000000003
    receitas = round(float(do_mes.loc[do_mes["Tipo"] == "receita", "Valor"].sum()), 2)
    despesas = round(float(do_mes.loc[do_mes["Tipo"] == "despesa", "Valor"].sum()), 2)
    return do_mes, Totais(receitas=receitas, despesas=despesas, saldo=round(receitas - despesas, 2))


def _para_lancamento(t: Transacao) -> Lancamento:
    return Lancamento(id=t.id, data=t.data, descricao=t.descricao, categoria=t.categoria, valor=t.valor, tipo=t.tipo)


def _orcamento(s, mes: pd.Period) -> list[ItemOrcamento]:
    df = carregar_lancamentos(s)
    gastos = df[(df["Tipo"] == "despesa") & (df["Data"].dt.to_period("M") == mes)].groupby("Categoria")["Valor"].sum() \
        if not df.empty else pd.Series(dtype=float)
    itens = []
    for o in s.query(Orcamento).all():
        if not o.limite or o.limite <= 0:
            continue
        gasto = round(float(gastos.get(o.categoria, 0.0)), 2)
        pct = gasto / o.limite * 100
        # Mesmos limites do painel: a partir de 80% "atenção", acima de 100% "estourou"
        situacao = "estourou" if pct > 100 else "atencao" if pct >= 80 else "ok"
        itens.append(ItemOrcamento(categoria=o.categoria, limite=o.limite, gasto=gasto, pct=round(pct, 1),
                                   situacao=situacao))
    return sorted(itens, key=lambda i: -i.pct)


def _contas(s, mes: pd.Period) -> list[dict]:
    contas = [dict(id=c.id, descricao=c.descricao, categoria=c.categoria, valor=c.valor, tipo=c.tipo,
                   dia_vencimento=c.dia_vencimento, ativa=bool(c.ativa)) for c in s.query(ContaFixa).all()]
    marcadas = {p.conta_id: p.transacao_id
                for p in s.query(ContaPaga).filter(ContaPaga.mes == f"{mes.year}-{mes.month:02d}").all()}
    return contas_do_mes(contas, carregar_lancamentos(s), marcadas, mes.year, mes.month, date.today())


def _metas(s) -> list[MetaProgresso]:
    depositos: dict[int, list] = {}
    for d in s.query(DepositoMeta).all():
        depositos.setdefault(d.meta_id, []).append((d.data.date(), d.valor))
    resultado = []
    for m in s.query(Meta).order_by(Meta.criada_em).all():
        prazo = m.prazo.date() if m.prazo else None
        p = progresso(dict(valor_alvo=m.valor_alvo, prazo=prazo, criada_em=m.criada_em.date()),
                      depositos.get(m.id, []), date.today())
        resultado.append(MetaProgresso(
            id=m.id, nome=m.nome, valor_alvo=m.valor_alvo, prazo=prazo, guardado=round(p["guardado"], 2),
            falta=round(p["falta"], 2),
            pct=round(p["pct"], 1), ritmo_mensal=round(p["ritmo"], 2),
            por_mes_para_o_prazo=round(p["por_mes"], 2) if p["por_mes"] else None,
            previsao=p["previsao"], situacao=p["situacao"]))
    return resultado


# ---------- A aplicação e as rotas ----------
app = FastAPI(
    title="Finanças API",
    version="1.0.0",
    description="API REST do painel de finanças pessoais: lançamentos, resumo do mês, orçamento, contas fixas, "
                "metas e alertas. Todas as rotas (menos /saude) pedem o cabeçalho **X-API-Key**.",
)


@app.get("/saude", tags=["Sistema"], summary="A API está no ar?")
def saude():
    """Rota sem chave, para conferir rápido se a API está rodando (ótima para o primeiro teste no Postman)."""
    return {"status": "ok", "hora": datetime.now().isoformat(timespec="seconds")}


# Todas as rotas deste "roteador" exigem a chave
rotas = APIRouter(dependencies=[Depends(exigir_chave)])


@rotas.get("/lancamentos", response_model=list[Lancamento], tags=["Lançamentos"], summary="Listar lançamentos")
def listar_lancamentos(
    inicio: date | None = Query(None, description="A partir desta data (AAAA-MM-DD)"),
    fim: date | None = Query(None, description="Até esta data (AAAA-MM-DD)"),
    tipo: Tipo | None = None,
    categoria: str | None = None,
    limite: int = Query(100, ge=1, le=1000, description="Quantos no máximo (os mais recentes primeiro)"),
    s=Depends(sessao),
):
    consulta = s.query(Transacao)
    if inicio:
        consulta = consulta.filter(Transacao.data >= datetime.combine(inicio, datetime.min.time()))
    if fim:
        consulta = consulta.filter(Transacao.data <= datetime.combine(fim, datetime.max.time()))
    if tipo:
        consulta = consulta.filter(Transacao.tipo == tipo)
    if categoria:
        consulta = consulta.filter(Transacao.categoria == categoria)
    return [_para_lancamento(t) for t in consulta.order_by(Transacao.data.desc(), Transacao.id.desc()).limit(limite)]


@rotas.get("/lancamentos/{lancamento_id}", response_model=Lancamento, tags=["Lançamentos"],
           summary="Ver um lançamento", responses={404: {"description": "Não existe lançamento com esse ID"}})
def ver_lancamento(lancamento_id: int, s=Depends(sessao)):
    t = s.get(Transacao, lancamento_id)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Lançamento {lancamento_id} não existe.")
    return _para_lancamento(t)


@rotas.post("/lancamentos", response_model=Lancamento, status_code=status.HTTP_201_CREATED, tags=["Lançamentos"],
            summary="Criar um lançamento")
def criar_lancamento(novo: LancamentoNovo, s=Depends(sessao)):
    """Recebe um JSON no corpo do pedido. Se algo estiver errado (valor negativo, categoria que não combina com
    o tipo...), o FastAPI responde 422 explicando o problema, sem gravar nada."""
    t = Transacao(data=novo.data or datetime.now().replace(second=0, microsecond=0), descricao=novo.descricao.strip(),
                  categoria=novo.categoria, valor=round(novo.valor, 2), tipo=novo.tipo)
    s.add(t)
    s.commit()
    s.refresh(t)  # busca o ID que o banco gerou
    return _para_lancamento(t)


@rotas.delete("/lancamentos/{lancamento_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Lançamentos"],
              summary="Excluir um lançamento", responses={404: {"description": "Não existe lançamento com esse ID"}})
def excluir_lancamento(lancamento_id: int, s=Depends(sessao)):
    t = s.get(Transacao, lancamento_id)
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Lançamento {lancamento_id} não existe.")
    s.delete(t)
    s.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)  # 204 = deu certo, sem nada para devolver


@rotas.get("/resumo", response_model=Resumo, tags=["Relatórios"], summary="Resumo de um mês")
def resumo(mes: str | None = FILTRO_MES, s=Depends(sessao)):
    periodo = _mes(mes)
    df = carregar_lancamentos(s)
    do_mes, totais = _totais(df, periodo)
    _, anterior = _totais(df, periodo - 1)
    gastos = do_mes[do_mes["Tipo"] == "despesa"].groupby("Categoria")["Valor"].sum().sort_values(ascending=False) \
        if not do_mes.empty else pd.Series(dtype=float)
    return Resumo(
        mes=str(periodo), **totais.model_dump(),
        economia_pct=round(totais.saldo / totais.receitas * 100, 1) if totais.receitas else None,
        por_categoria=[TotalCategoria(categoria=c, valor=round(float(v), 2), pct=round(v / totais.despesas * 100, 1))
                       for c, v in gastos.items()],
        mes_anterior=anterior,
    )


@rotas.get("/orcamento", response_model=list[ItemOrcamento], tags=["Relatórios"],
           summary="Orçamento: gasto x limite por categoria")
def orcamento(mes: str | None = FILTRO_MES, s=Depends(sessao)):
    return _orcamento(s, _mes(mes))


@rotas.get("/contas-fixas", response_model=list[ContaDoMes], tags=["Contas fixas"],
           summary="Contas fixas de um mês e a situação de cada uma")
def contas_fixas(mes: str | None = FILTRO_MES, s=Depends(sessao)):
    return [ContaDoMes(**c) for c in _contas(s, _mes(mes))]


@rotas.get("/metas", response_model=list[MetaProgresso], tags=["Metas"], summary="Metas e o progresso de cada uma")
def metas(s=Depends(sessao)):
    return _metas(s)


@rotas.get("/alertas", response_model=list[Alerta], tags=["Alertas"], summary="O que pede atenção agora")
def alertas(s=Depends(sessao)):
    """Junta tudo o que pede atenção no mês atual: orçamento estourado ou perto do limite, contas atrasadas
    ou vencendo e metas fora do ritmo. Pensada para automações (ex.: o n8n chama esta rota todo dia)."""
    mes = _mes(None)
    lista: list[Alerta] = []
    for item in _orcamento(s, mes):
        if item.situacao == "estourou":
            lista.append(Alerta(tipo="orcamento", nivel="alerta",
                                mensagem=f"{item.categoria} passou do limite: R$ {item.gasto:.2f} de R$ {item.limite:.2f}"))
        elif item.situacao == "atencao":
            lista.append(Alerta(tipo="orcamento", nivel="aviso",
                                mensagem=f"{item.categoria} está em {item.pct:.0f}% do limite"))
    for c in _contas(s, mes):
        if c["tipo"] != "despesa":
            continue
        if c["situacao"] == "atrasada":
            lista.append(Alerta(tipo="conta", nivel="alerta",
                                mensagem=f"{c['descricao']} está atrasada há {c['dias']} dia(s)"))
        elif c["situacao"] in ("hoje", "em_breve"):
            quando = "hoje" if c["situacao"] == "hoje" else f"em {c['dias']} dia(s)"
            lista.append(Alerta(tipo="conta", nivel="aviso",
                                mensagem=f"{c['descricao']} vence {quando} (R$ {c['valor']:.2f})"))
    for m in _metas(s):
        if m.situacao == "atrasada":
            por_mes = m.por_mes_para_o_prazo or m.falta
            lista.append(Alerta(tipo="meta", nivel="aviso", mensagem=f"Meta '{m.nome}' fora do ritmo: guarde "
                                                                     f"R$ {por_mes:.2f}/mês para chegar no prazo"))
        elif m.situacao == "prazo_vencido":
            lista.append(Alerta(tipo="meta", nivel="aviso",
                                mensagem=f"O prazo da meta '{m.nome}' passou; faltam R$ {m.falta:.2f}"))
    return sorted(lista, key=lambda a: a.nivel != "alerta")


app.include_router(rotas)
