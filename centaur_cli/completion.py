"""Seleção de skills e comandos locais no token que está sendo digitado."""

import difflib
import re

from . import skill_catalog

TOKEN = re.compile(r'(?<!\S)([$@/])([\w.-]*)$')
# Fonte única dos comandos locais: autocomplete, /help e reconhecimento usam esta tabela.
# nome: (argumentos, o que faz). Atendem por /nome, e $nome continua aceito; DOLLAR_COMMANDS, só por $nome.
COMMANDS = {
    'help': ('', 'Mostrar esta ajuda: comandos, atalhos e skills'),
    'new': ('', 'Abrir um chat novo'),
    'chats': ('', 'Listar e retomar chats (Shift+←)'),
    'agents': ('', 'Ver chats e subagentes; X interrompe o subagente selecionado'),
    'contracts': ('', 'Ler e aprovar contratos, roadmaps e specs; pedir edição'),
    'rename': ('[título]', 'Renomear o chat atual'),
    'retry': ('', 'Retomar o turno que falhou ou foi pausado'),
    'rewind': ('', 'Desfazer as alterações de arquivo do último turno'),
    'compact': ('', 'Resumir o contexto antigo, preservando o histórico'),
    'goal': ('<condição|clear|resume>', 'Meta: a IA segue trabalhando até um avaliador confirmar a condição'),
    'status': ('[--ai]', 'Árvore das specs; --ai analisa evidências e recomenda'),
    'config': ('[backend] [modelo] …', 'Consultar ou trocar backend e modelo'),
    'credits': ('[configure]', 'Uso e créditos; configure cadastra a chave de saldo'),
    'allow': ('<comando>', 'Liberar um comando de shell sem confirmação nesta pasta'),
    'revoke': ('<comando|número>', 'Retirar uma liberação'),
    'attachments': ('', 'Listar os anexos pendentes'),
    'detach': ('<número|all>', 'Remover um anexo pendente ou todos'),
    'computer': ('[pause|resume|revoke]', 'Controle do computador neste chat'),
    'diagnose': ('[clear]', 'Diagnóstico local da execução, inclusive durante a espera'),
    'wide': ('', 'Alternar a conversa entre coluna de leitura e largura do terminal'),
    'upgrade': ('', 'Instalar a versão nova do Centaur ($update cuida da documentação da pasta)'),
    'quit': ('', 'Sair do Centaur'),
}
LOCAL_COMMANDS = tuple(COMMANDS)
# Comandos que já completavam com $ antes de / valer para todos: o hábito continua funcionando, mas o
# autocomplete troca o $ por / no início da mensagem, para ficar claro que é comando local, não skill.
LEGACY_DOLLAR = ('agents', 'allow', 'attachments', 'detach', 'compact', 'computer', 'config', 'credits', 'diagnose', 'status')
# Comandos que só existem com $.
DOLLAR_COMMANDS = ('upgrade',)
# Pedem argumento: Enter no autocomplete só insere o nome.
NEEDS_ARGUMENT = ('goal',)
PREFIXES = {
    '/': ('Comandos do Centaur (/)', 'executam aqui, sem chamar a IA'),
    '$': ('Skills Centaur ($)', 'vão para a IA junto com a mensagem'),
    '@': ('Skills do projeto (@)', '.centaur/skills, vão para a IA'),
}
SHORTCUTS = (
    ('Enter', 'enviar; durante a execução, orientar o agente'),
    ('Shift+Enter · Alt+Enter · Ctrl+J · \\ + Enter', 'nova linha (Shift+Enter só onde o terminal o distingue)'),
    ('↑ / ↓', 'prompts anteriores'),
    ('PgUp / PgDn · roda', 'rolar a conversa'),
    ('Ctrl+C', 'interromper o turno e os subagentes'),
    ('Ctrl+O', 'mostrar ou ocultar detalhes das ações'),
    ('Shift+← · Tab no menu', 'chats · alternar chats/agentes'),
    ('Ctrl+V · Ctrl+S', 'colar imagem · capturar a tela'),
    ('F5 · F6', 'repetir a abertura · alternar cliques do mouse'),
    ('/nome', 'comando do Centaur: roda aqui, sem chamar a IA'),
    ('$nome · @nome', 'skill: instrução enviada à IA com a mensagem (Centaur · projeto)'),
)


def command_prefix(name):
    return '$' if name in DOLLAR_COMMANDS else '/'


def canonical(command):
    """`$nome` de um comando local vira `/nome`; skills e texto comum passam intactos."""
    head = command.split(maxsplit=1)[0] if command.strip() else ''
    if head[:1] == '$' and head[1:] in COMMANDS and head[1:] not in DOLLAR_COMMANDS:
        return '/' + command[1:]
    return command


def unknown_command(command):
    """Mensagem para `/algo` que não é comando nem caminho; None quando não se aplica."""
    if not re.fullmatch(r'/[a-z][a-z-]*', command) or command[1:] in COMMANDS and command[1:] not in DOLLAR_COMMANDS:
        return None
    if command[1:] in skill_catalog.names():
        return f'{command} não é um comando · você quis dizer ${command[1:]}? Skills usam $.'
    close = difflib.get_close_matches(command[1:], COMMANDS, n=1, cutoff=.6)
    return (f'Comando desconhecido: {command} · ' + (f'você quis dizer {command_prefix(close[0])}{close[0]}? · ' if close else '')
            + '/help lista os comandos.')


def help_text(root):
    width = max(len(name) + len(arguments) for name, (arguments, _) in COMMANDS.items()) + 3
    lines = ['Ajuda do Centaur · /help de novo fecha', '',
             '/ = comando do Centaur (roda aqui, sem IA) · $ = skill do Centaur (vai para a IA) · @ = skill do projeto', '',
             'Comandos locais (não vão para o modelo)']
    for name, (arguments, description) in COMMANDS.items():
        lines.append(f'  {(command_prefix(name) + name + " " + arguments).ljust(width)} {description}')
    lines += ['', 'Atalhos']
    span = max(len(keys) for keys, _ in SHORTCUTS)
    lines += [f'  {keys.ljust(span)}  {action}' for keys, action in SHORTCUTS]
    lines += ['', 'Skills ($nome no início ou no meio da mensagem; a IA lê a skill e segue o pedido)']
    names = skill_catalog.names()
    span = max((len(name) for name in names), default=0) + 2
    lines += [f'  {("$" + name).ljust(span)} {skill_catalog.summary(name)}' for name in names]
    additional = skill_catalog.additional_names(root)
    if additional:
        lines += ['', 'Skills deste projeto', '  ' + ' · '.join('@' + name for name in additional)]
    return '\n'.join(lines)


class SkillCompletion:
    def __init__(self, root):
        self.root = root
        self.context = None
        self.selected = 0
        self.dismissed = None
        self.options = []

    def update(self, draft):
        if self.dismissed is not None and draft != self.dismissed:
            self.dismissed = None
        match = TOKEN.search(draft)
        context = (match.start(), match.group(1), match.group(2)) if match else None
        if context != self.context:
            self.selected = 0
            self.context = context
        self.options = []
        if not match or self.dismissed == draft:
            return
        if match.group(1) == '/':
            # Só no início da mensagem: no meio de uma frase, / é caminho.
            names = [name for name in COMMANDS if name not in DOLLAR_COMMANDS] if match.start() == 0 and '\n' not in draft else []
        else:
            # $ sozinho lista só skills; um comando antigo aparece (como /nome) quando o nome digitado o procura.
            legacy = (*LEGACY_DOLLAR, *DOLLAR_COMMANDS) if match.group(2) else ()
            names = sorted({*skill_catalog.names(), *legacy}) if match.group(1) == '$' else skill_catalog.additional_names(self.root)
        self.options = [name for name in names if name.casefold().startswith(match.group(2).casefold())]
        self.selected = min(self.selected, max(0, len(self.options) - 1))

    @property
    def visible(self):
        return self.context is not None and self.options != []

    def is_local(self, name):
        """A opção é um comando local (e não uma skill de mesmo nome) no contexto atual."""
        if not self.context:
            return False
        if self.context[1] == '/':
            return True
        return self.context[1] == '$' and name in LOCAL_COMMANDS and name not in skill_catalog.names()

    def shown_prefix(self, name):
        """No início da mensagem, um comando local completa com /, mesmo digitado com $."""
        start, prefix, _ = self.context
        if prefix == '$' and start == 0 and self.is_local(name):
            return command_prefix(name)
        return prefix

    def choose(self, draft):
        if not self.visible:
            return draft
        start = self.context[0]
        name = self.options[self.selected]
        return draft[:start] + self.shown_prefix(name) + name + ' '

    def local_command(self, draft):
        return (self.visible and self.context[1] in '/$'
                and not draft[:self.context[0]].strip()
                and '\n' not in draft
                and self.is_local(self.options[self.selected])
                and self.options[self.selected] not in NEEDS_ARGUMENT)

    def dismiss(self, draft):
        self.dismissed = draft
        self.options = []
