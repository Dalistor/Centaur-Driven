# Centaur CLI

Assistente de programação para o terminal, que trabalha dentro da pasta do seu projeto com
**Claude, Codex ou OpenRouter**. Você define o que quer e aprova os planos; a IA lê o código,
edita, testa e mostra as evidências.

## Instalação

Linux, macOS e Windows (dentro do WSL). Requer `curl` e [uv](https://docs.astral.sh/uv/) ou
[pipx](https://pipx.pypa.io):

```bash
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | sh
centaur --version
```

O [guia completo](https://github.com/Dalistor/Centaur-Driven#instalação) tem o passo a passo de
cada sistema, a conexão com a IA e a solução de problemas comuns.

## Uso

```bash
cd meu-projeto
centaur .
```

Na primeira abertura, escolha backend, modelo, esforço, permissões e velocidade. Depois, escreva
o que você quer e pressione Enter. `/help` mostra comandos, atalhos e skills.

- `/` são comandos locais, como `/config`, `/chats`, `/goal` e `/rewind`.
- `$` são skills enviadas à IA, como `$spec`, `$run`, `$check` e `$implement`.
- `$upgrade` instala a versão nova do Centaur, avisada no cabeçalho.

O modo padrão pede aprovação para gravações e comandos. O modo "Sem perguntar" executa com as
permissões do seu usuário, sem isolamento. Mensagens e arquivos consultados são enviados ao
provedor escolhido, com os custos e limites da sua conta.

## Extras

| Extra | Para que serve |
| --- | --- |
| `attachments` | Colar imagens e capturar a tela |
| `computer` | Controle do computador pela IA, com autorização por conversa |

```bash
curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | CENTAUR_EXTRAS=attachments sh
```

[Guia](https://github.com/Dalistor/Centaur-Driven#readme)
· [Referência completa](https://github.com/Dalistor/Centaur-Driven/blob/main/docs/referencia.md)
· [Reportar problema](https://github.com/Dalistor/Centaur-Driven/issues)
