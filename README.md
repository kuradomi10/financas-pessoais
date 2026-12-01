# Finanças — painel de finanças pessoais com API REST

Sistema de gestão financeira pessoal feito em **Python**, que eu uso no dia a dia. Ele organiza receitas,
despesas, contas fixas e metas, importa o extrato do banco categorizando os gastos sozinho e oferece
uma **API REST** para conectar com outras ferramentas.

![Painel principal](docs/img/painel.png)

> Todas as imagens usam **dados de demonstração** (inventados), gerados por `demo/gerar_dados_demo.py`.

---

## Funcionalidades

| Área | O que faz |
|---|---|
| **Lançamentos** | Receitas e despesas com categoria, data e hora; lista no estilo extrato do banco; edição e exclusão |
| **Importar extrato** | Lê extratos em CSV, OFX ou texto copiado do banco; **categoriza sozinho** e **aprende com as correções**; avisa lançamentos repetidos |
| **Painel** | Saldo do mês, comparação com o mês anterior, destaques automáticos, calendário de gastos e gráficos |
| **Orçamento** | Limite por categoria, com aviso de "perto do limite" e "estourou" |
| **Contas fixas** | Vencimentos do mês, botão "Paguei", **pagamento reconhecido sozinho** nos lançamentos e **sugestão automática** de gastos recorrentes |
| **Metas** | Progresso, quanto guardar por mês, ritmo atual, previsão de término e se as metas cabem no que sobra |
| **API REST** | 10 rotas com autenticação por chave, validação de dados e documentação automática (Swagger) |
| **Celular** | Acesso com senha pelo celular e lançamentos por um Formulário Google, mesmo com o computador desligado |
| **Backup** | Cópia diária automática do banco, também no OneDrive |

<table>
  <tr>
    <td><img src="docs/img/contas-fixas.png" alt="Contas fixas"></td>
    <td><img src="docs/img/metas.png" alt="Metas"></td>
  </tr>
  <tr>
    <td><img src="docs/img/lancamentos.png" alt="Lançamentos"></td>
    <td><img src="docs/img/api-docs.png" alt="Documentação da API"></td>
  </tr>
</table>

---

## Arquitetura

O painel (para pessoas) e a API (para programas) são duas portas de entrada para **as mesmas regras e o
mesmo banco**. As regras de negócio ficam em módulos sem interface, por isso podem ser testadas e
reaproveitadas.

```mermaid
flowchart LR
    U[Você no navegador] --> P[Painel<br/>Streamlit]
    C[Postman, n8n, scripts] -->|HTTP + JSON| A[API REST<br/>FastAPI]
    P --> R[Regras de negócio<br/>extrato · contas · metas]
    A --> R
    R --> B[(SQLite<br/>via SQLAlchemy)]
```

| Camada | Arquivos |
|---|---|
| Interface | `dashboard.py` (menu e acesso) e `paginas/` (uma página por arquivo) |
| API | `api.py` (rotas, validação com Pydantic, chave de acesso) |
| Regras | `extrato.py`, `contas.py`, `metas.py`, `sincronizar.py` |
| Dados | `db.py` (tabelas e backup), `dados.py` (leitura para o pandas) |
| Testes | `tests/` (pytest) |

---

## Tecnologias

**Python 3** · **FastAPI** e **Uvicorn** (API REST) · **Pydantic** (validação) · **Streamlit** (interface) ·
**SQLite** e **SQLAlchemy** (banco relacional) · **pandas** (análise de dados) · **Plotly** (gráficos) ·
**pytest** (testes automatizados) · **Git** · **Postman**

---

## Como rodar

Precisa do **Python 3.12 ou mais novo**. No PowerShell, dentro da pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Ver com dados de demonstração (recomendado para conhecer)

```powershell
.\.venv\Scripts\python.exe demo\gerar_dados_demo.py
$env:DB_PATH = "demo\demo.db"; .\.venv\Scripts\streamlit.exe run dashboard.py
```

### Usar de verdade

```powershell
.\.venv\Scripts\streamlit.exe run dashboard.py
```
Ou dois cliques em **Abrir painel.bat**. O banco (`financeiro.db`) é criado sozinho na primeira vez.

### API REST

```powershell
.\.venv\Scripts\uvicorn.exe api:app --port 8000
```
Ou dois cliques em **Abrir API.bat**. A documentação interativa fica em http://127.0.0.1:8000/docs.
A chave de acesso é criada no arquivo `.api_chave` na primeira execução. Guia completo: [API.md](API.md).
Há uma coleção pronta para o Postman em [`postman/`](postman/).

### Testes

```powershell
.\.venv\Scripts\python.exe -m pytest
```
Os testes usam um banco temporário e nunca tocam nos dados reais.

---

## Desafios técnicos

- **Reconhecer o mesmo gasto escrito de jeitos diferentes.** "UBER *TRIP 4821" e "Uber Trip 1190" viram a
  mesma chave (sem números, acentos e símbolos). Com isso o sistema aprende categorias, acha lançamentos
  repetidos e reconhece o pagamento de uma conta fixa no extrato.
- **Ler extratos de bancos diferentes.** Cada banco exporta datas, valores (`1.500,00`, `1500.00`, `(23,40)`)
  e codificação de texto de um jeito; o leitor identifica o formato antes de converter.
- **Uma regra, duas interfaces.** As regras de contas fixas e metas não dependem de tela; o painel e a API
  chamam as mesmas funções, e os testes cobrem as duas.
- **Modelagem dos dados.** Tabela de ligação para "conta paga com o lançamento X" (sem alterar a tabela
  existente) e relação 1 para N entre metas e depósitos, com o total sempre calculado e nunca guardado.
- **Segurança.** Senha do celular guardada só como hash (PBKDF2 com salt); API acessível só pelo próprio
  computador e protegida por chave; segredos e dados pessoais fora do Git.

---

## Documentação

- [COMO_FUNCIONA.md](COMO_FUNCIONA.md): como o código está organizado e como cada parte funciona
- [API.md](API.md): guia da API REST (HTTP, rotas, exemplos e problemas comuns)
- [COMO_USAR_NO_CELULAR.md](COMO_USAR_NO_CELULAR.md) e [COMO_LANCAR_COM_O_PC_DESLIGADO.md](COMO_LANCAR_COM_O_PC_DESLIGADO.md)

## Próximos passos

- Automações com **n8n** usando a API (alertas de orçamento e vencimento, relatório mensal por e-mail)
- Assistente com **IA** que responde perguntas sobre os próprios dados, sem inventar valores

---

Desenvolvido por mim, usando IA (Claude) como par de programação para acelerar o aprendizado.
