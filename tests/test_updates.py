"""Versão no cabeçalho, detecção de release nova e /upgrade sem trocar instalador, extras ou código local."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from centaur_cli import __version__, updates
from centaur_cli.history import ChatStore
from centaur_cli.terminal import Terminal
from test_terminal_settings import Screen


class Response(io.BytesIO):
    def __init__(self, body=b'', url=''):
        super().__init__(body)
        self.url = url

    def geturl(self):
        return self.url


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def terminal(self):
        return Terminal(self.root, 'main', ChatStore(self.root), None)

    def submit(self, terminal, text):
        terminal.draft = text
        return terminal.submit()

    def test_versions_compare_by_number_and_reject_anything_else(self):
        self.assertTrue(updates.newer('0.10.0', '0.9.9'))
        self.assertFalse(updates.newer('0.13', '0.13.0'))
        self.assertFalse(updates.newer('0.12.9', '0.13.0'))
        self.assertFalse(updates.newer('1.0; rm', '0.13.0'))

    def test_latest_comes_from_the_release_redirect(self):
        page = 'https://github.com/Dalistor/Centaur-Driven/releases/'
        with patch('centaur_cli.updates.urlopen', return_value=Response(url=page + 'tag/cli-v0.14.0')) as request:
            self.assertEqual(updates.latest_version(), '0.14.0')
        self.assertEqual(request.call_args.args[0].get_method(), 'HEAD')
        for answer in ({'return_value': Response(url=page + 'tag/outra-1.0')}, {'side_effect': OSError('sem rede')}):
            with patch('centaur_cli.updates.urlopen', **answer), self.assertRaises(RuntimeError):
                updates.latest_version()

    def test_installation_keeps_the_tool_and_extras_and_spares_source_checkouts(self):
        self.assertTrue(updates.installation().source)  # Os testes rodam do repositório.
        with patch('centaur_cli.updates.source_folder', return_value=''):
            self.assertEqual(updates.installation(self.root), updates.Installation())
            (self.root / 'pipx_metadata.json').write_text(json.dumps({'main_package': {
                'package': 'centaur-cli', 'package_or_url': 'centaur-cli[attachments,computer] @ file:///tmp/x.whl'}}))
            self.assertEqual(updates.installation(self.root), updates.Installation('pipx', ('attachments', 'computer')))
            (self.root / 'pipx_metadata.json').write_text('{')
            self.assertEqual(updates.installation(self.root), updates.Installation())
            (self.root / 'uv-receipt.toml').write_text(
                '[tool]\nrequirements = [{ name = "centaur-cli", extras = ["attachments"], path = "/tmp/x.whl" }]\n')
            self.assertEqual(updates.installation(self.root), updates.Installation('uv', ('attachments',)))

    def test_install_runs_the_release_script_and_confirms_the_version_in_use(self):
        current = updates.Installation('pipx', ('attachments',))
        def install(script, shown='centaur 9.9.9', code=0):
            with patch('centaur_cli.updates.urlopen', return_value=Response(script)) as request, \
                    patch('centaur_cli.updates.subprocess.run', side_effect=[Mock(returncode=code), Mock(stdout=shown)]) as run:
                try:
                    updates.install('9.9.9', current)
                finally:
                    self.calls = run.call_args_list
                    self.url = request.call_args.args[0].full_url
        install(b'#!/bin/sh\n')
        self.assertIn('/cli-v9.9.9/install.sh', self.url)
        environment = self.calls[0].kwargs['env']
        self.assertEqual([environment[name] for name in ('CENTAUR_VERSION', 'CENTAUR_INSTALLER', 'CENTAUR_EXTRAS', 'CENTAUR_COMPANIONS')],
                         ['9.9.9', 'pipx', 'attachments', 'none'])
        with self.assertRaisesRegex(RuntimeError, 'nada foi alterado'):
            install(b'<html>')
        self.assertEqual(self.calls, [])
        with self.assertRaisesRegex(RuntimeError, 'instalador falhou'):
            install(b'#!/bin/sh\n', code=1)
        with self.assertRaisesRegex(RuntimeError, 'outra versão'):
            install(b'#!/bin/sh\n', shown='centaur 0.1.0')
        with self.assertRaises(RuntimeError):
            updates.install('9.9.9', updates.Installation(source='/repo'))

    def test_header_shows_the_version_and_the_available_update(self):
        terminal = self.terminal()
        for size in ((30, 100), (24, 80), (14, 44)):
            terminal.update_available = ''
            screen = Screen(size)
            terminal.view.draw(screen, terminal)
            self.assertIn(f'v{__version__}', screen.text())
            self.assertNotIn(f'v{__version__} →', screen.text())
            terminal.update_available = '9.9.9'
            screen = Screen(size)
            terminal.view.draw(screen, terminal)
            self.assertIn(f'v{__version__} → 9.9.9' + (' · /upgrade' if size[1] >= 80 else ''), screen.text())

    def test_command_checks_then_installs_only_when_it_is_safe(self):
        terminal = self.terminal()
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            self.assertIsNone(self.submit(terminal, '/upgrade'))
            thread.assert_called_once()
        terminal.ui_events.put(('update_checked', (__version__, '', True)))
        terminal.drain_events()
        self.assertIn('mais recente', terminal.notice)
        terminal.ui_events.put(('update_checked', ('', 'sem rede', True)))
        terminal.drain_events()
        self.assertIn('sem rede', terminal.notice)
        terminal.ui_events.put(('update_checked', ('9.9.9', '', False)))
        terminal.drain_events()
        self.assertEqual(terminal.update_available, '9.9.9')
        self.assertIn('/upgrade instala', terminal.notice)
        self.assertIsNone(self.submit(terminal, '/upgrade'))
        self.assertIn('git -C', terminal.notice)  # Código local não é substituído.
        with patch('centaur_cli.terminal.updates.installation', return_value=updates.Installation('uv')):
            terminal.busy = True
            self.assertIsNone(self.submit(terminal, '/upgrade'))
            self.assertIn('Aguarde', terminal.notice)
            terminal.busy = False
            self.assertEqual(self.submit(terminal, '/upgrade'), 'upgrade')
        self.assertFalse(terminal.chat['messages'])

    def test_update_stays_the_folder_skill_and_upgrade_is_only_the_command(self):
        terminal = self.terminal()
        terminal.update_available = '9.9.9'
        with patch('centaur_cli.terminal.check_support'), patch.object(terminal, 'start_work') as start:
            self.submit(terminal, '$update')
            start.assert_called_once()
            self.assertEqual(terminal.chat['messages'][-1]['content'], '$update')  # Vai para a IA, com a skill.
            for typed, hint in (('/update', '$update'), ('/upgrade já', 'sem texto')):
                self.submit(terminal, typed)
                self.assertIn(hint, terminal.notice)
            start.assert_called_once()
        completion = self.terminal().completion
        completion.update('$up')
        self.assertEqual(completion.options, ['update'])  # $ é skill; / é comando.
        completion.update('/up')
        self.assertEqual(completion.options, ['upgrade'])
        self.assertTrue(completion.local_command('/up'))
        terminal = self.terminal()
        with patch.object(terminal, 'upgrade_command') as command:
            self.submit(terminal, '$upgrade')  # Forma da 1.14.0, aceita como nos outros comandos.
            command.assert_called_once()

    def test_failure_returns_to_the_chat_and_success_says_how_to_reopen(self):
        terminal = self.terminal()
        terminal.update_available = '9.9.9'
        with patch('centaur_cli.terminal.curses'), patch('centaur_cli.terminal.keyboard_protocol'), \
                patch('builtins.print'), patch('builtins.input', return_value=''), \
                patch('centaur_cli.terminal.updates.install') as install:
            self.assertIn('centaur ' + str(self.root), terminal.run_upgrade(Mock()))
            install.side_effect = RuntimeError('o instalador falhou')
            self.assertIsNone(terminal.run_upgrade(Mock()))
        self.assertIn('Erro na atualização: o instalador falhou', terminal.notice)

    def test_automatic_check_can_be_turned_off_and_does_not_repeat(self):
        terminal = self.terminal()
        with patch('centaur_cli.terminal.threading.Thread') as thread:
            with patch.dict(os.environ, {'CENTAUR_UPDATE_CHECK': 'off'}):
                terminal.request_update_check()
                thread.assert_not_called()
            with patch.dict(os.environ, {'CENTAUR_UPDATE_CHECK': ''}):
                terminal.request_update_check()
                terminal.update_checking = False
                terminal.request_update_check()
                thread.assert_called_once()


if __name__ == '__main__':
    unittest.main()
