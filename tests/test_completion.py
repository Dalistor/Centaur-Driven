import curses
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from centaur_cli.agent import project_prompt
from centaur_cli.completion import COMMANDS, SkillCompletion, canonical, command_prefix, unknown_command
from centaur_cli.history import ChatStore
from centaur_cli import skill_catalog
from centaur_cli.skill_catalog import additional_names
from centaur_cli.terminal import Terminal, bell_wanted
from centaur_cli.tools import ProjectTools


class CompletionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.terminal = Terminal(self.root, 'test', ChatStore(self.root), None)

    def put(self, path, body):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding='utf-8')

    def type(self, text):
        for char in text:
            self.terminal.handle(char)

    def test_every_local_command_answers_to_slash_and_completes_at_the_start_only(self):
        completion = self.terminal.completion
        completion.update('/')
        self.assertEqual(completion.options, [name for name in COMMANDS if name != 'upgrade'])  # Uma tabela: autocomplete, /help e reconhecimento.
        completion.update('/re')
        self.assertEqual(completion.options, ['rename', 'retry', 'rewind', 'revoke'])
        self.assertTrue(completion.local_command('/re'))
        completion.update('veja src/re')
        self.assertFalse(completion.visible)
        completion.update('abra /re')  # No meio da frase, / é caminho.
        self.assertFalse(completion.visible)
        self.assertEqual((canonical('$config claude'), canonical('$spec x'), canonical('texto $config')),
                         ('/config claude', '$spec x', 'texto $config'))
        self.type('/wi')
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            self.terminal.handle('\r')  # Um Enter completa e executa, sem chamar o modelo.
            thread.assert_not_called()
        self.assertTrue(self.terminal.wide_chat)
        self.assertFalse(self.terminal.chat['messages'])

    def test_help_lists_commands_without_touching_the_conversation_and_typos_are_not_sent(self):
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            self.terminal.busy = True  # Funciona durante a execução.
            self.terminal.draft = '/help'
            self.terminal.submit()
            shown = '\n'.join(str(line) for line in self.terminal.lines(120))
            for name in COMMANDS:
                self.assertIn(command_prefix(name) + name, self.terminal.diagnostic_report)
            self.assertIn('Ctrl+O', self.terminal.diagnostic_report)
            self.assertIn('$run', self.terminal.diagnostic_report)
            self.assertIn('/retry', shown)
            self.terminal.draft = '/help'
            self.terminal.submit()
            self.assertIsNone(self.terminal.diagnostic_report)
            self.terminal.busy = False
            self.terminal.draft = '/stauts'
            self.terminal.submit()
            self.assertIn('você quis dizer /status?', self.terminal.notice)
            self.assertEqual(self.terminal.draft, '/stauts')  # Fica para corrigir.
            thread.assert_not_called()
        self.assertFalse(self.terminal.chat['messages'])
        self.assertIsNone(unknown_command('/new'))
        self.assertIsNone(unknown_command('/home/user/arquivo.txt'))

    def test_bell_rings_only_when_the_user_is_away_unless_configured(self):
        with patch.dict('os.environ', {'CENTAUR_BELL': ''}):
            self.assertEqual((bell_wanted(True), bell_wanted(False)), (False, True))
        with patch.dict('os.environ', {'CENTAUR_BELL': 'always'}):
            self.assertTrue(bell_wanted(True))
        with patch.dict('os.environ', {'CENTAUR_BELL': 'off'}):
            self.assertFalse(bell_wanted(False))
        self.terminal.events.put(('done', 'Pronto.'))
        self.terminal.drain_events()
        self.assertEqual(self.terminal.attention, ['done'])

    def test_dollar_filters_centaur_skills_and_enter_only_inserts(self):
        self.type('Execute $ru')
        completion = self.terminal.completion
        completion.update(self.terminal.draft)
        self.assertEqual(completion.options, ['run'])
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            self.terminal.handle('\r')
            thread.assert_not_called()
        self.assertEqual(self.terminal.draft, 'Execute $run ')
        self.assertFalse(self.terminal.chat['messages'])

    def test_local_compact_starts_with_one_enter_and_tab_only_completes(self):
        for command in ('$compact', '$comp'):
            with self.subTest(command=command):
                self.terminal.busy = False
                self.terminal.draft = command
                with patch('centaur_cli.terminal.threading.Thread') as thread:
                    self.terminal.handle('\r')
                    thread.return_value.start.assert_called_once()
                    self.assertEqual(thread.call_args.kwargs['target'].__func__, self.terminal.compact.__func__)
                    self.assertIs(thread.call_args.kwargs['args'][0], self.terminal.chat)
                self.assertTrue(self.terminal.busy)
                self.assertEqual(self.terminal.draft, '')
                self.assertFalse(self.terminal.chat['messages'])
        self.terminal.busy = False
        self.terminal.draft = '$comp'
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            self.terminal.handle('\t')
            thread.assert_not_called()
        self.assertEqual(self.terminal.draft, '/compact ')  # Comando local completa com /, mesmo digitado com $.
        self.assertFalse(self.terminal.busy)

    def test_local_config_and_credits_execute_without_second_enter(self):
        self.terminal.draft = '$config'
        self.terminal.handle('\r')
        self.assertIsNotNone(self.terminal.settings)
        self.assertEqual(self.terminal.draft, '')
        self.terminal.handle('\x1b')
        self.terminal.credits_dirty = False
        self.terminal.draft = '$credits'
        self.terminal.handle('\r')
        self.assertTrue(self.terminal.credits_dirty)
        self.assertEqual(self.terminal.draft, '')

    def test_local_command_mention_in_prose_does_not_execute(self):
        self.terminal.draft = 'Explique $compact'
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            self.terminal.handle('\r')
            thread.assert_not_called()
        self.assertEqual(self.terminal.draft, 'Explique $compact ')
        self.assertFalse(self.terminal.busy)

    def test_arrows_select_tab_inserts_and_escape_allows_literal_text(self):
        self.type('$')
        self.terminal.completion.update(self.terminal.draft)
        self.assertEqual(self.terminal.completion.options, skill_catalog.names())  # $ sozinho lista só skills.
        self.terminal.handle(curses.KEY_DOWN)
        choice = self.terminal.completion.options[1]
        self.terminal.handle('\t')
        self.assertEqual(self.terminal.draft, '$' + choice + ' ')
        self.terminal.draft = '$run'
        self.terminal.handle('\x1b')
        self.terminal.completion.update(self.terminal.draft)
        self.assertFalse(self.terminal.completion.visible)
        self.type(' texto')
        self.assertEqual(self.terminal.draft, '$run texto')

    def test_at_only_lists_complete_project_skills_and_reads_their_resources(self):
        self.put('.centaur/skills/custom/SKILL.md', 'Instruções adicionais')
        self.put('.centaur/skills/custom/references/guide.md', 'Guia adicional')
        self.put('.centaur/skills/incomplete/notes.md', 'não é skill')
        self.put('.agents/skills/elsewhere/SKILL.md', 'outro cliente')
        self.type('Use @cu')
        self.terminal.handle('\t')
        self.assertEqual(self.terminal.draft, 'Use @custom ')
        self.assertEqual(additional_names(self.root), ['custom'])
        tools = ProjectTools(self.root, lambda _: False)
        self.assertIn('Instruções adicionais', tools.execute('read_skill', {'path': '@custom/SKILL.md', 'start_line': '1'}))
        self.assertIn('Guia adicional', tools.execute('read_skill', {'path': '@custom/references/guide.md', 'start_line': '1'}))
        self.assertIn('custom', project_prompt(self.root))

    def test_long_agents_file_is_cut_with_a_pointer_to_the_rest(self):
        (self.root / 'AGENTS.md').write_text('regra inicial\n' + 'x' * 20000 + '\nregra final', encoding='utf-8')
        prompt = project_prompt(self.root)
        self.assertIn('regra inicial', prompt)
        self.assertNotIn('regra final', prompt)
        self.assertIn('AGENTS.md cortado pelo harness: 12,000 de 20,026 caracteres', prompt)
        with patch.dict('os.environ', {'CENTAUR_AGENTS_CHARS': '30000'}):
            self.assertIn('regra final', project_prompt(self.root))
            self.assertNotIn('cortado pelo harness', project_prompt(self.root))

    def test_same_name_in_the_open_folder_replaces_the_centaur_skill_and_is_announced(self):
        tools = ProjectTools(self.root, lambda _: False)
        packaged = tools.execute('read_skill', {'path': 'run/SKILL.md', 'start_line': '1'})
        self.assertNotIn('do projeto', packaged.splitlines()[0])
        self.put('.centaur/skills/run/SKILL.md', 'Meu run adicional')
        self.assertIn('Meu run adicional', tools.execute('read_skill', {'path': '@run/SKILL.md', 'start_line': '1'}))
        local = tools.execute('read_skill', {'path': 'run/SKILL.md', 'start_line': '1'})
        self.assertIn('Meu run adicional', local)
        self.assertIn('no lugar da skill do CLI', local.splitlines()[0])
        self.assertIn('no lugar das do CLI: run', Terminal(self.root, 'test', ChatStore(self.root), None).notice)

    def test_subskills_are_not_suggested_and_nonmention_tokens_do_not_open_popup(self):
        completion = SkillCompletion(self.root)
        completion.update('$')
        self.assertNotIn('memory', completion.options)
        for draft in ('mail@example.com', 'echo$PATH', 'Use $run agora', '@ausente'):
            completion.update(draft)
            self.assertFalse(completion.visible)

    def test_additional_resources_cannot_escape_skill_or_project(self):
        self.put('.centaur/skills/custom/SKILL.md', 'custom')
        self.put('.centaur/skills/other/SKILL.md', 'other')
        tools = ProjectTools(self.root, lambda _: False)
        self.assertIn('Erro', tools.execute('read_skill', {'path': '@custom/../other/SKILL.md', 'start_line': '1'}))
        (self.root / '.centaur/skills/external').symlink_to(self.root.parent, target_is_directory=True)
        self.assertNotIn('external', additional_names(self.root))
        (self.root / '.centaur/skills/custom/references').symlink_to(self.root.parent, target_is_directory=True)
        self.assertIn('Erro', tools.execute('read_skill', {'path': '@custom/references/file', 'start_line': '1'}))

    def test_chat_navigation_still_works_while_completion_is_open(self):
        self.type('$')
        self.terminal.handle(curses.KEY_SLEFT)
        self.assertTrue(self.terminal.browser)
        self.terminal.handle('\x1b')
        self.assertFalse(self.terminal.browser)
        self.assertEqual(self.terminal.draft, '$')

    def test_dismissal_is_reset_after_editing_the_draft(self):
        completion = SkillCompletion(self.root)
        completion.update('$run')
        completion.dismiss('$run')
        completion.update('$run')
        self.assertFalse(completion.visible)
        completion.update('')
        completion.update('$run')
        self.assertTrue(completion.visible)

    def test_filter_change_and_backspace_refresh_choices(self):
        self.type('$ru')
        self.terminal.handle(curses.KEY_BACKSPACE)
        self.terminal.completion.update(self.terminal.draft)
        self.assertEqual(self.terminal.completion.options, ['roadmap', 'run'])
        self.terminal.handle('\x15')
        self.type('$sp')
        self.terminal.completion.update(self.terminal.draft)
        self.assertEqual(self.terminal.completion.options, ['spec'])

    def test_status_completion_inserts_a_local_command_without_calling_ai(self):
        self.type('$sta')
        self.terminal.completion.update(self.terminal.draft)
        self.assertEqual(self.terminal.completion.options, ['start-project', 'status'])
        self.terminal.handle(curses.KEY_DOWN)
        self.terminal.handle('\t')
        self.assertEqual(self.terminal.draft, '/status ')
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            self.terminal.handle('\r')
            thread.assert_not_called()
        self.assertIn('Nenhuma spec encontrada', self.terminal.chat['messages'][-1]['content'])


if __name__ == '__main__':
    unittest.main()
