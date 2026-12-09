"""Seleção de skills e comandos locais no token que está sendo digitado."""

import difflib
import re

from . import skill_catalog

TOKEN = re.compile(r'(?<!\S)([$@/])([\w.-]*)$')
# Fonte única dos comandos locais: autocomplete, /help e reconhecimento usam esta tabela.
# nome: (argumentos, o que faz). Todos atendem por /nome; $nome continua aceito.
COMMANDS = {
    'help': ('', 'Mostrar esta ajuda: comandos, atalhos e skills'),
    'new': ('', 'Abrir um chat novo'),
    'chats': ('', 'Listar e retomar chats (Shift+←)'),
    'agents': ('', 'Ver chats e subagentes; X interrompe o subagente selecionado'),
    'contracts': ('', 'Ler contratos, specs e implementações; aprovar e pedir edição'),
    'rename': ('[título]', 'Renomear o chat atual'),
    'retry': ('', 'Retomar o turno que falhou ou foi pausado'),
    'rewind': ('', 'Desfazer as alterações de arquivo do último turno'),
    'compact': ('', 'Resumir o contexto antigo, preservando o histórico'),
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
    'quit': ('', 'Sair do Centaur'),
}
LOCAL_COMMANDS = tuple(COMMANDS)
# Comandos que já completavam com $ antes de / valer para todos: o hábito continua funcionando.
LEGACY_DOLLAR = ('agents', 'allow', 'attachments', 'detach', 'compact', 'computer', 'config', 'credits', 'diagnose', 'status')
SHORTCUTS = (
    ('Enter', 'enviar; durante a execução, orientar o agente'),
    ('Shift+Enter · Ctrl+J · \\ + Enter', 'nova linha'),
    ('↑ / ↓', 'prompts anteriores'),
    ('PgUp / PgDn · roda', 'rolar a conversa'),
    ('Ctrl+C', 'interromper o turno e os subagentes'),
    ('Ctrl+O', 'mostrar ou ocultar detalhes das ações'),
    ('Shift+← · Tab no menu', 'chats · alternar chats/agentes'),
    ('Ctrl+V · Ctrl+S', 'colar imagem · capturar a tela'),
    ('F5 · F6', 'repetir a abertura · alternar cliques do mouse'),
    ('/ · $ · @', 'comando local · skill do Centaur · skill do projeto'),
)


def canonical(command):
    """`$nome` de um comando local vira `/nome`; skills e texto comum passam intactos."""
    head = command.split(maxsplit=1)[0] if command.strip() else ''
    if head[:1] == '$' and head[1:] in COMMANDS:
        return '/' + command[1:]
    return command


def unknown_command(command):
    """Mensagem para `/algo` que não é comando nem caminho; None quando não se aplica."""
    if not re.fullmatch(r'/[a-z][a-z-]*', command) or command[1:] in COMMANDS:
        return None
    close = difflib.get_close_matches(command[1:], COMMANDS, n=1, cutoff=.6)
    return (f'Comando desconhecido: {command} · ' + (f'você quis dizer /{close[0]}? · ' if close else '')
            + '/help lista os comandos.')


def help_text(root):
    width = max(len(name) + len(arguments) for name, (arguments, _) in COMMANDS.items()) + 3
    lines = ['Ajuda do Centaur · /help de novo fecha', '', 'Comandos locais (não vão para o modelo)']
    for name, (arguments, description) in COMMANDS.items():
        lines.append(f'  {("/" + name + " " + arguments).ljust(width)} {description}')
    lines += ['', 'Atalhos']
    span = max(len(keys) for keys, _ in SHORTCUTS)
    lines += [f'  {keys.ljust(span)}  {action}' for keys, action in SHORTCUTS]
    lines += ['', 'Skills ($nome no início ou no meio da mensagem)', '  ' + ' · '.join('$' + name for name in skill_catalog.names())]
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
            names = list(COMMANDS) if match.start() == 0 and '\n' not in draft else []
        else:
            names = sorted([*skill_catalog.names(), *LEGACY_DOLLAR]) if match.group(1) == '$' else skill_catalog.additional_names(self.root)
        self.options = [name for name in names if name.casefold().startswith(match.group(2).casefold())]
        self.selected = min(self.selected, max(0, len(self.options) - 1))

    @property
    def visible(self):
        return self.context is not None and self.options != []

    def choose(self, draft):
        if not self.visible:
            return draft
        start, prefix, _ = self.context
        return draft[:start] + prefix + self.options[self.selected] + ' '

    def local_command(self, draft):
        return (self.visible and self.context[1] in '/$'
                and not draft[:self.context[0]].strip()
                and '\n' not in draft
                and self.options[self.selected] in LOCAL_COMMANDS)

    def dismiss(self, draft):
        self.dismissed = draft
        self.options = []
