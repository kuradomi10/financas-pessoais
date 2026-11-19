# Como usar o painel no celular

O painel continua rodando no seu computador, e os dados não saem dele.
O celular pode abrir o painel de dois jeitos, sempre com senha:

| Onde você abre | Modo | O que dá para fazer |
|---|---|---|
| No computador (`localhost:8501`) | Administração (sem senha) | Tudo: importar extrato, editar, excluir, orçamento e regras |
| No celular, no **Wi-Fi de casa** | Usuário (com senha) | Ver totais, gráficos e lista; lançar gastos e receitas |
| No celular, **fora de casa**, pelo Tailscale | Usuário (com senha) | O mesmo |
| Qualquer outro endereço (internet, outras VPNs) | — | Recusado |

## Primeiro passo: criar a senha
No computador, dentro da pasta do projeto:

```powershell
.\.venv\Scripts\python.exe definir_senha.py
```

Use pelo menos 8 caracteres. A senha não fica salva em texto, só um código
derivado dela, no arquivo `.streamlit/secrets.toml`. Para trocar a senha, rode o mesmo comando de novo
e reinicie o painel.

## Em casa (Wi-Fi)

O celular só entra pelo Wi-Fi quando o computador está conectado na **rede da sua casa**.
Em qualquer outra rede (trabalho, faculdade, café), aparelhos do Wi-Fi são recusados e o celular
só entra pelo Tailscale. Assim, ninguém de uma rede pública chega nem na tela de senha.

**Uma vez só, marque a rede de casa:** com o computador em casa, abra o painel, vá em
**Orçamento e regras → Acesso pelo celular** e clique em **Marcar "nome da rede" como a rede da minha casa**
(ou digite o nome do Wi-Fi). Para desfazer, use **Esquecer a rede de casa**.

Depois disso:

1. No computador, abra o painel:

   ```powershell
   .\.venv\Scripts\streamlit.exe run dashboard.py
   ```

2. Na barra lateral do painel no computador aparece o endereço para o celular, algo como
   **`http://192.168.0.137:8501`**.
3. No celular, **conectado no mesmo Wi-Fi**, abra esse endereço no navegador e digite a senha.

Dica: salve na tela inicial (no menu do navegador, "Adicionar à tela inicial") para abrir como um app.

**Se o celular não conseguir abrir** (a página fica carregando e dá erro), é o firewall do Windows
bloqueando. Veja "Liberar no firewall do Windows" mais abaixo.

**O endereço pode mudar:** o roteador às vezes troca o número do computador (por exemplo, depois de
reiniciar). Se parar de funcionar, confira de novo o endereço na barra lateral do painel.

## Fora de casa (Tailscale)

Funciona de qualquer lugar (4G, Wi-Fi da rua etc.), por uma rede particular e criptografada
que só os seus aparelhos enxergam.

1. **No computador:** baixe em https://tailscale.com/download/windows, instale e entre com uma conta
   (Google, Microsoft ou Apple).
2. **No celular:** instale o app **Tailscale** (Play Store ou App Store), entre com **a mesma conta**
   e ative a conexão.
3. No app Tailscale, veja o IP do computador. Ele começa com `100.`, por exemplo `100.101.102.103`.
4. No celular, com o Tailscale ligado, abra `http://100.x.x.x:8501` (trocando pelo IP do passo 3)
   e digite a senha.

## Liberar no firewall do Windows

Na primeira vez que o painel rodar, o Windows pode perguntar se o Python pode usar a rede:
clique em **Permitir** marcando **Redes privadas**.

Se a pergunta não apareceu, ou se você clicou em "Cancelar":
1. Abra **Configurações → Rede e Internet → Wi-Fi** (ou Ethernet) → clique na sua rede e escolha
   o perfil **Rede privada** (só faça isso na rede da sua casa).
2. Abra **Firewall do Windows Defender → Permitir um aplicativo pelo firewall** e marque
   **Python** na coluna **Privada**.

## Bom saber
- O computador precisa estar **ligado e com o painel aberto**. Se ele hibernar, o celular perde o acesso.
- No celular, os valores começam **ocultos** (R$ ••••). Toque em "Ocultar valores" para mostrar.
- Se fechar a aba ou recarregar a página, o celular pede a senha de novo.
- Depois de 5 senhas erradas, o acesso fica bloqueado por 5 minutos.
- No Wi-Fi de casa, qualquer aparelho conectado consegue chegar até a tela de senha (visitas, TV etc.),
  mas sem a senha não vê nada. Use uma senha que ninguém da casa adivinhe.
- Computador ligado por **cabo** em casa: o painel não consegue ver o nome do Wi-Fi e trata como
  "fora de casa". Nesse caso, use o Tailscale no celular.
- Para voltar a aceitar só o Tailscale, clique em **Esquecer a rede de casa**.
