"""Identidade visual e desenho da superfície do terminal."""

import curses
import os
import sys
import time
import unicodedata

from .completion import COMMANDS, PREFIXES
from . import __version__, goal, skill_catalog
from .keyboard import newline_hint
from .credits import CreditBalance, credit_label
from .native_usage import native_label
from .graphics import (LETTER_GAP, LETTER_ROWS, LETTER_WIDTH, MAX_TRAIL, SHOT_AT, WelcomeAnimation,
                       block_letter, flat_symbol)

WORDMARK = 'C E N T A U R'
TAGLINE = 'HUMAN INTENT. AMPLIFIED.'
BANNER = WORDMARK.replace(' ', '')
BANNER_WIDTH = len(BANNER) * (LETTER_WIDTH + LETTER_GAP) - LETTER_GAP
FIELD_MARGIN = 4
FIELD_PADDING = 2


def copy_shortcut():
    return 'Cmd+C' if sys.platform == 'darwin' else 'Ctrl+Shift+C'


def selection_notice(mouse_enabled):
    return ('Cliques ativos · Shift+arraste seleciona texto · F6 libera seleção.' if mouse_enabled else
            f'Arraste para selecionar texto · {copy_shortcut()} copia · F6 ativa cliques.')


def cell_width(text):
    return sum(0 if unicodedata.combining(char) else
               2 if unicodedata.east_asian_width(char) in ('W', 'F') else 1 for char in text)


def fit_cells(text, width):
    result, used = [], 0
    for char in text:
        cells = cell_width(char)
        if used + cells > width:
            break
        result.append(char)
        used += cells
    return ''.join(result)


def short_path(path, width):
    """Pasta com ~ no lugar da home; sem espaço, ficam as últimas pastas, que são as que identificam o projeto."""
    text, home = str(path), os.path.expanduser('~')
    if home not in ('', os.sep) and (text == home or text.startswith(home + os.sep)):
        text = '~' + text[len(home):]
    if cell_width(text) <= width:
        return text
    parts = text.split(os.sep)
    while len(parts) > 1 and cell_width('…' + os.sep + os.sep.join(parts[1:])) > width:
        parts.pop(0)
    if len(parts) > 1:
        return '…' + os.sep + os.sep.join(parts[1:])
    return fit_notice(parts[0], width)


def fit_notice(text, width):
    """Single row inside the composer; preserve an explicit truncation marker."""
    text = ' '.join(str(text).split())
    text = ''.join(c if c.isprintable() else ' ' for c in text)
    if cell_width(text) <= width:
        return text
    return fit_cells(text, max(0, width - 1)) + ('…' if width > 0 else '')


def input_window_details(text, cursor, width):
    start, used = cursor, 0
    while start > 0:
        cells = cell_width(text[start - 1])
        if used + cells >= width:
            break
        start -= 1
        used += cells
    return fit_cells(text[start:], width), used, start


def input_window(text, cursor, width):
    visible, column, _ = input_window_details(text, cursor, width)
    return visible, column


def setup_heading():
    colored = sys.stdout.isatty() and 'NO_COLOR' not in os.environ
    green = '\033[32m' if colored else ''
    muted = '\033[2m' if colored else ''
    reset = '\033[0m' if colored else ''
    print(f'\n  {green}{WORDMARK}{reset}\n  {muted}{TAGLINE}{reset}\n  {muted}' + '─' * 42 + reset)


class Palette:
    # Native ANSI slots follow the user's terminal theme; -1 inherits its defaults.
    # This is the one runtime token source, mirrored in DESIGN.md.
    # Informação usa o ciano: o azul ANSI é escuro demais sobre fundos escuros em vários emuladores.
    TOKENS = {'text': -1, 'green': curses.COLOR_GREEN,
              'blue': curses.COLOR_CYAN, 'warning': curses.COLOR_YELLOW}

    def __init__(self):
        self.configure_styles({})

    @staticmethod
    def graphic_style(shade, accent):
        return f'graphic_{"green" if accent else "silver"}_{shade}'

    def configure_styles(self, colors):
        text = colors.get('text', 0)
        green = colors.get('green', 0)
        blue = colors.get('blue', 0)
        self.styles = {'text': text, 'muted': text | curses.A_DIM,
                       'line': text | curses.A_DIM, 'blue': blue,
                       'green': green | curses.A_BOLD, 'ok': green,
                       'selected': green | curses.A_BOLD,
                       'warning': colors.get('warning', 0) | curses.A_BOLD,
                       'title': text | curses.A_BOLD, 'user': text | curses.A_BOLD,
                       'comment': text, 'action': blue | curses.A_BOLD,
                       # Markdown da conversa.
                       'strong': text | curses.A_BOLD, 'emphasis': text,  # A_ITALIC (bit 31) estoura o atributo do curses; os marcadores somem e o texto fica normal.
                       'heading': text | curses.A_BOLD | curses.A_UNDERLINE, 'code': blue,
                       'link': blue | curses.A_UNDERLINE}
        # Bordas com meta ativa (/goal); sem cor, continuam atenuadas.
        self.styles['goal_line'] = blue or self.styles['line']
        # Composer and agent cards inherit the same background as the transcript.
        for name in ('text', 'title', 'muted', 'green', 'ok', 'blue', 'warning', 'action', 'comment', 'user',
                     'line', 'strong', 'emphasis', 'heading', 'code', 'link'):
            self.styles['panel_' + name] = self.styles[name]
        for name, source in (('input', 'text'), ('input_green', 'green'),
                             ('input_blue', 'blue'), ('input_muted', 'muted')):
            self.styles[name] = colors.get(name, self.styles[source])
        # Lighting uses native text attributes, so the mark works on light and
        # transparent backgrounds without assuming an RGB background to blend into.
        for accent in (False, True):
            for shade in range(16):
                weight = curses.A_DIM if shade < 5 else curses.A_BOLD if shade > 12 else 0
                self.styles[self.graphic_style(shade, accent)] = (green if accent else text) | weight

    def initialize(self):
        self.configure_styles({})
        try:
            if not curses.has_colors():
                return
            curses.start_color()
            curses.use_default_colors()
        except curses.error:
            # A terminal that cannot inherit colors still keeps its own background.
            # Monochrome attributes and the > selection marker remain usable.
            return
        # curses.wrapper starts color support itself. Even NO_COLOR must inherit
        # pair zero's defaults to prevent ncurses from painting its black fallback.
        if 'NO_COLOR' in os.environ:
            return
        colors = {}
        for pair, (name, foreground) in enumerate(self.TOKENS.items(), 1):
            if pair >= curses.COLOR_PAIRS:
                break
            try:
                curses.init_pair(pair, foreground, -1)
                colors[name] = curses.color_pair(pair)
            except curses.error:
                continue
        field_background = 238 if getattr(curses, 'COLORS', 0) >= 256 else curses.COLOR_BLACK
        field_text = 252 if getattr(curses, 'COLORS', 0) >= 256 else curses.COLOR_WHITE
        for pair, (name, foreground) in enumerate((('input', field_text), ('input_green', curses.COLOR_GREEN),
                                                 ('input_blue', curses.COLOR_CYAN)), 5):
            if pair >= curses.COLOR_PAIRS:
                break
            try:
                curses.init_pair(pair, foreground, field_background)
                colors[name] = curses.color_pair(pair)
            except curses.error:
                continue
        if 'input' in colors:
            colors['input_muted'] = colors['input'] | curses.A_DIM
        self.configure_styles(colors)

    def restore(self):
        # Kept for the Terminal/StartupWizard cleanup contract. No terminal palette
        # slots are changed; curses.wrapper restores screen and text attributes.
        pass


class TerminalView:
    def __init__(self):
        self.palette = Palette()
        self.animation = WelcomeAnimation()
        self.graphic_visible = False

    def put(self, screen, row, column, text, style='text', limit=None):
        height, width = screen.getmaxyx()
        if not (0 <= row < height and 0 <= column < width - 1):
            return
        text = ''.join(character if character.isprintable() else ' ' for character in str(text))
        length = max(0, min(width - column - 1, limit if limit is not None else width))
        try:
            screen.addnstr(row, column, fit_cells(text, length), length, self.palette.styles[style])
        except curses.error:
            pass

    @staticmethod
    def border_style(terminal):
        chat = getattr(terminal, 'chat', None) or {}  # A configuração inicial ainda não tem chat.
        return 'goal_line' if goal.engaged(chat) else 'line'

    def cells(self, screen, row, column, line):
        """Write one row of the mark, grouping adjacent cells that share a style."""
        x = 0
        while x < len(line):
            cell = line[x]
            if cell.glyph == ' ':
                x += 1
                continue
            end = x + 1
            while end < len(line) and (line[end].shade, line[end].accent) == (cell.shade, cell.accent):
                end += 1
            self.put(screen, row, column + x, ''.join(value.glyph for value in line[x:end]),
                     self.palette.graphic_style(cell.shade, cell.accent))
            x = end

    def banner(self, screen, row, column):
        """The name in block letters, revealed one by one while the arrow leaves the screen."""
        for index, letter in enumerate(BANNER):
            starts = SHOT_AT + .1 + .07 * index
            if not self.animation.staged(starts):
                break
            left = column + index * (LETTER_WIDTH + LETTER_GAP)
            style = 'title' if self.animation.staged(starts + .1) else 'muted'
            for offset, text in enumerate(block_letter(letter)):
                self.put(screen, row + offset, left, text, style)
            if letter == 'A':  # Its crossbar is a piece of the arrow.
                self.put(screen, row + 1, left + 1, block_letter(letter)[1][1:-1], 'green')

    def logo(self, screen, row, column, compact=False, terminal=None, size=None, caption=True, opening=False):
        """opening lets the arrow cross the rest of the screen; caption may be 'banner' for block letters."""
        self.graphic_visible = False
        columns, rows = size or ((26, 10) if compact else (36, 16))
        if os.environ.get('CENTAUR_GRAPHICS') == '0':
            self.animation.pause()
            self.static_logo(screen, row, column, compact, size, caption)
            return
        try:
            '\u28ff'.encode(sys.stdout.encoding or 'utf-8')
        except (UnicodeEncodeError, LookupError):
            self.animation.pause()
            self.static_logo(screen, row, column, compact, size, caption)
            return
        frame = self.animation.frame(columns, rows, time.monotonic(),
                                     reduced=os.environ.get('CENTAUR_REDUCED_MOTION') == '1',
                                     editing=bool(terminal and terminal.draft),
                                     trail=max(0, min(MAX_TRAIL, screen.getmaxyx()[1] - column - columns - 1)) if opening else 0)
        self.graphic_visible = True
        for y, line in enumerate(frame):
            self.cells(screen, row + y, column, line)
        if not caption:
            return
        # The shot reveals the name; the signature arrives while the bow is drawn again.
        if caption == 'banner':
            self.banner(screen, row + rows + 1, column + (columns - BANNER_WIDTH) // 2)
            signature = row + rows + LETTER_ROWS + 2
        else:
            letters = round(len(WORDMARK) * self.animation.staged(SHOT_AT + .1, .6))
            self.put(screen, row + rows + 1, column + (columns - len(WORDMARK)) // 2, WORDMARK[:letters])
            signature = row + rows + 2
        if self.animation.staged(2.0):
            self.put(screen, signature, column + (columns - len(TAGLINE)) // 2, TAGLINE, 'muted')

    def static_logo(self, screen, row, column, compact=False, size=None, caption=True):
        columns, rows = size or ((26, 10) if compact else (36, 16))
        try:
            '█▀▄'.encode(sys.stdout.encoding or 'utf-8')
            ascii_only = False
        except (UnicodeEncodeError, LookupError):
            ascii_only = True
        symbol = flat_symbol(columns, rows, ascii_only)
        for index, line in enumerate(symbol):
            self.cells(screen, row + index, column, line)
        symbol_width = columns
        if not caption:
            return
        self.put(screen, row + len(symbol) + 1, column + max(0, (symbol_width - len(WORDMARK)) // 2), WORDMARK)
        self.put(screen, row + len(symbol) + 2, column + max(0, (symbol_width - len(TAGLINE)) // 2), TAGLINE, 'muted')

    def welcome(self, screen, top, available, width, terminal):
        if available < 6:
            self.animation.pause()
            self.put(screen, top, 3, 'Digite sua intenção. $ skills · Shift+← chats.', 'muted')
            return
        text_column = 3
        if width >= 76 and available >= 13:
            compact = width < 96 or available < 19
            self.logo(screen, top, 5, compact, terminal)
            text_column = 36 if compact else 44
        elif width < 76 and available >= 29:
            self.logo(screen, top, 3, True, terminal)
            top += 14
            available -= 14
        else:
            self.animation.pause()
        commands = [('$spec', 'Planejar entrega'), ('$run master/0001', 'Executar spec'),
                    ('$check', 'Consultar projeto'), ('$skill', 'Instalar skill')]
        # While the mark is drawn the lines arrive one after another; otherwise all at once.
        step = iter(range(32))
        def arrives():
            return self.animation.staged(.25 + .09 * next(step))
        for offset, (text, style) in enumerate((('Centaur CLI', 'title'), ('Sua intenção. Mais alcance.', 'muted'),
                                                ('Intenção → contrato → entrega verificada', 'muted'))):
            if arrives():
                self.put(screen, top + offset, text_column, text, style)
        for index, (command, description) in enumerate(commands[:max(0, available - 5)], top + 4):
            if arrives():
                self.put(screen, index, text_column, command, 'green')
                self.put(screen, index, text_column + 19, description)
        if available >= 11:
            for offset, text in enumerate(('$status  Árvore das specs', '$config  Modelo e effort'), 9):
                if arrives():
                    self.put(screen, top + offset, text_column, text, 'blue')
        if (available >= 13 or available < 11) and arrives():
            self.put(screen, top + min(12, available - 1), text_column,
                     '$ skills · @ adicionais · Shift+← chats', 'muted')
        if (width >= 76 and available >= 15 and self.graphic_visible
                and os.environ.get('CENTAUR_REDUCED_MOTION') != '1' and arrives()):
            self.put(screen, top + 14, text_column, 'F5 · Repetir animação', 'muted')

    def input_field(self, screen, row, column, value, width, prefix='› ', vertical_padding=False):
        for offset in (-1, 0, 1) if vertical_padding else (0,):
            self.put(screen, row + offset, column, ' ' * width, 'input', width)
        self.put(screen, row, column + FIELD_PADDING, prefix, 'input_green', width - FIELD_PADDING)
        offset = FIELD_PADDING + cell_width(prefix)
        self.put(screen, row, column + offset, value, 'input', max(0, width - offset - FIELD_PADDING))

    def settings(self, screen, terminal, top, available, width):
        from .permissions import MODE_HELP
        picker = terminal.settings
        startup = getattr(picker, 'startup', False)
        heading = {'backend': '1/5 · Escolha sua conexão', 'model': '2/5 · Modelo padrão',
                   'custom': '2/5 · Modelo personalizado', 'effort': '3/5 · Effort',
                   'permissions': '4/5 · Permissões', 'speed': '5/5 · Velocidade',
                   'fields': 'Tudo pronto para começar'}
        self.put(screen, top, 3, heading[picker.page] if startup else 'PREFERÊNCIAS DA IA', 'green')
        guidance = {'backend': 'Onde o agente roda e como o uso é cobrado.',
                    'model': 'O modelo do agente principal · ↑↓ mostra os detalhes de cada opção.',
                    'custom': 'Informe o ID exato ou um alias aceito pelo provedor.',
                    'effort': 'Quanto o modelo raciocina antes de responder.',
                    'permissions': 'O que o agente pode fazer sem perguntar.',
                    'speed': 'Prioridade de atendimento do provedor.',
                    'fields': 'Revise sua escolha antes de iniciar o chat.'}
        self.put(screen, top + 1, 3, guidance[picker.page] if startup
                 else 'Escolha como a IA trabalha nesta pasta.', 'muted')
        if picker.page == 'fields':
            visible = max(1, available - 3)
            start = max(0, picker.row - visible + 1)
            for index, (label, value) in enumerate(list(zip(picker.fields, picker.values))[start:start + visible], start):
                row = top + 3 + index - start
                style = 'selected' if index == picker.row else 'text'
                self.put(screen, row, 2, ' ' * (width - 5), style)
                self.put(screen, row, 3, f'{">" if index == picker.row else " "} {label}', style,
                         width - 6 if index == len(picker.fields) - 1 else max(12, min(width // 2, 24) - 4))
                if index != len(picker.fields) - 1:
                    self.put(screen, row, min(width // 2, 24), value, style)
            if available > len(picker.fields) + 4:
                self.put(screen, top + 3 + len(picker.fields), 3, 'Effort: raciocínio · Fast: pode custar mais.', 'muted')
                self.put(screen, top + 4 + len(picker.fields), 3, 'Enter em Iniciar conversa confirma sua escolha.' if startup
                         else 'Modelo, effort e velocidade mantêm este chat.', 'muted')
        elif picker.page == 'custom':
            self.put(screen, top + 3, 3, 'ID ou alias do modelo', 'blue')
            visible, _ = input_window(picker.query, len(picker.query), max(1, width - 15))
            self.input_field(screen, top + 5, FIELD_MARGIN, visible, width - 9, vertical_padding=True)
        else:
            title = {'backend': 'Backend', 'model': 'Modelo · digite para filtrar',
                     'effort': 'Effort · níveis dependem do modelo',
                     'speed': 'Velocidade · suporte depende do modelo/conta',
                     'permissions': 'Permissões das ferramentas'}[picker.page]
            self.put(screen, top + 3, 3, title, 'blue')
            if picker.page == 'model':
                self.input_field(screen, top + 4, FIELD_MARGIN, picker.query or 'todos', width - 9, 'Filtro: ')
            choices = picker.options()
            offset = 5 if picker.page == 'model' else 4
            # O painel do modelo em foco ocupa o pé da lista quando sobram linhas para ela.
            detail = picker.detail(choices[min(picker.selected, len(choices) - 1)][0]) if picker.page == 'model' else []
            # A lista mantém até seis opções à vista; em telas baixas ficam as linhas que mais distinguem o modelo.
            room = available - offset - min(len(choices), 6) - 1
            priority = ('Servido', 'Limites', 'Preço', 'Aceita', 'Modelo')
            kept = sorted(detail, key=lambda line: priority.index(line[0]))[:max(0, room)]
            detail = [line for line in detail if line in kept]
            visible = max(1, available - offset - (len(detail) + 1 if detail else 0))
            start = max(0, picker.selected - visible + 1)
            shown = choices[start:start + visible]
            label_width = min(max((cell_width(label) for _, label in shown), default=0) + 4, max(18, (width - 8) // 2))
            for index, (value, label) in enumerate(shown):
                selected = start + index == picker.selected
                style = 'selected' if selected else 'text'
                self.put(screen, top + offset + index, 2, ' ' * (width - 5), style)
                self.put(screen, top + offset + index, 3, f'{">" if selected else " "} {label}', style,
                         label_width + 2 if picker.page == 'model' else None)
                if picker.page == 'model' and width >= 60:
                    self.put(screen, top + offset + index, 5 + label_width, fit_notice(picker.summary(value), width - label_width - 9),
                             'text' if selected else 'muted')
            if detail:
                row = top + available - len(detail) - 1
                self.put(screen, row, 3, '─' * (width - 7), self.border_style(terminal))
                for line_offset, (name, text) in enumerate(detail, 1):
                    self.put(screen, row + line_offset, 3, name, 'blue', 9)
                    self.put(screen, row + line_offset, 13, fit_notice(text, width - 17), 'text')
            if picker.page == 'speed':
                room = available - offset - len(choices[start:start + visible])
                from .terminal import display_lines
                explanation = ('Fast solicita maior velocidade, com maior consumo/custo; effort e modelo são preservados.'
                               if len(choices) > 1 else 'Fast não anunciado. Consulte o catálogo ou escolha um modelo compatível.')
                for row_offset, line in enumerate(display_lines(explanation, width - 6)[:max(0, room)]):
                    self.put(screen, top + offset + len(choices[start:start + visible]) + row_offset, 3, line, 'muted')
            if picker.page == 'permissions':
                from .terminal import display_lines
                mode = choices[picker.selected][0]
                shown = len(choices[start:start + visible])
                room = max(0, available - offset - shown)
                help_text = ('Sem confirmar; acesso do usuário.' if mode == 'never' and room == 1 else MODE_HELP[mode])
                for line_offset, line in enumerate(display_lines(help_text, width - 6)[:room]):
                    self.put(screen, top + offset + shown + line_offset, 3, line,
                             'warning' if mode == 'never' else 'muted')
        if picker.pending:
            self.put(screen, top + 1, 3, self.activity(terminal, 'Validando configuração'), 'blue')

    def activity(self, terminal, label):
        from .sessions import read_record, activity_label, native_activity_label
        reduced = os.environ.get('CENTAUR_REDUCED_MOTION') == '1'
        frames = ('◐', '◓', '◑', '◒')
        marker = '•' if reduced else frames[int(time.monotonic() * 8) % len(frames)]
        record = read_record(terminal.root, terminal.chat['id'])
        if label == terminal.notice and terminal.busy and record and record.get('phase') == 'model':
            detail = native_activity_label(terminal.root, terminal.chat['id'])
            return marker + ' ' + activity_label(terminal.root, terminal.chat['id']) + (' · ' + detail if detail else '')
        elapsed = int(time.monotonic() - (terminal.busy_started or terminal.started_at))
        return f'{marker} {label} · {elapsed}s'

    def question(self, screen, terminal, top, available, width):
        from .terminal import display_lines
        picker = terminal.question
        lines = [('PERGUNTA DA IA', 'green')]
        lines += [(line, 'text') for line in display_lines(picker.question, width - 6)]
        lines.append(('', 'text'))
        selected_start = 0
        for index, option in enumerate([*picker.options, 'Escrever outra resposta…']):
            selected = index == picker.selected
            if selected:
                selected_start = len(lines)
            label = ('> ' if selected else '  ') + option
            lines += [(line, 'selected' if selected else 'text') for line in display_lines(label, width - 6)]
        start = min(max(0, selected_start - available + 1) if picker.scroll is None else picker.scroll, max(0, len(lines) - available))
        picker.view_start = start
        for row, (line, style) in enumerate(lines[start:start + available], top):
            self.put(screen, row, 2, ' ' * (width - 5), style)
            self.put(screen, row, 3, line, style)

    def contracts(self, screen, terminal, top, available, width):
        from . import contracts
        review = terminal.review
        items = review['documents']
        waiting = sum(item['state'] in contracts.WAITING for item in items)
        self.put(screen, top, 2, 'CONTRATOS, ROADMAPS, SPECS E IMPLEMENTAÇÕES', 'green')
        self.put(screen, top + 1, 2, f'{waiting} aguardando sua aprovação · {len(items)} documentos · a aprovação só é registrada aqui',
                 'warning' if waiting else 'muted', width - 5)
        if not items:
            self.put(screen, top + 3, 3, 'Nenhum contrato, spec ou implementação nesta pasta. N pede um contrato novo à IA.', 'muted', width - 6)
            return
        room = max(1, available - 2)
        split = width >= 100 and not review['reading']
        if split or not review['reading']:
            rows, kind = [], None
            for index, item in enumerate(items):
                if item['kind'] != kind:
                    kind = item['kind']
                    rows.append((contracts.KINDS[kind], None))
                rows.append((item, index))
            at = next(position for position, row in enumerate(rows) if row[1] == review['selected'])
            list_width = 40 if split else width - 5
            for row, (item, index) in enumerate(rows[max(0, at - room + 1):][:room], top + 2):
                if index is None:
                    self.put(screen, row, 2, item, 'blue', list_width)
                    continue
                selected = index == review['selected']
                mark = contracts.STATES.get(item['state'], item['state'])[:1] if item['kind'] != 'implement' else ' '
                style = 'selected' if selected else 'warning' if item['state'] in (*contracts.WAITING, 'invalid') else 'muted'
                self.put(screen, row, 2, ' ' * list_width, style)
                self.put(screen, row, 2, f' {">" if selected else " "} {mark} {item["label"]} · {item["title"]}', style, list_width)
            if not split:
                return
        left = 45 if split else 3
        reader = width - left - 3
        lines = contracts.render(items[review['selected']], reader, review['technical'])
        review['scroll'] = start = min(review['scroll'], max(0, len(lines) - room))
        for row, line in enumerate(lines[start:start + room], top + 2):
            self.put(screen, row, left, line, getattr(line, 'style', 'text'), reader)
            for begin, end, mark in getattr(line, 'spans', ()):
                offset = cell_width(line[:begin])
                if offset < reader:
                    self.put(screen, row, left + offset, line[begin:end], mark, reader - offset)
        if len(lines) > room:
            self.put(screen, top + 1, max(left, width - 27), f'linhas {start + 1}–{min(len(lines), start + room)} de {len(lines)}'.rjust(24), 'blue')

    def browser(self, screen, terminal, top, available, width):
        if terminal.browser_mode == 'contracts':
            return self.contracts(screen, terminal, top, available, width)
        from .sessions import LABELS, activity_label, native_activity_label
        if terminal.agent_preview:
            agent = terminal.agent_preview
            tree = terminal.agent_tree
            principal = tree.principal(agent)
            self.put(screen, top, 3, 'PRINCIPAL · ' + tree.label(principal), 'muted', width - 6)
            self.put(screen, top + 1, 3, tree.prefix(agent) + 'SUBAGENTE · ' + agent['title'], 'green', width - 6)
            state = terminal.session_state(agent)
            status = agent.get('status')
            outcome = {'failed': '! Falhou', 'cancelled': '○ Cancelado', 'reported': '✓ Concluído'}.get(status if isinstance(status, str) else '', LABELS[state])
            detail = activity_label(terminal.root, agent['id']) or outcome
            model = agent['model'] + ' · ' + agent.get('effort', 'default') + (' · Fast solicitado' if agent.get('speed') == 'fast' else '')
            self.put(screen, top + 2, 3, detail + ' · ' + model, 'warning' if state == 'stopped' and agent.get('status') == 'failed' else 'blue', width - 6)
            header = 3
            parent = tree.lineage(agent)[-2] if agent.get('parent_id') else None
            if parent and parent['id'] != principal['id'] and available >= 7:
                self.put(screen, top + header, 3, 'Pai · ' + tree.label(parent), 'muted', width - 6)
                header += 1
            native = native_activity_label(terminal.root, agent['id'])
            if native and available >= header + 3:
                self.put(screen, top + header, 3, native, 'muted', width - 6)
                header += 1
            lines = terminal.lines(width - 6)
            room = max(1, available - header - 1)
            start = terminal.transcript_start(len(lines), room, width - 6)
            for row, line in enumerate(lines[start:start + room], top + header + 1):
                self.put(screen, row, 3, line, getattr(line, 'style', 'text'), width - 6)
            return
        states = [terminal.session_state(chat) for chat in terminal.chats]
        self.put(screen, top, 2, 'AGENTES DESTA PASTA' if terminal.browser_mode == 'agents' else 'CHATS DESTA PASTA', 'green')
        self.put(screen, top + 1, 2, f'{len(states)} sessões · {states.count("running")} trabalhando · {states.count("waiting_input")} input · {states.count("stopped")} paradas', 'muted')
        self.put(screen, top + 2, 2, 'N + Novo chat · sessões anteriores continuam', 'blue')
        visible = max(1, available - 3)
        start = max(0, terminal.selected - visible + 1)
        for row, chat in enumerate(terminal.chats[start:start + visible], top + 3):
            selected = start + row - top - 3 == terminal.selected
            state = terminal.session_state(chat)
            branch = terminal.agent_tree.prefix(chat) if terminal.browser_mode == 'agents' else ''
            title = f' {">" if selected else " "} {branch}{LABELS[state]} · {chat["title"]} · [{chat.get("backend", "openrouter")}]'
            style = 'selected' if selected else 'warning' if state == 'waiting_input' else 'green' if state == 'running' else 'muted'
            self.put(screen, row, 2, ' ' * (width - 5), style)
            self.put(screen, row, 2, title, style, width - 25 if width >= 78 else width - 5)
            if width >= 78:
                self.put(screen, row, width - 21, chat['updated'][:16],
                         'selected' if selected else 'muted')
        if not terminal.chats:
            self.put(screen, top + 4, 3, 'Nenhum subagente registrado. Tab mostra chats.' if terminal.browser_mode == 'agents' else 'Nenhum chat salvo. Esc volta para começar.', 'muted')

    def agent_panels(self, screen, terminal, left, top, width, bottom):
        """Live cards close when their runtime stops; overflow remains scrollable."""
        from datetime import datetime, timezone
        from .sessions import LABELS, activity_label, native_activity_label
        agents = terminal.active_agents
        if not agents or bottom - top < 8:
            return
        self.put(screen, top, left, f'SUBAGENTES · {len(agents)} ativos', 'blue', width)
        room = bottom - top - 2
        capacity = max(1, room // 8)
        terminal.agent_panel_scroll = min(max(0, terminal.agent_panel_scroll), max(0, len(agents) - capacity))
        start = terminal.agent_panel_scroll
        visible = agents[start:start + capacity]
        card_height = min(12, room // len(visible))
        terminal.agent_panel_area = (left, top, width, bottom - top)
        for index, agent in enumerate(visible):
            row = top + 1 + index * card_height
            state = terminal.session_state(agent)
            style = 'warning' if state == 'waiting_input' else 'blue'
            self.put(screen, row, left, '┌' + '─' * (width - 2) + '┐', style, width)
            for y in range(row + 1, row + card_height - 1):
                self.put(screen, y, left + 1, ' ' * (width - 2), 'panel_text', width - 2)
                self.put(screen, y, left, '│', style, 1)
                self.put(screen, y, left + width - 1, '│', style, 1)
            self.put(screen, row + card_height - 1, left, '└' + '─' * (width - 2) + '┘', style, width)
            inner = width - 4
            model = (agent.get('models_used') or [agent['model']])[-1] or 'padrão'
            model += ' · ' + agent.get('effort', 'default') + (' · Fast?' if agent.get('speed') == 'fast' else '')
            try:
                created = datetime.fromisoformat(agent['created'].replace('Z', '+00:00'))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                elapsed = max(0, int((datetime.now(timezone.utc) - created).total_seconds()))
                duration = f'{elapsed // 60}m {elapsed % 60:02}s'
            except (KeyError, TypeError, ValueError):
                duration = ''
            detail = activity_label(terminal.root, agent['id']) or LABELS[state] + ' · ' + duration
            tree = terminal.agent_tree
            principal = tree.principal(agent)
            headings = [(f'◆ [{principal["id"][:8]}] ' + principal['title'], 'panel_muted'),
                        (tree.prefix(agent) + agent['title'], 'panel_title'),
                        (model, 'panel_muted'), (detail, 'panel_' + style)]
            native = native_activity_label(terminal.root, agent['id'])
            if native:
                headings.append((native, 'panel_muted'))
            for offset, (text, role) in enumerate(headings):
                self.put(screen, row + 1 + offset, left + 2, fit_notice(text, inner), role, inner)
            lines = terminal.lines(inner, chat=agent) if any(m.get('role') == 'assistant' for m in agent['messages']) else ['Aguardando resposta do modelo…']
            lines = [line for line in lines if str(line).strip()]
            count = max(0, card_height - 2 - len(headings))
            for offset, line in enumerate(lines[-count:] if count else []):
                self.put(screen, row + 1 + len(headings) + offset, left + 2, line, 'panel_' + getattr(line, 'style', 'muted'), inner)
            terminal.agent_panel_hits.append((left, row, width, card_height, agent))
        navigation = 'roda: rolar · clique: abrir' if terminal.mouse_enabled else 'Shift+← · F6 cliques'
        self.put(screen, bottom - 1, left, fit_notice(f'{start + 1}–{start + len(visible)}/{len(agents)} · {navigation}', width), 'muted', width)

    def header(self, screen, terminal, row, left, width):
        """Título e marca; abaixo, pasta à esquerda e conexão à direita; depois a linha que abre a conversa."""
        from .permissions import MODE_LABELS
        brand = WORDMARK + '  ' if width >= 60 else ''
        version = f'v{__version__}'
        if terminal.update_available:
            version += f' → {terminal.update_available}' + (' · /upgrade' if width >= 60 else '')
        title_width = width - len(brand) - len(version) - 5
        self.put(screen, row, left, '◆', 'green', 1)
        self.put(screen, row, left + 2, fit_notice(terminal.chat['title'], title_width), 'title', title_width)
        if brand:
            self.put(screen, row, left + width - len(brand) - len(version), brand, 'muted')
        self.put(screen, row, left + width - len(version), version, 'blue' if terminal.update_available else 'muted')
        # Um alias ou roteador não diz qual modelo respondeu: mostre o que o provedor informou.
        served = next((name for name in reversed(terminal.chat.get('models_used') or []) if name), None)
        chosen = terminal.chat['model'] or 'padrão'
        model = terminal.backend + ' · ' + chosen + (' → ' + served if served and served != chosen else '')
        if terminal.chat.get('effort', 'default') != 'default':
            model += ' · ' + terminal.chat['effort']
        if terminal.chat.get('speed') == 'fast':
            speed = terminal.chat.get('speed_served')
            model += ' · ' + ('Fast' if speed in ('fast', 'priority') else 'Padrão (fallback)' if speed in ('standard', 'default')
                              else 'Fast solicitado' if width >= 80 else 'Fast?')
        # O que pede atenção fica por último, na ponta direita, e é o único trecho colorido.
        alert = ('COMPUTADOR EM USO · ' if terminal.computer and terminal.computer.active else
                 'COMPUTADOR PAUSADO · ' if terminal.computer and terminal.computer.resume_requested else '')
        mode = alert + MODE_LABELS[terminal.approval_mode]
        mode_style = 'warning' if alert or terminal.approval_mode == 'never' else 'muted'
        model = fit_notice(model, max(8, width - cell_width(mode) - 3))
        status_width = cell_width(model) + 3 + cell_width(mode)
        if status_width > width:  # Janela estreita: a conexão cede lugar ao modo de permissão.
            model, status_width = '', cell_width(mode)
        column = left + width - status_width
        path_width = width - status_width - 3
        if path_width >= 12:
            # O modelo tem prioridade sobre o caminho: é o que muda o comportamento da conversa.
            self.put(screen, row + 1, left, short_path(terminal.root, path_width), 'muted', path_width)
        else:
            column = left
        if model:
            self.put(screen, row + 1, column, model, 'text')
            self.put(screen, row + 1, column + cell_width(model), ' · ', 'muted')
            column += cell_width(model) + 3
        self.put(screen, row + 1, column, fit_notice(mode, width), mode_style, width)
        self.put(screen, row + 2, left, '─' * width, self.border_style(terminal))

    def draw(self, screen, terminal):
        # Only the welcome surface owns animation time; hidden editors never advance it.
        if (terminal.settings or terminal.rename_target or terminal.browser
                or terminal.chat['messages'] or terminal.approval or terminal.question):
            self.animation.pause()
        self.animation.active = False
        self.graphic_visible = False
        screen.bkgd(' ', self.palette.styles['text'])
        screen.erase()
        height, width = screen.getmaxyx()
        terminal.input_hitbox = None
        terminal.agent_panel_hits = []
        terminal.agent_panel_area = None
        credits, credit_style = (native_label(terminal.credits, terminal.credits_status, max(16, (width - 5) // 2), terminal.backend)
                                 if terminal.backend != 'openrouter' else credit_label(terminal.credits, terminal.credits_status, width))
        if height < 12 or width < 40:
            self.animation.pause()
            self.put(screen, 0, 0, WORDMARK, 'green')
            self.put(screen, 2, 0, 'Amplie o terminal para 40 × 12.', 'muted')
            if height >= 5:
                self.put(screen, height - 2, 0, credits, credit_style)
            self.put(screen, height - 1, 0, '> ' + terminal.draft, 'green')
            screen.refresh()
            return
        transcript_width = width - 6 if terminal.wide_chat else min(100, width - 6)
        transcript_left = max(3, (width - transcript_width) // 2)
        sidebar = None
        if terminal.active_agents and width >= 112 and height >= 18 and not (terminal.settings or terminal.rename_target or terminal.browser):
            right_space = width - transcript_left - transcript_width - 6
            panel_width = min(44, right_space)
            if panel_width < 32:
                panel_width = min(44, max(32, width // 4))
                transcript_width = min(transcript_width, width - panel_width - 9)
                transcript_left = 3
            sidebar = (transcript_left + transcript_width + 3, panel_width)
        self.header(screen, terminal, 1, transcript_left, transcript_width)
        top, available = 4, height - 10
        modal = bool(terminal.settings or terminal.rename_target or terminal.browser or terminal.approval or terminal.question)
        draft = terminal.rename_text if terminal.rename_target else '' if terminal.browser else terminal.question.text if terminal.question and terminal.question.custom else '' if terminal.question else terminal.draft
        cursor = terminal.rename_cursor if terminal.rename_target else 0 if terminal.browser else terminal.question.cursor if terminal.question and terminal.question.custom else 0 if terminal.question else terminal.cursor
        composer_left = FIELD_MARGIN if modal else transcript_left
        if modal:
            composer_width = transcript_left + transcript_width - composer_left + 1 if sidebar else width - composer_left - 3
        else:
            composer_width = transcript_width
        input_width = max(1, composer_width - 2 * FIELD_PADDING - 2)
        terminal.input_width = input_width
        from .composer import layout_input
        layout = layout_input(draft, input_width)
        cursor_row, cursor_column = layout.positions[min(len(draft), max(0, cursor))]
        if height < 20 and (terminal.settings or terminal.rename_target or terminal.question
                            or terminal.browser or terminal.approval):
            # A compact editor owns the content region so every field remains reachable.
            top, available = 0, height - 6
            for row in range(height - 5):
                self.put(screen, row, 0, ' ' * (width - 1))
        elif height < 20 and (terminal.chat['messages'] or terminal.draft or terminal.pending_attachments):
            # Preserve a useful conversation viewport even at the minimum 40 × 12.
            top, available = 3, height - 9
            for row in range(height - 5):
                self.put(screen, row, 0, ' ' * (width - 1))
            self.header(screen, terminal, 0, transcript_left, transcript_width)
        # Keep at least two conversation rows when space allows. The chat input
        # grows to eight rows; modal editors retain their single-line geometry.
        capacity = min(8, max(1, available - 1))
        composer_rows = 1 if modal else min(capacity, max(3, len(layout.lines)))
        attachment_rows = int(bool(terminal.pending_attachments) and not modal and height >= 16)
        extra_rows = composer_rows - 1 + attachment_rows
        available = max(1, available - extra_rows)
        composer_separator = height - 5 - extra_rows
        input_top = height - 3 - extra_rows + attachment_rows
        input_start = max(0, min(cursor_row - composer_rows + 1, len(layout.lines) - composer_rows))
        if terminal.settings:
            self.settings(screen, terminal, top, available, width)
        elif terminal.rename_target:
            self.put(screen, top, 3, 'RENOMEAR CHAT', 'green')
            self.put(screen, top + 2, 3, terminal.rename_target['title'], 'muted')
            self.put(screen, top + 4, 3, 'Título · 1 a 80 caracteres', 'blue')
        elif terminal.browser:
            self.browser(screen, terminal, top, available, width)
        elif terminal.question:
            self.question(screen, terminal, top, available, transcript_left + transcript_width + 2 if sidebar else width)
        elif not terminal.chat['messages'] and not terminal.approval and not terminal.pending_attachments:
            if sidebar:
                self.put(screen, top, transcript_left, 'Digite sua intenção. $ skills · Shift+← chats.', 'muted', transcript_width)
            else:
                self.welcome(screen, top, available, width, terminal)
        else:
            lines = terminal.lines(transcript_width)
            if terminal.approval:
                start = min(terminal.scroll, max(0, len(lines) - available))
            else:
                start = terminal.transcript_start(len(lines), available, transcript_width)
                if terminal.scroll:
                    self.put(screen, composer_separator - 1, transcript_left,
                             f'Histórico · linhas {start + 1}–{min(len(lines), start + available)} de {len(lines)} · Ctrl+E fim', 'blue')
            for row, line in enumerate(lines[start:start + available], top):
                style = getattr(line, 'style', None)
                if style is None:
                    style = 'text'
                    if line.startswith('› '): style = 'user'
                    elif line.startswith('◆ Centaur'): style = 'green'
                    elif line.startswith('◦ ') or line.startswith('  '): style = 'muted'
                    elif line.startswith('↳ Ferramenta'): style = 'blue'
                    elif line.startswith(('CONFIRMAÇÃO', '! Erro')): style = 'warning'
                if style == 'user':
                    self.put(screen, row, transcript_left - 1, ' ' * (transcript_width + 2), style)
                self.put(screen, row, transcript_left, line, style, transcript_width)
                for begin, end, mark in getattr(line, 'spans', ()):
                    offset = cell_width(line[:begin])
                    if offset < transcript_width:
                        self.put(screen, row, transcript_left + offset, line[begin:end], mark, transcript_width - offset)
        terminal.completion.update(terminal.draft if terminal.cursor == len(terminal.draft) else '')
        completing = (terminal.completion.visible and not terminal.browser and not terminal.approval
                      and not terminal.settings and not terminal.rename_target and not terminal.question)
        if completing:
            visible = min(6, max(1, available - 1))
            start = max(0, terminal.completion.selected - visible + 1)
            choices = terminal.completion.options[start:start + visible]
            popup_top = composer_separator - len(choices) - 1
            prefix = terminal.completion.context[1]
            title, meaning = PREFIXES[prefix]
            heading = f'{title} · {meaning}'
            popup_width = transcript_left + transcript_width - 1 if sidebar else width - 5
            self.put(screen, popup_top, 2, ' ' * popup_width)
            self.put(screen, popup_top, 3, f'{heading} · {len(terminal.completion.options)}', 'green', popup_width - 1)
            for index, name in enumerate(choices):
                selected = start + index == terminal.completion.selected
                style = 'selected' if selected else 'text'
                row = popup_top + index + 1
                self.put(screen, row, 2, ' ' * popup_width, style)
                completion = terminal.completion
                shown = completion.shown_prefix(name) + name
                if completion.is_local(name):
                    detail = ('comando local · ' if prefix == '$' else '') + COMMANDS[name][1]
                else:
                    detail = skill_catalog.summary(name, skill_catalog.additional_root(terminal.root) if prefix == '@' else None)
                self.put(screen, row, 3, f'{">" if selected else " "} {shown.ljust(15)}  {detail}', style, popup_width - 1)
        # The composer follows the same reading column as the conversation.
        self.put(screen, composer_separator, composer_left, '─' * composer_width, self.border_style(terminal))
        notice = terminal.notice
        if terminal.browser and terminal.browser_mode == 'contracts':
            if not notice.startswith(('Não', 'Aprovar', 'Contrato', 'Spec', 'Roadmap', 'Aprovação', 'Erro')):
                notice = 'A aprova o contrato, roadmap ou spec · E pede uma edição à IA · N começa um contrato pelo escopo.'
        elif terminal.browser and not terminal.rename_target and not notice.startswith(('Aguarde', 'Não', 'Este', 'Esta', 'Abra', 'Erro', 'Chat', 'Chave', 'Interrompendo')):
            notice = ('Enter abre coordenador/input · Esc lista · PgUp/PgDn lê.' if terminal.agent_preview else 'N cria chat · Tab alterna chats/agentes/contratos · Esc volta ao chat/input · limpeza após 64h.')
        elif terminal.question:
            notice = terminal.question.error or ('Digite abaixo e pressione Enter.' if terminal.question.custom else 'Escolha uma resposta; Esc pula a pergunta.')
        elif terminal.busy and not terminal.approval:
            notice = self.activity(terminal, notice)
        elif terminal.settings:
            notice = terminal.settings.error or terminal.settings.catalog_status or notice
        if (not terminal.browser and not terminal.approval and not terminal.settings
                and not terminal.rename_target and not terminal.question and terminal.completion.context
                and not terminal.completion.options and terminal.completion.dismissed != terminal.draft
                and terminal.completion.context[1] != '/'):
            prefix = terminal.completion.context[1]
            notice = ('Nenhuma skill adicional encontrada em .centaur/skills/.' if prefix == '@'
                      else 'Nenhuma skill Centaur corresponde ao nome digitado.')
        if terminal.chat.get('last_error') and notice.startswith('Erro: ' + terminal.chat['last_error']):
            notice = 'Erro no turno · detalhes na conversa · /retry retoma.'
        self.put(screen, composer_separator + 1, composer_left, fit_notice(notice, composer_width),
                 'warning' if notice.startswith(('Erro', 'Não foi', 'Chave detectada')) else 'muted', composer_width)
        if attachment_rows:
            names = ', '.join(item['name'] for item in terminal.pending_attachments)
            self.put(screen, composer_separator + 2, composer_left,
                     f'▧ {len(terminal.pending_attachments)} anexo(s): {names} · $detach remove', 'blue', composer_width)
        if sidebar:
            self.agent_panels(screen, terminal, sidebar[0], top, sidebar[1], composer_separator)
        horizontal_start = 0
        if modal:
            visible_draft, cursor_column, horizontal_start = input_window_details(draft, cursor, input_width)
            visible_lines, cursor_row, input_start = [visible_draft], 0, 0
        else:
            visible_lines = layout.lines[input_start:input_start + composer_rows]
        for offset in range(composer_rows):
            self.put(screen, input_top + offset, composer_left, ' ' * composer_width, 'input')
            if offset < len(visible_lines):
                self.put(screen, input_top + offset, composer_left + FIELD_PADDING + 2, visible_lines[offset], 'input', input_width)
        if not modal:
            from .composer import attachment_span
            for item in terminal.pending_attachments:
                span = attachment_span(item, draft)
                if not span:
                    continue
                for index in range(*span):
                    row, column = layout.positions[index]
                    if input_start <= row < input_start + composer_rows:
                        self.put(screen, input_top + row - input_start, composer_left + FIELD_PADDING + 2 + column,
                                 draft[index], 'input_blue', 1)
        target = ('rename' if terminal.rename_target else 'question' if terminal.question and terminal.question.custom
                  else 'draft' if not modal else None)
        if target:
            hit_layout = layout_input(visible_lines[0], input_width) if modal else layout
            terminal.input_hitbox = {'chat_id': terminal.chat['id'], 'size': (height, width),
                'text': draft, 'target': target, 'top': input_top, 'left': composer_left,
                'text_left': composer_left + FIELD_PADDING + 2, 'width': composer_width, 'rows': composer_rows, 'start_row': 0 if modal else input_start,
                'start_index': horizontal_start, 'layout': hit_layout}
        self.put(screen, input_top, composer_left + FIELD_PADDING, '↑' if input_start else '›', 'input_green')
        if input_start + composer_rows < len(layout.lines) and not modal:
            self.put(screen, input_top + composer_rows - 1, composer_left + FIELD_PADDING, '↓', 'input_muted')
        # Fora dos modais, rodapé, campo e conversa compartilham as mesmas margens.
        footer_left, footer_width = ((2, width - 5) if modal else (transcript_left, width - transcript_left - 3) if sidebar
                                     else (transcript_left, transcript_width))
        if terminal.credits_status == 'unsupported' and terminal.backend == 'openrouter':
            credits = 'Créditos: CLI'
        credit_width = min(len(credits), max(12, footer_width - 17))
        if len(credits) > credit_width and isinstance(terminal.credits, CreditBalance) and terminal.credits.remaining is not None:
            scope = 'Conta' if terminal.credits.scope == 'account' else 'Limite'
            credits = f'{scope}: US$ {terminal.credits.remaining:.2f}'
        credits = fit_cells(credits, credit_width)
        context_width = footer_width - cell_width(credits) - 2
        context, context_style = terminal.context_label(context_width)
        # Medidores em peso normal: só a cor de aviso deve chamar atenção.
        calm = {'green': 'ok'}
        self.put(screen, height - 2, footer_left, context, calm.get(context_style, context_style), context_width)
        self.put(screen, height - 2, footer_left + footer_width - cell_width(credits), credits, calm.get(credit_style, credit_style))
        hints = ('Enter salvar · Esc cancelar · Ctrl+U limpar' if terminal.rename_target else
                 '↑↓ PgUp/PgDn ler · A aprovar · E pedir edição · T plano técnico · Esc lista' if terminal.browser and terminal.browser_mode == 'contracts' and terminal.review['reading'] else
                 '↑↓ escolher · Enter ler · PgUp/PgDn rolar · A aprovar · E pedir edição · N novo · Tab chats · Esc voltar' if terminal.browser and terminal.browser_mode == 'contracts' else
                 'Enter coordenador · X interromper · Esc lista · PgUp/PgDn ler subagente' if terminal.agent_preview and terminal.browser else
                 '↑↓ escolher · Enter abrir · X interromper subagente · Tab contratos · Esc voltar' if terminal.browser and terminal.browser_mode == 'agents' else
                 '↑↓ escolher · Enter abrir · N novo chat · Tab agentes/contratos · Esc voltar' if terminal.browser else
                 'Aguarde a validação…' if terminal.settings and terminal.settings.pending else
                 '↑↓/Tab escolher · Enter responder · Esc pular · PgUp/PgDn ler' if terminal.question else
                 '↑↓ escolher · Enter abrir/salvar · Esc voltar/cancelar' if terminal.settings else
                 'Enter salvar · Esc cancelar · Ctrl+U limpar' if terminal.rename_target else
                 ('↑↓ escolher · Tab completar · Enter executar · Esc fechar'
                  if terminal.completion.local_command(terminal.draft) else
                  '↑↓ escolher · Tab/Enter inserir · Esc fechar') if completing else
                 ('y permitir · a sempre · t família · n recusar · PgUp/PgDn revisar' if getattr(terminal.approval[0], 'family', ()) else
                  'y permitir · a sempre · n recusar · PgUp/PgDn revisar' if getattr(terminal.approval[0], 'remember', ()) else
                  'y permitir · n recusar · PgUp/PgDn revisar') if terminal.approval else
                 '↑↓ selecionar · Enter retomar · R renomear · Del excluir · Esc voltar' if terminal.browser else
                 'Enter orientar · Ctrl+J linha · PgUp/PgDn rolar · Ctrl+C parar' if terminal.busy else
                 'Ctrl+V cola · Ctrl+S captura · Enter envia · ' + newline_hint() + ' linha · / comandos · $ skills')
        if terminal.active_agents and not terminal.agent_panel_area and not modal:
            hints = f'{len(terminal.active_agents)} subagentes · Shift+←/Tab · ' + hints
        if terminal.computer and terminal.computer.resume_requested and not modal:
            hints = 'Ctrl+C parar · Ctrl+G revogar · $computer pause/resume'
        # Keep text selection discoverable even after a worker replaces the notice.
        mouse_hint = 'F6 seleção' if terminal.mouse_enabled else 'F6 cliques'
        gesture = 'Shift+arraste' if terminal.mouse_enabled else 'Arraste'
        copy_hint = f'{gesture} · {copy_shortcut()} copia'
        if width >= 112 and len(hints) + len(copy_hint) + 3 <= footer_width:
            hints += ' · ' + copy_hint
        if len(hints) + len(mouse_hint) + 3 <= footer_width:
            hints += ' · ' + mouse_hint
        self.put(screen, height - 1, footer_left, fit_notice(hints, footer_width), 'muted', footer_width)
        if terminal.rename_target or (not terminal.approval and not terminal.browser):
            if terminal.settings and terminal.settings.page == 'custom':
                _, custom_cursor = input_window(terminal.settings.query, len(terminal.settings.query),
                                                max(1, width - 15))
                screen.move(top + 5, min(width - 2, FIELD_MARGIN + FIELD_PADDING + 2 + custom_cursor))
            elif not terminal.settings:
                screen.move(input_top + cursor_row - input_start, min(width - 2, composer_left + FIELD_PADDING + 2 + cursor_column))
        screen.refresh()
