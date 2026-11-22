import glob
import os
import sqlite3
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime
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

    antigos = sorted(glob.glob(os.path.join(pasta, "financeiro_*.db")))[:-manter]
    for arquivo in antigos:
        os.remove(arquivo)
    return destino
