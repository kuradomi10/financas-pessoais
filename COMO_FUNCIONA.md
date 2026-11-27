# Como o projeto funciona

Guia para entender o código do Painel Financeiro: o que cada arquivo faz, como as peças se
conversam e por onde começar para mudar alguma coisa.

---

## 1. Visão geral

É um **site que roda no seu computador**. Você abre no navegador (`http://localhost:8501`), mas tudo
(o programa e os dados) fica na sua máquina.

| Peça | Para que serve |
|---|---|
| **Python** | A linguagem em que tudo foi escrito |
| **Streamlit** | Transforma um script Python num site: cada `st.algo(...)` vira um botão, tabela, gráfico… |
| **SQLite** | O banco de dados: um arquivo só, `financeiro.db` |
| **SQLAlchemy** | Ponte entre o Python e o banco: você trabalha com objetos (`Transacao`) em vez de escrever SQL |
| **pandas** | Tabelas na memória (*DataFrames*) para somar, agrupar e filtrar os lançamentos |
| **Plotly** | Os gráficos (pizza, barras, rosca) |
| **pytest** | Os testes automáticos |
| **Tailscale** | Rede particular para o celular chegar no computador de qualquer lugar |
| **Google Formulários** | "Caixa de entrada" para anotar gastos com o computador desligado |

---

## 2. Mapa dos arquivos

```
Aprimoramento/
├── dashboard.py          ← PORTA DE ENTRADA: acesso, backup, menu e cabeçalho
├── paginas/              ← uma página do site por arquivo
│   ├── painel.py             cartões, orçamento, gráficos, ranking
│   ├── lancamentos.py        novo lançamento + tabela (editar/excluir)
│   ├── contas_fixas.py       contas do mês, "Paguei", sugestões automáticas
│   ├── metas.py              metas, "Guardar dinheiro", se as metas cabem no que sobra
│   ├── historico.py          resumo por dia / mês / ano
│   ├── importar.py           ler extrato do banco e revisar antes de salvar
│   └── configuracoes.py      limites do orçamento, regras aprendidas, celular, formulário
├── comum.py              ← peças usadas por várias páginas: cores, R$, filtros, títulos
├── db.py                 ← o banco: tabelas, conexão e backup
├── extrato.py            ← o "cérebro": ler extratos, categorizar, aprender, achar duplicados, salvar
├── contas.py             ← regras das contas fixas: vencimento, situação, achar pagamento, detectar
├── metas.py              ← regras das metas: progresso, ritmo, previsão, se cabe no orçamento
├── dados.py              ← lê os lançamentos do banco para uma tabela do pandas (usado pelo painel e pela API)
├── api.py                ← API REST (FastAPI): as mesmas regras e o mesmo banco, para outros programas → API.md
├── postman/              ← coleção pronta para importar no Postman
├── Abrir API.bat         ← liga a API (http://127.0.0.1:8000/docs)
├── sincronizar.py        ← trazer os lançamentos do Formulário Google
├── acesso.py             ← quem pode entrar: computador, celular (senha), Wi-Fi de casa
├── definir_senha.py      ← script para criar/trocar a senha do celular
├── tests/                ← testes automáticos
├── .streamlit/config.toml← configurações do Streamlit (porta, tema, cor)
├── assets/               ← logo e ícone
├── Abrir painel.bat      ← atalho de dois cliques
└── financeiro.db         ← SEUS DADOS (fora do Git)
```

Arquivos que **não** vão para o Git (estão no `.gitignore`): `financeiro.db`, `backups/`,
`.streamlit/secrets.toml` (senha), `.streamlit/rede_casa.json` e `.streamlit/formulario.json` (link da
planilha). Ou seja: o código pode ser compartilhado, os seus dados não.

### Como as peças se conversam

```
 Navegador (computador ou celular)
        │
        ▼
 dashboard.py ──► acesso.py         (pode entrar? é administração ou usuário?)
        │    ├──► db.fazer_backup() (cópia do dia)
        │    ├──► sincronizar.py    (traz respostas do formulário)
        │    └──► menu ──► paginas/*.py
        │                     │
        │                     ├──► comum.py   (filtros, R$, cores)
        │                     ├──► extrato.py (categorias, regras, salvar)
        │                     └──► db.py      (Session, Transacao…)
        │                                │
        ▼                                ▼
                                  financeiro.db
```

As páginas nunca falam com o banco "na mão": sempre passam por `db.py` (e, para salvar lançamentos,
por `extrato.salvar_transacoes`, que também ensina as regras).

---

## 3. A ideia mais importante do Streamlit

**O script roda de novo, do começo ao fim, a cada clique.** Não existe "evento de botão" como em
outras tecnologias. Quando você aperta um botão:

1. o Streamlit roda `dashboard.py` inteiro de novo;
2. dessa vez, `st.button(...)` devolve `True` para o botão clicado;
3. o código dentro do `if` executa.

```python
if st.button("Salvar limites"):
    ...grava no banco...
    st.rerun()   # roda tudo de novo, agora já com os dados novos
```

Consequências que aparecem no código:

- **`st.session_state`** é a "memória" entre um clique e outro (ex.: qual filtro você escolheu,
  se os valores estão ocultos). Tudo que não está lá é esquecido a cada clique.
- **`key="..."`** num campo faz o valor dele ficar guardado em `st.session_state[key]`.
- **`comum.manter_estado()`** existe porque o Streamlit apaga o valor de um campo quando a página que
  o mostra não está aberta; ele regrava os filtros para eles sobreviverem à troca de página.
- **`@st.cache_resource` / `@st.cache_data`** guardam resultados entre execuções (ex.: o formulário
  só é consultado a cada 5 minutos, não a cada clique).
- **Por que às vezes precisa reiniciar o painel:** as páginas são relidas a cada clique, mas os
  módulos importados (`db.py`, `extrato.py`, `comum.py`…) ficam na memória como estavam quando o painel
  abriu. Se eles mudam, dá descompasso — por isso o aviso "O sistema foi atualizado" no topo do
  `dashboard.py`.

---

## 4. O banco de dados (`db.py`)

Cada **classe** é uma **tabela**; cada `Column` é uma **coluna**:

```python
class Transacao(Base):
    __tablename__ = 'financeiro'
    id = Column(Integer, primary_key=True)
    data = Column(DateTime)       # dia e hora (00:00 = "sem horário")
    descricao = Column(String)
    categoria = Column(String)
    valor = Column(Float)         # sempre positivo; o sinal está no "tipo"
    tipo = Column(String)         # 'despesa' ou 'receita'
```

| Tabela | Guarda |
|---|---|
| `financeiro` (`Transacao`) | Cada lançamento |
| `regras_categoria` (`RegraCategoria`) | "esta descrição é desta categoria/tipo", aprendido com você |
| `orcamentos` (`Orcamento`) | Limite mensal por categoria |
| `respostas_importadas` (`RespostaImportada`) | Quais respostas do formulário já viraram lançamento |
| `contas_fixas` (`ContaFixa`) | O que se repete todo mês: descrição, valor esperado, dia do vencimento |
| `contas_pagas` (`ContaPaga`) | "a conta X do mês AAAA-MM foi paga pelo lançamento Z" (liga as duas tabelas) |
| `metas` (`Meta`) | Nome, valor a juntar e prazo (opcional) |
| `depositos_meta` (`DepositoMeta`) | Cada vez que você guardou (+) ou tirou (−) dinheiro de uma meta |

**Relacionamento entre tabelas:** `contas_pagas` tem duas *chaves estrangeiras* (`ForeignKey`): `conta_id`
aponta para `contas_fixas.id` e `transacao_id` aponta para `financeiro.id`. É assim que um banco relacional
liga uma coisa a outra sem repetir dados. A `UniqueConstraint('conta_id', 'mes')` garante que cada conta
só pode ser marcada como paga uma vez por mês (o banco recusa uma segunda).

**Relação 1 para N:** uma meta tem vários depósitos. O total guardado **não é salvo** na meta: é sempre
calculado somando os depósitos. Guardar um número que dá para calcular é pedir para ele ficar
desatualizado (ex.: apagar um depósito e esquecer de atualizar o total).

Como usar no código:

```python
session = Session()                                  # abre uma conversa com o banco
for t in session.query(Transacao).all(): ...         # ler
session.add(Transacao(descricao="Pão", ...))         # incluir
session.commit()                                     # confirmar (sem isso, nada é salvo)
session.close()
```

`Base.metadata.create_all(engine)` cria as tabelas que ainda não existem — por isso tabelas novas
"aparecem sozinhas" sem apagar as antigas.

**Backup** (`fazer_backup`): na primeira abertura de cada dia, copia o banco para
`backups/financeiro_AAAA-MM-DD.db` usando a API de backup do próprio SQLite (segura mesmo com o painel
aberto) e apaga as cópias com mais de 30 dias. Depois, `copiar_para_nuvem` copia a mais recente para
`OneDrive\Backup Finanças` (o OneDrive a envia para a internet), também guardando 30 dias. Com `DB_PATH`
definido (testes) a cópia na nuvem fica desligada; a variável `BACKUP_NUVEM` escolhe outra pasta (vazia = desliga).
A situação das cópias aparece em **Orçamento e regras › Backup**.

---

## 5. Os fluxos, passo a passo

### 5.1 Abrir o painel (`dashboard.py`)
1. Confere se algum módulo mudou desde que o painel abriu (aviso de reiniciar).
2. `verificar_acesso()` decide: computador → **administração**; celular autorizado com senha →
   **usuário**; resto → bloqueado.
3. Faz o backup do dia e sincroniza o formulário.
4. Monta o menu (`st.navigation`) — as páginas de importar e configurar só entram no modo administração.
5. Desenha o cabeçalho e roda a página escolhida (`pagina.run()`).

### 5.2 Importar extrato (`paginas/importar.py` + `extrato.py`)
```
texto/CSV/OFX
   │  extrair_transacoes()
   ├─► ler_texto / ler_csv / ler_ofx   → data, descrição, valor, tipo
   ├─► categorizar()                   → palavra-chave (REGRAS_CATEGORIA)
   ├─► aplicar_regras()                → regra aprendida tem prioridade
   └─► marcar_duplicados()             → "já existe" / "parece já lançado"
   │
tabela de revisão (st.data_editor) — você corrige
   │  salvar_transacoes()
   └─► grava + aprender_regras()       → a próxima importação já vem certa
```

Alguns detalhes interessantes:
- **`parse_valor`** entende `1.500,00`, `1500.00`, `-58,90`, `(23,40)`: olha qual separador vem por
  último para saber qual é o decimal.
- **Expressões regulares** (`re`) acham a data no começo da linha e o valor no fim.
- **`_decodificar`** tenta UTF-8 e depois Windows-1252, porque cada banco exporta de um jeito.

### 5.3 Regras aprendidas
A descrição vira uma "chave" sem acentos, números e símbolos:

```python
chave_descricao("UBER *TRIP 4821")  →  "uber trip"
chave_descricao("Uber Trip 1190")   →  "uber trip"   # mesma regra!
```

Ao salvar, cada lançamento grava/atualiza a regra daquela chave. Ao ler um extrato, `buscar_regra`
procura a chave exata ou a regra mais longa contida na descrição ("loja do ze" vale para
"loja do ze filial centro").

### 5.4 Duplicados
- **Já existe**: mesma data, mesma chave de descrição, mesmo valor e tipo. Conta quantos existem —
  dois cafés iguais no mesmo dia não somem.
- **Parece já lançado**: mesmo valor e tipo, data até 2 dias de diferença, descrição diferente
  ("mercado" no celular × "SUPERMERCADO ASSAI" no extrato).

### 5.5 Formulário do celular (`sincronizar.py`)
1. `baixar_csv()` baixa a planilha publicada (só leitura).
2. `ler_respostas()` acha as colunas pelos títulos, converte valor/data e cria uma **chave** única para
   cada resposta (hora do envio + descrição + valor).
3. `_gravar_novos()` ignora as chaves que já estão em `respostas_importadas`, salva o resto e
   registra as chaves. Uma **trava** (`threading.Lock`) impede que computador e celular importem a
   mesma resposta ao mesmo tempo.
4. `normalizar_link()` aceita o link publicado como página ou CSV e converte para CSV.

### 5.6 Acesso e senha (`acesso.py`)
- **Quem é quem:** `st.context.ip_address` é `None` quando o acesso vem do próprio computador →
  administração. Endereços `100.x` são do **Tailscale**; `192.168.x` etc. só valem se o computador
  estiver no **Wi-Fi marcado como casa** (confere o nome da rede com `netsh wlan show interfaces`).
- **Senha:** nunca é guardada. `definir_senha.py` guarda só um *hash* (PBKDF2, 200 mil rodadas) com um
  *salt* aleatório. No login, calcula o hash do que foi digitado e compara com `hmac.compare_digest`
  (comparação que não "vaza" tempo).
- **Tentativas:** 5 erros bloqueiam aquele endereço por 5 minutos (guardado com `st.cache_resource`,
  compartilhado entre todas as conexões).

### 5.7 Painel e gráficos (`paginas/painel.py` + `comum.py`)
1. `carregar_lancamentos()` lê o banco num DataFrame do pandas.
2. `filtrar()` desenha os filtros e devolve só as linhas que passam (`df[mascara]`).
3. Cada gráfico é um `pivot_table`/`groupby` (somar por mês, por categoria…) desenhado com Plotly.
4. `brl()` formata `1500.5` → `R$ 1.500,50`, ou `R$ ••••` com "Ocultar valores" ligado.
5. `cores()` escolhe a paleta (validada para daltonismo) conforme o tema claro/escuro de quem vê.

### 5.8 Contas fixas (`paginas/contas_fixas.py` + `contas.py`)
As **regras** ficam em `contas.py` (sem tela e sem banco, por isso dá para testar); a página só busca
os dados, chama as regras e desenha. Essa separação é a mesma que a API e a IA vão reaproveitar depois.

```
contas_fixas + contas_pagas + lançamentos
   │  contas_do_mes()
   ├─► vencimento_no_mes()   → dia 31 em fevereiro vira o último dia do mês
   ├─► marcada como paga?    → usa o lançamento ligado (se ainda existir)
   ├─► senão achar_pagamento()→ lançamento do mês com descrição parecida e valor entre 50% e 150%
   └─► situacao()            → paga / atrasada / vence hoje / vence em breve (até 5 dias) / futura
```

- **Paguei:** cria um lançamento de verdade e grava em `contas_pagas` a ligação com ele
  (`session.flush()` gera o ID do lançamento antes do `commit`).
- **Pagamento reconhecido sozinho:** `mesma_descricao()` usa a `chave_descricao` do extrato:
  "Netflix" combina com "NETFLIX.COM 4821", mas "Luz" não combina com "Luzia Modas"
  (precisa ser palavra inteira e ter pelo menos 4 letras).
- **Sugestões (`detectar_recorrentes`):** agrupa o histórico pela chave da descrição e sugere o que
  aparece em pelo menos 3 dos últimos 6 meses, no máximo ~1 vez por mês (Uber e mercado ficam de fora)
  e com valor variando até 35%.
- **Painel:** os Destaques avisam contas atrasadas ou vencendo nos próximos 5 dias.

### 5.9 Metas (`paginas/metas.py` + `metas.py`)
`progresso(meta, depositos, hoje)` calcula tudo a partir dos depósitos:

| Número | Conta |
|---|---|
| Guardado | soma dos depósitos (retiradas são negativas) |
| Por mês para chegar no prazo | o que falta ÷ meses até o prazo |
| Ritmo | o que foi guardado nos últimos 90 dias, convertido em "por mês" (janela mínima de 30 dias, para um depósito de ontem não virar um ritmo enorme) |
| Previsão | hoje + o que falta ÷ ritmo |
| Situação | concluída / no ritmo (a previsão chega antes do prazo) / fora do ritmo / prazo passou / sem prazo |

`sobra_mensal_media()` calcula quanto sobra por mês (receitas − despesas) nos últimos 3 meses completos, e
`cabe_no_orcamento()` compara isso com a soma do que as metas pedem por mês. O dinheiro das metas fica
**separado** dos lançamentos: guardar numa meta não é um gasto.

---

## 6. Testes (`tests/`)

```powershell
.\.venv\Scripts\python.exe -m pytest
```

- `conftest.py` aponta o banco para um **arquivo temporário** (variável `DB_PATH`) antes de tudo — os
  testes nunca tocam no `financeiro.db`.
- A *fixture* `banco_limpo` esvazia as tabelas antes de cada teste.
- `monkeypatch` troca `baixar_csv` por uma função falsa, para testar o formulário sem internet.

Regra prática: mexeu em `extrato.py` ou `sincronizar.py`? Rode os testes antes de usar.

---

## 7. Receitas de mudanças comuns

| Quero… | Onde mexer |
|---|---|
| Ensinar uma palavra-chave nova ("academia" = Saúde) | `REGRAS_CATEGORIA` em `extrato.py` (ou só corrija na revisão — o sistema aprende) |
| Criar uma categoria nova | `CATEGORIAS_DESPESA` ou `CATEGORIAS_RECEITA` em `extrato.py` (e no formulário do Google, se quiser) |
| Mudar a cor principal | `primaryColor` em `.streamlit/config.toml` |
| Mudar as cores dos gráficos | `PALETA_CLARA` / `PALETA_ESCURA` em `comum.py` |
| Criar uma página nova | Um arquivo em `paginas/` + uma linha `st.Page(...)` em `dashboard.py` |
| Mudar o tempo de bloqueio da senha | `MAX_TENTATIVAS` / `BLOQUEIO_SEGUNDOS` em `acesso.py` |
| Guardar mais ou menos backups | `fazer_backup(manter=30)` em `db.py` |

Depois de mexer: **feche e abra o painel** e rode os testes.

---

## 8. Glossário rápido

- **DataFrame:** tabela do pandas na memória (linhas e colunas), onde se soma, filtra e agrupa.
- **ORM:** técnica de usar classes Python (`Transacao`) no lugar de comandos SQL.
- **Sessão (`Session`):** uma conversa com o banco; nada é salvo sem `commit()`.
- **Hash:** "impressão digital" de um texto; dá para conferir uma senha sem guardá-la.
- **CSV / OFX:** formatos de arquivo de extrato (tabela com vírgulas / formato bancário).
- **Regex (expressão regular):** padrão para achar pedaços de texto, como datas e valores.
- **Commit (Git):** uma "foto" do código num momento; dá para voltar a qualquer uma
  (`git log` mostra o histórico).
