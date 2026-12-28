import curses
from io import StringIO
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch

from centaur_cli.appearance import TerminalView, cell_width
from centaur_cli.composer import layout_input
from centaur_cli.history import ChatStore
from centaur_cli.keyboard import KEY_NEWLINE, KEY_IGNORE, KEY_FOCUS_IN, KEY_FOCUS_OUT, PastedText, KeyboardReader, keyboard_protocol, read_key
from centaur_cli.terminal import Terminal
from test_terminal_settings import Screen


class InputScreen:
    def __init__(self, keys): self.keys, self.timeouts = list(keys), []
    def get_wch(self):
        if not self.keys: raise curses.error()
        return self.keys.pop(0)
    def timeout(self, value): self.timeouts.append(value)


class KeyboardTests(unittest.TestCase):
    def test_plain_csi_and_application_arrows_are_not_inserted_as_text(self):
        for prefix in ('\x1b[', '\x1bO'):
            for suffix, expected in (('A', curses.KEY_UP), ('B', curses.KEY_DOWN),
                                     ('C', curses.KEY_RIGHT), ('D', curses.KEY_LEFT),
                                     ('H', curses.KEY_HOME), ('F', curses.KEY_END)):
                self.assertEqual(read_key(InputScreen(prefix + suffix)), expected)
        for name, expected in ((b'kxIN', KEY_FOCUS_IN), (b'kxOUT', KEY_FOCUS_OUT)):
            with patch('centaur_cli.keyboard.curses.keyname', return_value=name):
                self.assertEqual(read_key(InputScreen([591])), expected)

    def test_shift_enter_encodings_ctrl_shortcuts_and_release(self):
        for sequence in ('\x1b[13;2u', '\x1b[13;2:1u', '\x1b[13;2:2u', '\x1b[13;66u', '\x1b[27;2;13~'):
            self.assertEqual(read_key(InputScreen(sequence)), KEY_NEWLINE, sequence)
        for sequence, expected in [('\x1b[13u', '\r'), ('\x1b[13;1u', '\r'),
                                  ('\x1b[99;5u', '\x03'), ('\x1b[27;5;106~', '\n'),
                                  ('\x1b[13;1:2u', KEY_IGNORE), ('\x1b[13;65:2u', KEY_IGNORE),
                                  ('\x1b[13;2:3u', KEY_IGNORE), ('\x1b[1;2D', curses.KEY_SLEFT),
                                  ('\x1b[I', KEY_FOCUS_IN), ('\x1b[O', KEY_FOCUS_OUT)]:
            self.assertEqual(read_key(InputScreen(sequence)), expected, sequence)

    def test_incomplete_protocol_is_not_replayed_as_draft_text(self):
        screen = InputScreen('\x1b[13;')
        with patch('centaur_cli.keyboard.curses.unget_wch') as restore:
            self.assertEqual(read_key(screen, 80), KEY_IGNORE)
        restore.assert_not_called()
        self.assertEqual(screen.timeouts[-1], 80)

    def test_shift_space_inserts_line_without_changing_plain_space_or_releases(self):
        for sequence in ('\x1b[32;2u', '\x1b[32;2;32u', '\x1b[32;2:1;32u',
                         '\x1b[32;2:2;32u', '\x1b[32;66;32u', '\x1b[27;2;32~'):
            self.assertEqual(read_key(InputScreen(sequence)), KEY_NEWLINE, sequence)
        for sequence, expected in ((' ', ' '), ('\x1b[32u', ' '), ('\x1b[32;;32u', ' '),
                                   ('\x1b[32;2:3;32u', KEY_IGNORE)):
            self.assertEqual(read_key(InputScreen(sequence)), expected)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        terminal = Terminal(Path(temporary.name), 'model', ChatStore(temporary.name), None)
        terminal.draft = 'antes depois'
        terminal.cursor = 5
        with patch.object(terminal, 'start_work') as start:
            terminal.handle(read_key(InputScreen('\x1b[32;2;32u')))
        self.assertEqual(terminal.draft, 'antes\n depois')
        self.assertEqual(terminal.cursor, 6)
        self.assertFalse(terminal.chat['messages'])
        start.assert_not_called()

    def test_all_key_reporting_preserves_actual_unicode_text_and_ctrl_shortcuts(self):
        for sequence, expected in (('\x1b[97;2;65u', 'A'), ('\x1b[49;2;33u', '!'),
                                   ('\x1b[97;65;65u', 'A'), ('\x1b[97:65;2;65u', 'A'),
                                   ('\x1b[0;;101:769u', 'e\u0301'), ('\x1b[97;1;27721u', '汉'),
                                   ('\x1b[106;5u', '\n'), ('\x1b[118;5u', '\x16'),
                                   ('\x1b[57441;2u', KEY_IGNORE), ('\x1b[57358u', KEY_IGNORE),
                                   ('\x1b[0;;13u', KEY_IGNORE), ('\x1b[0;;1114112u', KEY_IGNORE),
                                   ('\x1b[97;2:3;65u', KEY_IGNORE), ('\x1b[57414u', '\r'),
                                   ('\x1b[57417;2u', curses.KEY_SLEFT), ('\x1b[57426u', curses.KEY_DC)):
            self.assertEqual(read_key(InputScreen(sequence)), expected, sequence)

    def test_modified_enter_survives_gaps_at_every_boundary(self):
        for sequence in ('\x1b\r', '\x1b[13;2u', '\x1b[27;2;13~', '\x1b[32;2;32u', '\x1b[27;2;32~'):
            for split in range(1, len(sequence)):
                with self.subTest(sequence=sequence, split=split):
                    reader = KeyboardReader()
                    screen = InputScreen(sequence[:split])
                    with patch('centaur_cli.keyboard.time.monotonic', return_value=10):
                        self.assertEqual(reader.read(screen, 40), KEY_IGNORE)
                    screen.keys.extend(sequence[split:])
                    with patch('centaur_cli.keyboard.time.monotonic', return_value=10.1):
                        self.assertEqual(reader.read(screen, 40), KEY_NEWLINE)
                    self.assertIsNone(reader.escape)
                    self.assertEqual(screen.timeouts[-1], 40)

    def test_standalone_escape_and_expired_protocol_have_bounded_wait(self):
        for prefix, expected in (('\x1b', '\x1b'), ('\x1b[13;', KEY_IGNORE)):
            reader = KeyboardReader()
            screen = InputScreen(prefix)
            with patch('centaur_cli.keyboard.time.monotonic', return_value=10):
                self.assertEqual(reader.read(screen), KEY_IGNORE)
            with patch('centaur_cli.keyboard.time.monotonic', return_value=10.3):
                self.assertEqual(reader.read(screen), expected)
            screen.keys.append('x')
            self.assertEqual(reader.read(screen), 'x')

    def test_resize_cancel_and_damaged_frame_do_not_submit(self):
        reader = KeyboardReader()
        screen = InputScreen(list('\x1b[13;') + [curses.KEY_RESIZE])
        self.assertEqual(reader.read(screen), curses.KEY_RESIZE)
        screen.keys.extend('2u')
        self.assertEqual(reader.read(screen), KEY_NEWLINE)
        screen.keys.extend('\x1b[13;\r')
        self.assertEqual(reader.read(screen), KEY_IGNORE)
        screen.keys.extend('\x1b[13;\x03')
        self.assertEqual(reader.read(screen), '\x03')
        self.assertIsNone(reader.escape)

    def test_multiline_paste_is_atomic_and_continues_across_reads(self):
        reader = KeyboardReader()
        screen = InputScreen('\x1b[200~first\r\nsecond\t')
        self.assertEqual(reader.read(screen), KEY_IGNORE)
        screen.keys.extend(list('third\x1b[201~'))
        self.assertEqual(reader.read(screen), PastedText('first\nsecond    third'))
        self.assertIsNone(reader.paste)
        self.assertEqual(screen.timeouts[-1], 100)

    def test_resize_and_cancel_during_paste(self):
        reader = KeyboardReader()
        screen = InputScreen(list('\x1b[200~abc') + [curses.KEY_RESIZE])
        self.assertEqual(reader.read(screen), curses.KEY_RESIZE)
        screen.keys.append('\x03')
        self.assertEqual(reader.read(screen), '\x03')
        self.assertIsNone(reader.paste)

    def test_keyboard_modes_restore_on_exception_and_skip_redirected_output(self):
        class TTY(StringIO):
            def isatty(self): return True
        stream = TTY()
        with self.assertRaises(RuntimeError):
            with keyboard_protocol(stream): raise RuntimeError('fixture')
        self.assertEqual(stream.getvalue(), '\x1b[>25u\x1b[>4;2m\x1b[?2004h\x1b[?1004h\x1b[?1004l\x1b[?2004l\x1b[>4m\x1b[<1u')
        stream = StringIO()
        with keyboard_protocol(stream): pass
        self.assertEqual(stream.getvalue(), '')

    def test_plain_keyboard_prompt_restores_outer_protocol_on_failure(self):
        class TTY(StringIO):
            def isatty(self): return True
        stream = TTY()
        with keyboard_protocol(stream):
            with self.assertRaises(RuntimeError):
                with keyboard_protocol(stream, plain=True):
                    raise RuntimeError('fixture')
        self.assertEqual(stream.getvalue(),
            '\x1b[>25u\x1b[>4;2m\x1b[?2004h\x1b[?1004h'
            '\x1b[>0u\x1b[>4m\x1b[?2004l\x1b[?1004l'
            '\x1b[<1u\x1b[>4;2m\x1b[?2004h\x1b[?1004h'
            '\x1b[?1004l\x1b[?2004l\x1b[>4m\x1b[<1u')


class ComposerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = ChatStore(self.root)
        self.terminal = Terminal(self.root, 'model', self.store, None)

    def test_prompt_history_moves_backward_forward_and_restores_empty_or_current_draft(self):
        terminal = self.terminal
        terminal.chat['messages'] = [
            {'role': 'user', 'content': '$spec primeira'},
            {'role': 'assistant', 'content': 'Resposta'},
            {'role': 'user', 'content': 'segunda\nlinha'}]
        original = [dict(m) for m in terminal.chat['messages']]
        for draft in ('', 'rascunho atual'):
            terminal.draft = draft
            terminal.cursor = min(3, len(draft))
            cursor = terminal.cursor
            terminal.handle(curses.KEY_UP)
            self.assertEqual(terminal.draft, 'segunda\nlinha')
            terminal.handle(curses.KEY_UP)
            self.assertEqual(terminal.draft, '$spec primeira')
            terminal.handle(curses.KEY_UP)
            self.assertEqual(terminal.draft, '$spec primeira')
            terminal.handle(curses.KEY_DOWN)
            self.assertEqual(terminal.draft, 'segunda\nlinha')
            terminal.handle(curses.KEY_DOWN)
            self.assertEqual((terminal.draft, terminal.cursor), (draft, cursor))
            self.assertEqual(terminal.chat['messages'], original)
        terminal.draft = ''
        terminal.handle(curses.KEY_UP)
        terminal.handle('!')
        self.assertIsNone(terminal.prompt_history)
        self.assertEqual(terminal.chat['messages'], original)

    def test_soft_wrap_preserves_spaces_wide_characters_and_combining_marks(self):
        text = 'ab  汉e\u0301字end'
        layout = layout_input(text, 6)
        self.assertEqual(''.join(layout.lines), text)
        self.assertTrue(all(cell_width(line) <= 6 for line in layout.lines))
        self.assertEqual(layout.positions[7], layout.positions[6])

    def test_explicit_blank_lines_and_exact_width_keep_insertion_point_visible(self):
        self.assertEqual(layout_input('abc\n\nend\n', 8).lines, ['abc', '', 'end', ''])
        layout = layout_input('abcd', 4)
        self.assertEqual(layout.lines, ['abcd', ''])
        self.assertEqual(layout.positions[-1], (1, 0))

    def test_newline_at_cursor_does_not_submit_or_complete_skill(self):
        terminal = self.terminal
        terminal.draft = 'Execute $ru'
        with patch.object(terminal, 'start_work') as start:
            terminal.handle(KEY_NEWLINE)
            self.assertEqual(terminal.draft, 'Execute $ru\n')
            terminal.cursor = 7
            terminal.handle('\n')
            self.assertEqual(terminal.draft, 'Execute\n $ru\n')
            start.assert_not_called()
        self.assertFalse(terminal.chat['messages'])

    def test_enter_submits_whole_multiline_message_once(self):
        terminal = self.terminal
        terminal.draft = '$config é assunto\nsegunda linha'
        with patch.object(terminal, 'start_work') as start:
            terminal.handle('\r')
            start.assert_called_once()
        self.assertEqual(terminal.chat['messages'][0]['content'], '$config é assunto\nsegunda linha')
        self.assertNotIn('\n', terminal.chat['title'])
        self.assertEqual(terminal.draft, '')

    def test_paste_preserves_content_and_never_confirms_an_approval(self):
        terminal = self.terminal
        terminal.draft = 'prefixsuffix'
        terminal.cursor = 6
        terminal.handle(PastedText('first\nsecond'))
        self.assertEqual(terminal.draft, 'prefixfirst\nsecondsuffix')
        self.assertFalse(terminal.chat['messages'])
        answer = queue.Queue()
        terminal.approval = ('Aprovar?', answer)
        terminal.handle(PastedText('y\n'))
        self.assertTrue(answer.empty())
        self.assertIsNotNone(terminal.approval)

    def test_vertical_movement_remembers_column_across_short_lines(self):
        terminal = self.terminal
        terminal.draft = 'abcdef\nx\nabcdef'
        terminal.handle(curses.KEY_UP)
        self.assertEqual(terminal.cursor, 8)
        terminal.handle(curses.KEY_UP)
        self.assertEqual(terminal.cursor, 6)
        terminal.handle(curses.KEY_DOWN)
        terminal.handle(curses.KEY_DOWN)
        self.assertEqual(terminal.cursor, len(terminal.draft))
        self.assertEqual(terminal.scroll, 0)

    def test_backspace_and_delete_edit_explicit_line_boundaries(self):
        terminal = self.terminal
        terminal.draft = 'first\nsecond'
        terminal.cursor = 6
        terminal.handle(curses.KEY_BACKSPACE)
        self.assertEqual(terminal.draft, 'firstsecond')
        terminal.insert_text('\n')
        terminal.handle(curses.KEY_LEFT)
        terminal.handle(curses.KEY_DC)
        self.assertEqual(terminal.draft, 'firstsecond')

    def test_three_row_bar_grows_and_scrolls_while_preserving_draft_on_resize(self):
        terminal = self.terminal
        view = TerminalView()
        screen = Screen((24, 80))
        view.draw(screen, terminal)
        bars = [row for row, column, text, _ in screen.output if column == 3 and len(text) == 74 and text.isspace()]
        self.assertEqual(bars, [19, 20, 21])
        terminal.draft = '\n'.join(f'linha {i}' for i in range(15))
        expected = terminal.draft
        for size in ((24, 80), (12, 40), (34, 120)):
            screen = Screen(size)
            view.draw(screen, terminal)
            self.assertIn('linha 14', screen.text())
            self.assertIn('↑', screen.text())
            self.assertEqual(terminal.draft, expected)
            self.assertLess(screen.cursor[0], size[0] - 2)
        terminal.handle(curses.KEY_HOME)
        screen = Screen((24, 80))
        view.draw(screen, terminal)
        self.assertIn('linha 0', screen.text())
        self.assertIn('↓', screen.text())
        self.assertEqual(screen.cursor[1], 7)


class WheelTests(unittest.TestCase):
    """Roda do mouse com o ponteiro livre: o emulador a entrega como rajada de setas."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.terminal = Terminal(Path(temporary.name), 'model', ChatStore(temporary.name), None)
        self.terminal.scroll_limit = 100

    def reader(self, *keys):
        keys = list(keys)
        return lambda seconds: keys.pop(0) if keys else None

    def test_burst_of_identical_arrows_scrolls_and_a_single_arrow_stays_a_key(self):
        up, down = curses.KEY_UP, curses.KEY_DOWN
        self.assertEqual(self.terminal.wheel(up, self.reader()), (False, None))  # Tecla: segue para o compositor.
        self.assertEqual(self.terminal.scroll, 0)
        self.assertEqual(self.terminal.wheel(up, self.reader(up, up)), (True, None))
        self.assertEqual(self.terminal.scroll, 3)
        # Logo após uma rajada, setas avulsas ainda são da roda (rolagem suave); a tecla lida a mais é devolvida.
        self.assertEqual(self.terminal.wheel(down, self.reader('x')), (True, 'x'))
        self.assertEqual(self.terminal.scroll, 2)
        self.terminal.wheel_until = 0
        self.assertEqual(self.terminal.wheel(down, self.reader(up)), (False, up))
        self.assertEqual(self.terminal.wheel('a', self.reader(up)), (False, None))

    def test_smooth_scroll_waits_longer_for_the_second_arrow_only_on_a_single_line_draft(self):
        from centaur_cli.terminal import WHEEL_GAP, WHEEL_SMOOTH_GAP
        waits = []

        def reader(*keys):
            keys = list(keys)
            return lambda seconds: (waits.append(seconds), keys.pop(0) if keys else None)[1]
        up = curses.KEY_UP
        # Uma seta por quadro (touchpad, Wayland): a segunda chega depois do intervalo antigo de 8 ms.
        self.assertEqual(self.terminal.wheel(up, reader(up)), (True, None))
        self.assertEqual(waits[0], WHEEL_SMOOTH_GAP)
        self.terminal.wheel_until, waits[:] = 0, []
        self.terminal.draft = 'linha um\nlinha dois'  # No texto de várias linhas, ↑ move o cursor: sem espera extra.
        self.terminal.wheel(up, reader())
        self.assertEqual(waits[0], WHEEL_GAP)

    def test_wheel_never_steals_arrows_from_lists_or_mouse_mode(self):
        up = curses.KEY_UP
        for attribute, value in (('mouse_enabled', True), ('browser', True), ('rename_target', {'id': 'x'})):
            terminal = self.terminal
            previous = getattr(terminal, attribute)
            setattr(terminal, attribute, value)
            self.assertEqual(terminal.wheel(up, self.reader(up, up)), (False, None), attribute)
            setattr(terminal, attribute, previous)
        self.assertEqual(self.terminal.scroll, 0)

    def test_wheel_scrolls_a_long_confirmation(self):
        self.terminal.approval = ('Executar?', None)
        self.assertEqual(self.terminal.wheel(curses.KEY_UP, self.reader(curses.KEY_UP)), (True, None))
        self.assertEqual(self.terminal.scroll, 2)
        self.terminal.wheel(curses.KEY_DOWN, self.reader(*[curses.KEY_DOWN] * 5))
        self.assertEqual(self.terminal.scroll, 0)


class NewlineHintTests(unittest.TestCase):
    """A dica de nova linha mostra o atalho que funciona no terminal: Shift+Enter só onde ele é distinguível."""

    def setUp(self):
        from centaur_cli import keyboard
        self.keyboard = keyboard
        saved = dict(keyboard.SUPPORT), keyboard.SHIFT.enabled
        self.addCleanup(lambda: (keyboard.SUPPORT.update(saved[0]), setattr(keyboard.SHIFT, 'enabled', saved[1])))
        keyboard.SUPPORT.update(kitty=False, modify_other_keys=0, modified_enter=False)
        keyboard.SHIFT.enabled = False

    def test_terminal_answers_decide_the_hint(self):
        keyboard = self.keyboard
        self.assertEqual(keyboard.newline_hint(), 'Alt+Enter')  # GNOME Terminal/VTE: Enter e Shift+Enter iguais.
        self.assertEqual(keyboard.decode_sequence('[>4;2m'), keyboard.KEY_IGNORE)
        self.assertEqual(keyboard.newline_hint(), 'Shift+Enter')
        keyboard.SUPPORT['modify_other_keys'] = 0
        self.assertEqual(keyboard.decode_sequence('[?1u'), keyboard.KEY_IGNORE)
        self.assertTrue(keyboard.SUPPORT['kitty'])
        keyboard.SUPPORT['kitty'] = False
        self.assertEqual(keyboard.decode_sequence('[13;2u'), keyboard.KEY_NEWLINE)
        self.assertEqual(keyboard.newline_hint(), 'Shift+Enter')
