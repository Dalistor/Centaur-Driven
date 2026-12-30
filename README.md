# Centaur

**Um assistente de programação para o terminal, que trabalha com você dentro da pasta do seu projeto.**

Você descreve o que quer; a IA lê o código, propõe, edita arquivos, roda testes e mostra o que fez. Para trabalhos maiores, o Centaur organiza o pedido em planos que você aprova antes da execução. Funciona com a sua conta do **Claude**, do **Codex** ou com uma chave do **OpenRouter**.

![Abertura do Centaur](docs/images/cli-native-welcome.svg)

**Neste guia:** [O que você precisa](#o-que-você-precisa) · [Windows](#windows) · [Linux](#linux) · [macOS](#macos) · [Conectar a IA](#conectar-a-ia) · [Primeiro uso](#primeiro-uso) · [Comandos](#comandos-e-skills) · [Permissões](#permissões) · [Atualizar](#atualizar) · [Problemas comuns](#problemas-comuns)

## O que você precisa

- **Windows 10/11, Linux ou macOS.** No Windows, o Centaur roda dentro do WSL, o Linux oficial da Microsoft para Windows.
- **Uma destas contas de IA:**

| Opção | O que é necessário |
| --- | --- |
| **Claude** | [Claude Code](https://code.claude.com/docs/en/setup) instalado e uma conta com acesso a ele |
| **Codex** | [Codex CLI](https://developers.openai.com/codex/cli) instalado e uma conta com acesso a ele |
| **OpenRouter** | Uma [chave de API](https://openrouter.ai/settings/keys); não precisa instalar mais nada |

O Centaur não cobra nada, mas o uso da IA segue os preços e limites da conta escolhida.

## Instalação

Escolha o seu sistema. Os comandos podem ser copiados e colados no terminal, um bloco por vez.

### Windows

**1. Instale o WSL.** Clique com o botão direito no menu Iniciar, abra o **Terminal (Administrador)** ou o **PowerShell (Administrador)** e execute:

```powershell
wsl --install
```

**2. Reinicie o computador.** Depois, abra o aplicativo **Ubuntu** no menu Iniciar. Na primeira vez, ele pede para criar um usuário e uma senha. A senha não aparece enquanto você digita; isso é normal.

**3. Dentro do Ubuntu**, prepare o sistema:

```bash
sudo apt update && sudo apt install -y curl git
```

**4. Instale o uv**, a ferramenta que instala o Centaur (ela também baixa o Python, se faltar):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**5. Feche e abra o Ubuntu** e instale o Centaur:

```bash
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | sh
```

**6. Confira:**

```bash
centaur --version
```

Dicas para Windows:

- Use sempre o **Ubuntu** para abrir o Centaur, não o PowerShell nem o Prompt de Comando.
- O Claude Code e o Codex também precisam ser instalados **dentro do Ubuntu**, mesmo que você já os tenha no Windows.
- Prefira guardar os projetos na pasta do Ubuntu (`~/projetos`), onde tudo é mais rápido. Os arquivos do Windows ficam em `/mnt/c/Users/SeuUsuario/`.
- Para abrir a pasta atual do Ubuntu no Explorador de Arquivos, execute `explorer.exe .`

O Centaur é testado automaticamente em Linux e macOS. O WSL usa a versão Linux, mas não faz parte desses testes.

### Linux

**1. Instale o `curl` e o Git**, se ainda não tiver:

```bash
# Ubuntu, Debian, Linux Mint, Pop!_OS
sudo apt update && sudo apt install -y curl git

# Fedora
sudo dnf install -y curl git

# Arch, Manjaro
sudo pacman -S --needed curl git
```

**2. Instale o uv**, a ferramenta que instala o Centaur (ela também baixa o Python, se faltar):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**3. Feche e abra o terminal** e instale o Centaur:

```bash
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | sh
```

**4. Confira:**

```bash
centaur --version
```

Já usa `pipx`? Pule o passo 2: sem o uv, o instalador usa o pipx.

### macOS

**1. Abra o Terminal** (Cmd+Espaço, digite `Terminal`, Enter). O `curl` já vem instalado. Para ter o Git, execute e confirme na janela que aparecer:

```bash
xcode-select --install
```

**2. Instale o uv**, a ferramenta que instala o Centaur (ela também baixa o Python, se faltar):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**3. Feche e abra o Terminal** e instale o Centaur:

```bash
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | sh
```

**4. Confira:**

```bash
centaur --version
```

### O que o instalador faz

Ele baixa a versão mais recente deste repositório, confere se o arquivo está íntegro e instala em um ambiente separado, sem `sudo` e sem mexer no Python do sistema. Também instala dois complementos usados por algumas skills: o Graphify (mapa do código) e o ai-memory (memória entre conversas).

Para mudar esse comportamento, coloque as opções antes do `sh`:

```bash
# Com suporte a imagens e capturas de tela
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | CENTAUR_EXTRAS=attachments sh

# Sem os complementos
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | CENTAUR_COMPANIONS=none sh
```

| Opção | Para que serve |
| --- | --- |
| `CENTAUR_EXTRAS=attachments` | Colar imagens e capturar a tela |
| `CENTAUR_EXTRAS=attachments,computer` | O mesmo, mais o controle do computador pela IA |
| `CENTAUR_COMPANIONS=none` | Não instalar Graphify e ai-memory |
| `CENTAUR_INSTALLER=pipx` | Usar pipx mesmo com o uv instalado |
| `CENTAUR_VERSION=1.15.0` | Instalar uma versão específica |

## Conectar a IA

Faça só o passo da opção que você vai usar.

**Claude**, com o Claude Code instalado:

```bash
claude auth login
```

**Codex**, com o Codex CLI instalado:

```bash
codex login
```

**OpenRouter:** não precisa fazer nada agora. Na primeira abertura, o Centaur pede a chave em um campo oculto e a guarda só no seu computador. Para trocá-la depois: `centaur --configure-key`.

## Primeiro uso

**1. Entre na pasta do seu projeto e abra o Centaur:**

```bash
cd ~/projetos/meu-projeto
centaur .
```

**2. Responda às escolhas iniciais.** Use ↑/↓ e Enter; Esc volta.

| Escolha | Na dúvida |
| --- | --- |
| Backend | A conta que você conectou: Claude, Codex ou OpenRouter |
| Modelo padrão | Padrão do provedor |
| Effort (esforço de raciocínio) | O padrão; valores maiores pensam mais e gastam mais |
| Permissões | **Pedir aprovação**, para conferir cada alteração |
| Velocidade | Padrão |

As escolhas ficam salvas para essa pasta. Para mudar depois, digite `/config` na conversa.

![Escolhas iniciais](docs/images/cli-native-startup.svg)

**3. Escreva o que você quer e pressione Enter.** Alguns exemplos:

```text
Explique como este projeto está organizado.
O botão de salvar não funciona quando o nome tem acento. Descubra a causa e corrija.
Crie testes para o cálculo de frete.
```

**4. Aprove ou recuse** cada alteração: `y` permite e `n` recusa.

Você pode escrever enquanto a IA trabalha: a mensagem é entregue entre uma etapa e outra. **Ctrl+C** interrompe, e `/rewind` desfaz as alterações de arquivo do último turno.

![Conversa no Centaur](docs/cli-conversation.png)

### Para entregas maiores

Quando o pedido é grande, planeje antes de executar:

1. **`$start-project`** prepara a pasta, uma única vez.
2. **`$spec quero um cadastro de clientes com busca`** cria o plano e tira as dúvidas com você.
3. **`/contracts`** abre o plano em linguagem simples. Leia e pressione `A` para aprovar.
4. **`$run`** executa o plano aprovado, dividindo o trabalho entre subagentes quando ajuda.
5. **`$check`** responde como está o andamento.

Sem a sua aprovação, o plano não é executado.

## Comandos e skills

O primeiro caractere diz o que acontece:

- **`/`** é um comando do Centaur. Roda na hora, sem usar a IA.
- **`$`** é uma skill, uma instrução pronta que vai para a IA junto com a sua mensagem.
- **`@`** é uma skill adicional, instalada só no seu projeto.

Digite `/` ou `$` para ver a lista e `/help` para a ajuda completa.

### Comandos mais usados

| Comando | O que faz |
| --- | --- |
| `/help` | Mostra comandos, atalhos e skills |
| `/new` · `/chats` | Abre uma conversa nova · lista as anteriores |
| `/config` | Troca backend, modelo, esforço, permissões ou velocidade |
| `/goal <condição>` | Trabalha sozinho até a condição ser comprovada, como `/goal os testes passam` |
| `/contracts` | Lê e aprova planos |
| `/rewind` | Desfaz as alterações de arquivo do último turno |
| `/retry` | Retoma um turno que falhou |
| `/compact` | Resume a conversa longa para liberar espaço |
| `/credits` · `/status` | Mostra uso e saldo · mostra o andamento dos planos |
| `/upgrade` | Instala a versão nova do Centaur |
| `/quit` | Sai |

As conversas são apagadas **64 horas depois de criadas**. Guarde fora delas o que quiser manter.

### Skills

| Skill | Quando usar |
| --- | --- |
| `$start-project` | Preparar um projeto para trabalhar com o Centaur |
| `$roadmap` | Planejar as grandes etapas de um sistema |
| `$spec` | Planejar uma entrega |
| `$run` | Executar um plano aprovado |
| `$check` | Perguntar sobre o projeto e o andamento |
| `$implement` | Fazer uma mudança pontual |
| `$tdd` | Fazer uma mudança guiada por testes |
| `$security` | Procurar problemas de segurança |
| `$ops` | Preparar publicação, monitoramento e backups |
| `$update` | Atualizar a documentação e a pasta `.centaur/` do projeto |
| `$skill` · `$mcp` | Instalar uma skill do GitHub · usar um servidor MCP |
| `$graphify` | Criar um mapa das relações do código |

### Atalhos

| Tecla | O que faz |
| --- | --- |
| Enter | Envia a mensagem |
| Alt+Enter, Ctrl+J ou Shift+Enter | Pula uma linha (Shift+Enter depende do terminal) |
| ↑ / ↓ | Recupera mensagens anteriores |
| PgUp / PgDn ou roda do mouse | Rola a conversa |
| Ctrl+C | Interrompe a IA |
| Ctrl+O | Mostra ou oculta os detalhes das ações |
| Shift+← e depois Tab | Mostra conversas e subagentes |
| Ctrl+V · Ctrl+S | Cola imagem ou arquivo · captura a tela |
| Peça "copie isso" | A IA coloca o texto no clipboard, pronto para colar |
| Ctrl+Q | Sai |

## Permissões

| Modo | O que a IA pode fazer sem perguntar |
| --- | --- |
| **Pedir aprovação** (padrão) | Só ler |
| **Automático · baixo risco** | Ler, fazer edições comuns no projeto e rodar consultas conhecidas |
| **Sem perguntar** | Tudo o que o seu usuário pode fazer, inclusive fora do projeto |

Comece por **Pedir aprovação**. Use **Sem perguntar** apenas em ambientes que você possa perder ou restaurar: esse modo não isola os comandos.

As mensagens e os arquivos que a IA consulta são enviados ao provedor escolhido. A chave do OpenRouter fica em `~/.config/centaur/`, protegida por permissão de arquivo, mas sem criptografia.

## Atualizar

O canto superior direito mostra a versão em uso. Quando existe uma nova, aparece assim:

```text
v1.14.1 → 1.15.0 · /upgrade
```

Digite `/upgrade`. O Centaur instala a versão nova e fecha; é só abrir de novo. Na 1.14.0, o comando ainda se chama `$upgrade`.

**Está em uma versão anterior à 1.14.0?** O `/upgrade` ainda não existe nela. Execute uma última vez o comando de instalação:

```bash
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | sh
```

Se você instalou com pipx e também tem o uv, troque `sh` por `CENTAUR_INSTALLER=pipx sh`. Se usa imagens ou controle do computador, inclua também `CENTAUR_EXTRAS`, como na [tabela de opções](#o-que-o-instalador-faz).

Para não consultar versões novas automaticamente, defina `CENTAUR_UPDATE_CHECK=off`.

## Desinstalar

```bash
uv tool uninstall centaur-cli    # se instalou com uv
pipx uninstall centaur-cli       # se instalou com pipx
```

As preferências ficam em `~/.config/centaur/` e os dados de cada projeto na pasta `.centaur/` dele. Antes de apagar uma `.centaur/`, lembre que ela contém planos, contratos e conversas.

## Problemas comuns

| O que aparece | O que fazer |
| --- | --- |
| `centaur: command not found` | Feche e abra o terminal. Se continuar, execute `uv tool update-shell` (ou `pipx ensurepath`) e abra de novo. |
| "instale o uv ou o pipx" | Instale o uv, reabra o terminal e repita a instalação. |
| "o Centaur CLI roda em Linux e macOS" no Windows | Você está fora do WSL. Abra o Ubuntu e execute lá. |
| `claude` ou `codex` não encontrado | Instale o programa e entre na conta. No Windows, faça isso dentro do Ubuntu. |
| "Amplie o terminal" | A janela precisa de pelo menos 40 colunas por 12 linhas. |
| Shift+Enter envia em vez de pular linha | Seu terminal não diferencia as teclas. Use Alt+Enter ou Ctrl+J. |
| Não consigo selecionar o texto | Arraste com o mouse. Se os cliques estiverem ativos, use Shift+arraste ou F6. |
| Ctrl+V não cola imagem | Instale com `CENTAUR_EXTRAS=attachments`. No Linux, instale também `wl-clipboard` (Wayland) ou `xclip` (X11). |
| O turno falhou | Leia o erro na conversa e use `/retry` para continuar. |
| Parece travado | Digite `/diagnose` para ver em que etapa está. |

Não resolveu? [Abra uma issue](https://github.com/Dalistor/Centaur-Driven/issues) com o seu sistema, o resultado de `centaur --version` e a mensagem de erro. Não inclua chaves nem dados privados.

## Saiba mais

- [Referência completa](docs/referencia.md): todos os recursos, variáveis e limites
- [Permissões](docs/permissions.md) e [controle do computador](docs/computer-use.md)
- [Novidades de cada versão](CHANGELOG.md)
- Para quem desenvolve o Centaur: [desenvolvimento local](docs/referencia.md#desenvolvimento-local), [publicação](docs/publishing.md), [visual](DESIGN.md) e [comportamentos](UX-CONTRACT.md)
