# Como usar o painel no celular

O painel continua rodando no seu computador, e os dados não saem dele.
O celular se conecta ao computador por uma rede privada (Tailscale), que funciona
de qualquer lugar (4G, Wi-Fi da rua, etc.) e que só os seus aparelhos enxergam.

| Onde você abre | Modo | O que dá para fazer |
|---|---|---|
| No computador (`localhost:8501`) | Administração | Tudo: importar extrato, editar, excluir, regras |
| No celular, pelo Tailscale | Usuário (com senha) | Ver totais, gráficos e lista; lançar gastos e receitas |
| Qualquer outro aparelho | — | Recusado |

## Configuração (uma vez só)

### 1. Criar a senha do celular
No computador, dentro da pasta do projeto:

```powershell
.\.venv\Scripts\python.exe definir_senha.py
```

Use pelo menos 8 caracteres. A senha não fica salva em texto, só um código
derivado dela, no arquivo `.streamlit/secrets.toml`. Para trocar a senha, rode o mesmo comando de novo.

### 2. Instalar o Tailscale no computador
1. Baixe em https://tailscale.com/download/windows e instale.
2. Entre com uma conta (Google, Microsoft ou Apple). Use **a mesma conta** no celular.

### 3. Instalar o Tailscale no celular
1. Instale o app **Tailscale** pela Play Store ou App Store.
2. Entre com a mesma conta e ative a conexão.

### 4. Descobrir o endereço do computador
No app Tailscale do celular (ou no ícone do Tailscale no computador), veja o nome
ou o IP do computador. O IP começa com `100.`, por exemplo `100.101.102.103`.

### 5. Liberar no firewall do Windows
Na primeira vez que o painel rodar, o Windows pode perguntar se o Python pode usar a rede.
Clique em **Permitir** para **redes privadas**.

## No dia a dia

1. No computador, abra o painel:

   ```powershell
   .\.venv\Scripts\streamlit.exe run dashboard.py
   ```

2. No celular, com o Tailscale ligado, abra no navegador:
   `http://100.x.x.x:8501`, trocando pelo IP do passo 4.
   Dica: salve na tela inicial (no menu do navegador, "Adicionar à tela inicial") para abrir como um app.
3. Digite a senha.

**Observações:**
- O computador precisa estar **ligado e com o painel aberto**. Se ele hibernar, o celular perde o acesso.
- No celular, os valores começam **ocultos** (R$ ••••). Toque em "🙈 Ocultar valores" para mostrar.
- Se fechar a aba ou recarregar a página, o celular pede a senha de novo.
- Depois de 5 senhas erradas, o acesso fica bloqueado por 5 minutos.
- Outros aparelhos no Wi-Fi da sua casa, mesmo sabendo o endereço, são recusados.
