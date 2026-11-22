# Como lançar gastos com o computador desligado

Você anota o gasto num **Formulário Google** pelo celular. Ele funciona sempre, mesmo com o computador
desligado. As respostas ficam numa **planilha Google**. Quando o computador liga e o painel abre, o
painel lê essa planilha e cria os lançamentos sozinho, sem repetir os que já trouxe.

Configuração: uma vez só, uns 10 minutos. Faça no computador, no navegador, com a sua conta Google.

## 1. Criar o formulário

1. Abra https://forms.google.com e clique em **+ (Formulário em branco)**.
2. Dê um nome, por exemplo **Lançar gasto**.
3. Crie as perguntas abaixo. **Os títulos precisam ser exatamente estes**, porque é por eles que o
   painel encontra cada informação:

| Título da pergunta | Tipo da pergunta | Obrigatória? | Opções |
|---|---|---|---|
| **Descrição** | Resposta curta | Sim | |
| **Valor** | Resposta curta | Sim | |
| **Tipo** | Múltipla escolha | Sim | `Despesa` e `Receita` |
| **Categoria** | Lista suspensa | Não | as categorias abaixo |
| **Data do gasto** | Data | Não | |

Categorias para a lista suspensa (pode colocar só as que você usa):
`Alimentação`, `Moradia`, `Transporte`, `Lazer`, `Saúde`, `Assinaturas`, `Dívidas`, `Outros`,
`Salário`, `Renda extra`, `Rendimentos`, `Reembolso`, `Outras receitas`.

Como o painel usa cada campo:
- **Valor:** pode digitar `45,90` ou `45.90`.
- **Categoria:** se ficar em branco, o painel escolhe sozinho pelas regras que já aprendeu com as suas
  correções, ou pelas palavras-chave.
- **Data do gasto:** se ficar em branco, vale o dia em que você enviou a resposta.

## 2. Ligar o formulário a uma planilha

1. No formulário, vá na aba **Respostas** e clique em **Vincular ao Planilhas**.
2. Escolha **Criar uma nova planilha** e confirme. A planilha abre numa nova aba.

## 3. Publicar a planilha como CSV

1. Na planilha, vá em **Arquivo → Compartilhar → Publicar na Web**.
2. Na primeira lista, escolha a aba das respostas (algo como **Respostas ao formulário 1**).
3. Na segunda lista, escolha **Valores separados por vírgula (.csv)**.
4. Clique em **Publicar** e confirme.
5. **Copie o link** que aparece. Ele começa com `https://docs.google.com/spreadsheets/d/e/`.
   Se você publicou como "Página da web" em vez de CSV, não tem problema: o painel converte o link
   sozinho. Só não serve o link da barra de endereço da planilha (o que termina com `/edit`).

## 4. Colar o link no painel

1. No computador, abra o painel e vá em **Orçamento e regras → Lançar com o computador desligado**.
2. Cole o link e clique em **Salvar link**. O painel já testa a leitura e traz o que houver na planilha.

O link fica salvo só neste computador (`.streamlit/formulario.json`) e não vai para o Git.

## 5. Deixar o formulário à mão no celular

1. No formulário, clique em **Enviar → ícone de link (🔗)** e copie o link.
2. Mande esse link para você mesmo (WhatsApp, e-mail) e abra no celular.
3. Salve na tela inicial:
   - **Android (Chrome):** menu **⋮ → Adicionar à tela inicial**.
   - **iPhone (Safari):** **Compartilhar → Adicionar à Tela de Início**.

## No dia a dia

- Gastou? Abra o atalho, preencha e envie. Leva uns 10 segundos.
- Quando o painel abrir no computador, aparece o aviso
  "X lançamento(s) do formulário do celular adicionado(s)".
  Com o painel já aberto, ele confere a planilha a cada 5 minutos.
  Para buscar na hora, use **Sincronizar agora** em Orçamento e regras.
- Errou algo no formulário? Corrija pelo painel, em **Lançamentos**. Mexer na planilha depois que o
  painel já trouxe a resposta não muda nada no painel, e editar uma resposta pode fazer ela ser trazida
  de novo como um lançamento novo.

## Quando importar o extrato do banco

A mesma compra pode aparecer duas vezes: "mercado" que você lançou pelo celular e "SUPERMERCADO ASSAI"
no extrato. Na revisão da importação, o painel **desmarca e avisa** os lançamentos do extrato com o
**mesmo valor** de algo que você já lançou, com data até 2 dias de diferença. Confira e marque só o que
for compra nova.

## Privacidade

- As respostas ficam na sua conta Google.
- O link publicado em CSV permite que **qualquer pessoa com o link** veja as respostas (descrição, valor,
  tipo, categoria). Ele é longo e impossível de adivinhar, mas **não compartilhe esse link**.
- Se o link vazar, despublique a planilha (**Arquivo → Compartilhar → Publicar na Web → Interromper
  publicação**), publique de novo e cole o link novo no painel.
- O link do **formulário** (o do passo 5) pode ser compartilhado sem problema: ele só deixa enviar
  respostas, não ver as respostas.
