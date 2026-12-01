"""Cria um banco com DADOS DE MENTIRA para demonstrar o projeto (prints, entrevistas, quem baixar do GitHub).

Rodar (na pasta do projeto):
    .\\.venv\\Scripts\\python.exe demo\\gerar_dados_demo.py

Ele cria demo/demo.db (o seu financeiro.db de verdade não é tocado). Para abrir o painel com esses dados:
    $env:DB_PATH = "demo\\demo.db"; .\\.venv\\Scripts\\streamlit.exe run dashboard.py --server.port 8502

Os valores são sorteados com uma "semente" fixa: rodando de novo, sai sempre o mesmo resultado.
As datas são relativas a hoje, então a demonstração parece sempre atual.
"""
import os
import random
import sys
from datetime import date, datetime, timedelta

PASTA = os.path.dirname(os.path.abspath(__file__))
BANCO_DEMO = os.path.join(PASTA, "demo.db")

# O db.py escolhe o banco pela variável DB_PATH quando é importado: precisa vir ANTES do import
os.environ["DB_PATH"] = BANCO_DEMO
os.environ["BACKUP_NUVEM"] = ""  # a demonstração nunca vai para o OneDrive
sys.path.insert(0, os.path.dirname(PASTA))

if os.path.exists(BANCO_DEMO):
    os.remove(BANCO_DEMO)  # começa do zero a cada execução

from db import ContaFixa, DepositoMeta, Meta, Orcamento, Session, Transacao  # noqa: E402

random.seed(42)
hoje = datetime.now().replace(second=0, microsecond=0)

# (descrição, categoria, menor valor, maior valor, vezes por mês)
GASTOS_SOLTOS = [
    ("Supermercado Bom Preço", "Alimentação", 90, 340, 4), ("iFood", "Alimentação", 28, 85, 4),
    ("Padaria Pão Quente", "Alimentação", 9, 32, 4), ("Uber", "Transporte", 14, 48, 4),
    ("Posto Ipiranga", "Transporte", 120, 210, 1), ("Cinema", "Lazer", 38, 90, 1),
    ("Bar com amigos", "Lazer", 45, 130, 1), ("Drogaria", "Saúde", 22, 110, 1),
]


def inicio_do_mes(meses_atras: int) -> datetime:
    ano, mes = hoje.year, hoje.month - meses_atras
    while mes <= 0:
        mes += 12
        ano -= 1
    return datetime(ano, mes, 1)


def no_dia(base: datetime, dia: int, hora: int = 9) -> datetime:
    return base.replace(day=min(dia, 28), hour=hora, minute=random.randint(0, 59))


s = Session()
lancamentos = []
for meses_atras in range(8, -1, -1):
    base = inicio_do_mes(meses_atras)
    # Receitas e contas fixas (as mesmas todo mês: viram sugestões em "Contas fixas")
    fixos = [
        (5, "Salário", "Salário", 4800, "receita"),
        (10, "Aluguel apartamento", "Moradia", 1350, "despesa"),
        (15, "Netflix", "Assinaturas", 44.90, "despesa"),
        (18, "Conta de luz Enel", "Moradia", round(random.uniform(140, 205), 2), "despesa"),
        (20, "Internet Fibra", "Moradia", 99.90, "despesa"),
        (22, "Academia Corpo Ativo", "Saúde", 89.90, "despesa"),
    ]
    for dia, desc, cat, valor, tipo in fixos:
        lancamentos.append(Transacao(data=no_dia(base, dia), descricao=desc, categoria=cat, valor=valor, tipo=tipo))
    if meses_atras % 3 == 1:
        lancamentos.append(Transacao(data=no_dia(base, 12, 19), descricao="Freela de site", categoria="Renda extra",
                                     valor=round(random.uniform(400, 900), 2), tipo="receita"))
    for desc, cat, minimo, maximo, vezes in GASTOS_SOLTOS:
        for _ in range(vezes):
            lancamentos.append(Transacao(data=no_dia(base, random.randint(1, 28), random.randint(7, 22)),
                                         descricao=desc, categoria=cat, tipo="despesa",
                                         valor=round(random.uniform(minimo, maximo), 2)))

# Só o que já aconteceu (nada no futuro)
s.add_all([t for t in lancamentos if t.data <= hoje])

for categoria, limite in [("Alimentação", 1100), ("Transporte", 450), ("Lazer", 250), ("Saúde", 250)]:
    s.add(Orcamento(categoria=categoria, limite=limite))

# Contas fixas cadastradas (Netflix e Academia ficam de fora: aparecem como sugestão automática)
s.add_all([
    ContaFixa(descricao="Salário", categoria="Salário", valor=4800, tipo="receita", dia_vencimento=5),
    ContaFixa(descricao="Aluguel apartamento", categoria="Moradia", valor=1350, tipo="despesa", dia_vencimento=10),
    ContaFixa(descricao="Conta de luz Enel", categoria="Moradia", valor=180, tipo="despesa", dia_vencimento=18),
    ContaFixa(descricao="Internet Fibra", categoria="Moradia", valor=99.90, tipo="despesa", dia_vencimento=20),
    ContaFixa(descricao="Plano de celular", categoria="Assinaturas", valor=49.90, tipo="despesa",
              dia_vencimento=min(28, hoje.day + 2)),
])

# Metas com depósitos ao longo dos meses
metas = [
    ("Reserva de emergência", 12000, hoje + timedelta(days=300), 7, 650, 2500),
    ("Viagem de férias", 5000, hoje + timedelta(days=150), 4, 300, 0),
    ("Notebook novo", 4200, None, 3, 350, 0),
]
for nome, alvo, prazo, meses, por_mes, inicial in metas:
    criada = inicio_do_mes(meses)
    meta = Meta(nome=nome, valor_alvo=alvo, prazo=prazo, criada_em=criada)
    s.add(meta)
    s.flush()  # gera o ID da meta para ligar os depósitos
    if inicial:
        s.add(DepositoMeta(meta_id=meta.id, data=criada.replace(day=2), valor=inicial))
    for m in range(meses - 1, -1, -1):
        dia = inicio_do_mes(m).replace(day=6, hour=12)
        if dia <= hoje:
            s.add(DepositoMeta(meta_id=meta.id, data=dia, valor=por_mes))

s.commit()
print(f"Banco de demonstração criado em {BANCO_DEMO}")
print(f"  {s.query(Transacao).count()} lançamentos · {s.query(ContaFixa).count()} contas fixas · "
      f"{s.query(Meta).count()} metas")
s.close()
