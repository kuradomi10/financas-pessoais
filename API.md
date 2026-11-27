# API REST — guia de estudo e referência

Este arquivo explica **o que é** a API do projeto, **como ela funciona** e **como testar** cada rota.
O código está em [`api.py`](api.py) e os testes em [`tests/test_api.py`](tests/test_api.py).

---

## 1. O que é uma API REST (em 1 minuto)

Até agora o painel era só **tela**: você clica e o Streamlit lê o banco. A API abre uma segunda porta de
entrada, feita para **programas** conversarem com o sistema (Postman, n8n, um app de celular, a IA...).

```
                 ┌────────────────────┐
  você ───────►  │ Painel (Streamlit) │ ──┐
                 └────────────────────┘   │      ┌───────────────────────────┐     ┌───────────────┐
                                          ├────► │ Regras: contas.py,        │ ──► │ financeiro.db │
  Postman ──┐    ┌────────────────────┐   │      │ metas.py, dados.py        │     │   (SQLite)    │
  n8n     ──┼──► │  API (FastAPI)     │ ──┘      └───────────────────────────┘     └───────────────┘
  IA      ──┘    └────────────────────┘
          pedido HTTP ──►  ◄── resposta JSON
```

As duas portas usam **as mesmas regras e o mesmo banco**. Por isso as regras ficam em arquivos separados
(`contas.py`, `metas.py`) e não dentro das telas.

### A conversa HTTP

Todo pedido tem 4 partes:

| Parte | Exemplo | Para que serve |
|---|---|---|
| **Método** (verbo) | `GET`, `POST`, `DELETE` | O que fazer: ler, criar, apagar |
| **Endereço** (rota) | `http://127.0.0.1:8000/resumo?mes=2026-11` | Em quê. O que vem depois do `?` são os *parâmetros de consulta* |
| **Cabeçalhos** | `X-API-Key: …` | Informações extras, como a chave de acesso |
| **Corpo** (opcional) | `{"descricao": "Mercado", "valor": 85.9, …}` | Os dados enviados, em **JSON** (usado no `POST`) |

E toda resposta tem um **código de status** e, quase sempre, um corpo em JSON:

| Código | Significa | Quando acontece aqui |
|---|---|---|
| **200** OK | Deu certo | Qualquer leitura |
| **201** Created | Criado | `POST /lancamentos` |
| **204** No Content | Deu certo, nada para devolver | `DELETE /lancamentos/{id}` |
| **401** Unauthorized | Sem permissão | Chave ausente ou errada |
| **404** Not Found | Não existe | ID de lançamento que não existe |
| **422** Unprocessable | Dados inválidos | Valor negativo, categoria errada, mês `2026-13`... |
| **500** Server Error | Erro no código da API | Não deveria acontecer: veja o terminal da API |

> **Regra prática para achar erros:** 4xx = o problema está **no pedido** (confira chave, endereço, JSON);
> 5xx = o problema está **na API** (leia o erro no terminal onde ela está rodando).

---

## 2. Como ligar

```powershell
.\.venv\Scripts\uvicorn.exe api:app --port 8000
```

Ou dê dois cliques em **Abrir API.bat**. Depois abra **http://127.0.0.1:8000/docs**: é a documentação
interativa (Swagger) que o FastAPI gera sozinho a partir do código. Dá para testar todas as rotas por lá.

- **Uvicorn** é o servidor: fica "escutando" a porta 8000 e entrega cada pedido para o FastAPI.
- Ele escuta só em `127.0.0.1` (este computador): ninguém da rede consegue chamar a API.

### A chave de acesso

Na primeira vez que a API liga, ela cria o arquivo **`.api_chave`** na pasta do projeto, com uma chave
aleatória. Toda rota (menos `/saude`) exige essa chave no cabeçalho `X-API-Key`.

- O arquivo está no `.gitignore`: **nunca vai para o GitHub**.
- Para trocar a chave, apague o arquivo e ligue a API de novo.
- No Swagger: botão **Authorize** → cole a chave.

---

## 3. Rotas

| Método | Rota | O que faz |
|---|---|---|
| GET | `/saude` | A API está no ar? (sem chave) |
| GET | `/lancamentos` | Lista lançamentos. Filtros: `inicio`, `fim` (AAAA-MM-DD), `tipo`, `categoria`, `limite` |
| GET | `/lancamentos/{id}` | Um lançamento |
| POST | `/lancamentos` | Cria um lançamento (JSON no corpo) |
| DELETE | `/lancamentos/{id}` | Exclui um lançamento |
| GET | `/resumo?mes=AAAA-MM` | Receitas, despesas, saldo, % economizada, gastos por categoria e o mês anterior |
| GET | `/orcamento?mes=AAAA-MM` | Gasto × limite de cada categoria (`ok`, `atencao`, `estourou`) |
| GET | `/contas-fixas?mes=AAAA-MM` | Contas fixas do mês e a situação de cada uma |
| GET | `/metas` | Progresso, ritmo e previsão de cada meta |
| GET | `/alertas` | Tudo o que pede atenção agora (orçamento, contas, metas) — pensada para o n8n |

Sem `mes`, vale o mês atual.

### Exemplo de corpo para criar um lançamento

```json
{
  "data": "2026-11-27T12:30:00",
  "descricao": "Mercado",
  "categoria": "Alimentação",
  "valor": 85.90,
  "tipo": "despesa"
}
```

`data` é opcional (vazio = agora). Se a categoria não combinar com o tipo (ex.: "Salário" numa despesa),
a resposta é **422** com a explicação, e nada é gravado.

### Exemplo de resposta de `/alertas`

```json
[
  {"tipo": "orcamento", "nivel": "alerta", "mensagem": "Lazer passou do limite: R$ 294.09 de R$ 200.00"},
  {"tipo": "conta", "nivel": "aviso", "mensagem": "Internet fibra vence em 1 dia(s) (R$ 99.90)"}
]
```

---

## 4. Testando de três jeitos

### a) Swagger (navegador)
http://127.0.0.1:8000/docs → **Authorize** → escolha uma rota → **Try it out** → **Execute**.

### b) PowerShell
```powershell
$h = @{ 'X-API-Key' = (Get-Content .api_chave -Raw).Trim() }
Invoke-RestMethod http://127.0.0.1:8000/resumo -Headers $h
Invoke-RestMethod http://127.0.0.1:8000/lancamentos -Method Post -Headers $h -ContentType 'application/json' `
  -Body '{"descricao":"Pão","categoria":"Alimentação","valor":12.5,"tipo":"despesa"}'
```

### c) Postman
1. **Import** → escolha [`postman/Financas API.postman_collection.json`](postman/Financas%20API.postman_collection.json).
2. Na coleção, aba **Variables**: preencha `api_key` com o conteúdo do arquivo `.api_chave`
   (a coleção já vem com `base_url = http://127.0.0.1:8000`).
3. Rode **Saúde** primeiro; depois as outras. A chave vai sozinha em todos os pedidos.

---

## 5. Como o código está organizado (`api.py`)

| Peça | O que faz |
|---|---|
| `class LancamentoNovo(BaseModel)` | **Pydantic**: descreve o JSON esperado. O FastAPI valida sozinho tipos, `valor > 0`, tamanho do texto... e responde 422 se algo estiver errado |
| `@model_validator` | Validação que olha dois campos juntos (categoria × tipo) |
| `Depends(sessao)` | **Injeção de dependência**: cada pedido ganha a sua conexão com o banco, fechada no fim |
| `APIRouter(dependencies=[Depends(exigir_chave)])` | Todas as rotas do roteador passam pela checagem da chave, sem repetir código |
| `secrets.compare_digest` | Compara a chave em tempo constante (não dá para adivinhá-la medindo o tempo das respostas) |
| `response_model=...` | Diz o formato da resposta: filtra o que sai e alimenta a documentação |
| `HTTPException(404, ...)` | Devolve um erro com o código certo e uma mensagem clara |

---

## 6. Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| "Não é possível conectar ao servidor remoto" | A API não está ligada | Rode o comando da seção 2 |
| 401 | Chave ausente, errada ou com espaço/enter no fim | Copie de novo do `.api_chave` |
| 422 | JSON com campo errado | Leia o `detail` da resposta: ele diz qual campo e por quê |
| 404 em `/docs` | Endereço digitado errado | É `/docs`, sem barra no fim |
| Porta em uso (`[Errno 10048]`) | A API já está aberta em outra janela | Feche a outra ou use `--port 8001` |
