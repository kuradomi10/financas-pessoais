import glob
import os
import shutil
import sqlite3
from sqlalchemy import create_engine, Boolean, Column, ForeignKey, Integer, String, Float, DateTime, UniqueConstraint
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import date, datetime

Base = declarative_base()

# 1. Tabela de lançamentos (receitas e despesas)
class Transacao(Base):
    __tablename__ = 'financeiro'

    id = Column(Integer, primary_key=True, autoincrement=True)
    data = Column(DateTime, default=datetime.now)  
    descricao = Column(String)
    categoria = Column(String)
    valor = Column(Float)
    tipo = Column(String) # 'despesa' ou 'receita'
    criado_em = Column(DateTime, default=datetime.now)


# Regras aprendidas com as suas correções: "esta descrição é desta categoria/tipo"
class RegraCategoria(Base):
    __tablename__ = 'regras_categoria'

    id = Column(Integer, primary_key=True, autoincrement=True)
    padrao = Column(String, unique=True, nullable=False)  # descrição normalizada (sem acento, números e símbolos)
    categoria = Column(String, nullable=False)
    tipo = Column(String)  # 'despesa' ou 'receita'
    usos = Column(Integer, default=1)  # quantas vezes você confirmou essa regra
    atualizado_em = Column(DateTime, default=datetime.now, onupdate=datetime.now)


# Limite de gasto mensal por categoria de despesa
class Orcamento(Base):
    __tablename__ = 'orcamentos'

    id = Column(Integer, primary_key=True, autoincrement=True)
    categoria = Column(String, unique=True, nullable=False)
    limite = Column(Float, nullable=False)  # em R$ por mês
    atualizado_em = Column(DateTime, default=datetime.now, onupdate=datetime.now)


# Respostas do formulário do celular que já viraram lançamento (para não importar duas vezes)
class RespostaImportada(Base):
    __tablename__ = 'respostas_importadas'

    id = Column(Integer, primary_key=True, autoincrement=True)
    chave = Column(String, unique=True, nullable=False)  # identifica a resposta (hora + descrição + valor)
    importado_em = Column(DateTime, default=datetime.now)

# Contas fixas: o que se repete todo mês (aluguel, internet, Netflix, salário...)
class ContaFixa(Base):
    __tablename__ = 'contas_fixas'

    id = Column(Integer, primary_key=True, autoincrement=True)
    descricao = Column(String, nullable=False)
    categoria = Column(String, nullable=False)
    valor = Column(Float, nullable=False)          # valor esperado (pode variar um pouco, como a conta de luz)
    tipo = Column(String, nullable=False, default='despesa')  # 'despesa' ou 'receita'
    dia_vencimento = Column(Integer, nullable=False)  # 1 a 31 (31 em fevereiro vira o último dia do mês)
    ativa = Column(Boolean, nullable=False, default=True)  # desligada = não aparece mais nem gera alerta
    criado_em = Column(DateTime, default=datetime.now)


# "A conta X do mês Y foi paga com o lançamento Z": liga a conta fixa ao lançamento de verdade.
# Fica numa tabela separada para não precisar mudar a tabela de lançamentos, que já existe.
class ContaPaga(Base):
    __tablename__ = 'contas_pagas'
    __table_args__ = (UniqueConstraint('conta_id', 'mes', name='uma_vez_por_mes'),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    conta_id = Column(Integer, ForeignKey('contas_fixas.id', ondelete='CASCADE'), nullable=False)
    mes = Column(String, nullable=False)           # 'AAAA-MM'
    transacao_id = Column(Integer, ForeignKey('financeiro.id', ondelete='SET NULL'))
    pago_em = Column(DateTime, default=datetime.now)


# Metas: juntar um valor até uma data (reserva de emergência, viagem, celular novo...)
class Meta(Base):
    __tablename__ = 'metas'

    id = Column(Integer, primary_key=True, autoincrement=True)
    nome = Column(String, nullable=False)
    valor_alvo = Column(Float, nullable=False)
    prazo = Column(DateTime)                       # vazio = sem data para terminar
    criada_em = Column(DateTime, default=datetime.now)


# Cada vez que você guarda (ou tira) dinheiro de uma meta. Uma meta tem VÁRIOS depósitos (relação 1 para N).
# O total guardado não fica salvo na meta: é sempre a soma dos depósitos (assim nunca fica desatualizado).
class DepositoMeta(Base):
    __tablename__ = 'depositos_meta'

    id = Column(Integer, primary_key=True, autoincrement=True)
    meta_id = Column(Integer, ForeignKey('metas.id', ondelete='CASCADE'), nullable=False)
    data = Column(DateTime, nullable=False, default=datetime.now)
    valor = Column(Float, nullable=False)          # positivo = guardou; negativo = tirou
    criado_em = Column(DateTime, default=datetime.now)


# 2. Conexão com o SQLite
# O arquivo fica na mesma pasta deste script, não importa de onde o app seja executado.
PASTA_PROJETO = os.path.dirname(os.path.abspath(__file__))
CAMINHO_BANCO = os.getenv("DB_PATH", os.path.join(PASTA_PROJETO, "financeiro.db"))

DATABASE_URL = f"sqlite:///{CAMINHO_BANCO}"

# check_same_thread=False: o Streamlit roda o script em threads diferentes a cada interação
engine = create_engine(DATABASE_URL, echo=False, connect_args={"check_same_thread": False})

# Cria a estrutura de tabelas se ela ainda não existir por completo
Base.metadata.create_all(engine)

Session = sessionmaker(bind=engine)

# 3. Backup automático: uma cópia por dia na pasta "backups", guardando as últimas 30
def fazer_backup(manter: int = 30) -> str | None:
    """Copia o banco para backups/financeiro_AAAA-MM-DD.db, se ainda não houver cópia de hoje.

    Devolve o caminho da cópia criada, ou None se não precisou copiar.
    Para restaurar: feche o painel e copie o arquivo de backup por cima do financeiro.db.
    """
    if not os.path.exists(CAMINHO_BANCO):
        return None
    pasta = os.path.join(os.path.dirname(CAMINHO_BANCO), "backups")
    destino = os.path.join(pasta, f"financeiro_{date.today():%Y-%m-%d}.db")
    if os.path.exists(destino):
        return None
    os.makedirs(pasta, exist_ok=True)

    # A API de backup do SQLite copia com segurança mesmo com o painel aberto
    origem = sqlite3.connect(CAMINHO_BANCO)
    copia = sqlite3.connect(destino)
    try:
        origem.backup(copia)
    finally:
        copia.close()
        origem.close()

    _apagar_antigos(pasta, manter)
    return destino


def _apagar_antigos(pasta: str, manter: int):
    for arquivo in sorted(glob.glob(os.path.join(pasta, "financeiro_*.db")))[:-manter]:
        os.remove(arquivo)


# 4. Cópia na nuvem: o backup do dia também vai para uma pasta do OneDrive, que o próprio OneDrive
# envia para a internet. Assim os dados sobrevivem mesmo se o computador quebrar ou for trocado.
# Só vale para o banco de verdade: com DB_PATH (testes, servidor de teste) fica desligada,
# a não ser que BACKUP_NUVEM diga a pasta. BACKUP_NUVEM vazio desliga de vez.
def _pasta_nuvem() -> str | None:
    if "BACKUP_NUVEM" in os.environ:
        return os.environ["BACKUP_NUVEM"] or None
    onedrive = os.getenv("OneDrive")
    if os.getenv("DB_PATH") or not onedrive or not os.path.isdir(onedrive):
        return None
    return os.path.join(onedrive, "Backup Finanças")


PASTA_NUVEM = _pasta_nuvem()


def _backups(pasta: str | None) -> list[str]:
    if not pasta or not os.path.isdir(pasta):
        return []
    return sorted(glob.glob(os.path.join(pasta, "financeiro_*.db")))


def copiar_para_nuvem(manter: int = 30) -> str | None:
    """Manda o backup mais recente para a pasta da nuvem, se ele ainda não estiver lá.

    Devolve o caminho da cópia criada, ou None se não precisou (ou se não há nuvem configurada).
    """
    locais = _backups(os.path.join(os.path.dirname(CAMINHO_BANCO), "backups"))
    if not PASTA_NUVEM or not locais:
        return None
    destino = os.path.join(PASTA_NUVEM, os.path.basename(locais[-1]))
    if os.path.exists(destino):
        return None
    os.makedirs(PASTA_NUVEM, exist_ok=True)
    shutil.copy2(locais[-1], destino)
    _apagar_antigos(PASTA_NUVEM, manter)
    return destino


def situacao_backup() -> dict:
    """Onde estão as cópias e qual é a mais recente de cada lugar (para mostrar na tela)."""
    pasta_local = os.path.join(os.path.dirname(CAMINHO_BANCO), "backups")
    locais, nuvem = _backups(pasta_local), _backups(PASTA_NUVEM)
    return {
        "pasta_local": pasta_local, "qtd_local": len(locais),
        "ultimo_local": locais[-1] if locais else None,
        "pasta_nuvem": PASTA_NUVEM, "qtd_nuvem": len(nuvem),
        "ultimo_nuvem": nuvem[-1] if nuvem else None,
    }
