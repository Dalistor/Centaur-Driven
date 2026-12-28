"""/goal: o turno continua até o avaliador independente confirmar a condição, e o terminal gerencia a meta."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from centaur_cli import goal
from centaur_cli.agent import run_turn
from centaur_cli.history import ChatStore
from centaur_cli.terminal import Terminal
from centaur_cli.tools import ProjectTools


class GoalLoopTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = ChatStore(self.root)
        self.chat = self.store.new('main')
        self.chat['messages'] = [{'role': 'user', 'content': '$goal os testes passam'}]

    def client(self, *replies):
        replies = list(replies)
        client = Mock(backend='openrouter', secrets=(), supports_cancellation=False, supports_streaming=False,
                      supports_progress=False, context_windows={})
        client.complete.side_effect = lambda *args, **options: replies.pop(0)
        return client

    def test_turn_continues_until_the_evaluator_confirms_and_then_clears_the_goal(self):
        goal.start(self.chat, 'os testes passam')
        client = self.client({'role': 'assistant', 'content': 'Terminei.'},
                             {'role': 'assistant', 'content': '{"status": "continue", "reason": "nenhum teste foi rodado"}'},
                             {'role': 'assistant', 'content': 'Rodei: 12 passed.'},
                             {'role': 'assistant', 'content': '{"status": "met", "reason": "saída mostra 12 passed"}'})
        run_turn(self.chat, client, ProjectTools(self.root, lambda _: True), self.store, lambda: None)
        self.assertEqual(client.complete.call_count, 4)
        notes = [message for message in self.chat['messages'] if message.get('agent_source') == 'goal']
        self.assertIn('nenhum teste foi rodado', notes[0]['content'])
        self.assertEqual(notes[0]['agent_kind'], 'guidance')  # Orienta o agente no turno seguinte.
        self.assertIn('[Meta atingida]', notes[1]['content'])
        self.assertNotIn('goal', self.chat)
        # O avaliador é uma chamada sem ferramentas, com a condição e o fim da conversa.
        evaluation = client.complete.call_args_list[1]
        self.assertEqual(evaluation.args[2], [])
        self.assertIn('os testes passam', evaluation.args[1][1]['content'])

    def test_blocked_waits_for_the_user_and_the_turn_limit_pauses(self):
        goal.start(self.chat, 'deploy feito')
        client = self.client({'role': 'assistant', 'content': 'Preciso da chave.'},
                             {'role': 'assistant', 'content': '{"status": "blocked", "reason": "falta a credencial"}'})
        run_turn(self.chat, client, ProjectTools(self.root, lambda _: True), self.store, lambda: None)
        self.assertEqual(self.chat['goal']['status'], 'blocked')
        self.assertTrue(goal.resume(self.chat))  # A resposta do usuário destrava.
        self.chat['goal']['limit'] = 1
        self.chat['goal']['turns'] = 0
        client = self.client({'role': 'assistant', 'content': 'Avancei.'}, {'role': 'assistant', 'content': 'lixo'})
        run_turn(self.chat, client, ProjectTools(self.root, lambda _: True), self.store, lambda: None)
        self.assertEqual(self.chat['goal']['status'], 'paused')  # Resposta ilegível conta como continuar; o limite para.
        self.assertFalse(goal.resume(self.chat))
        self.assertTrue(goal.resume(self.chat, explicit=True))

    def test_terminal_command_sets_shows_and_clears_the_goal(self):
        terminal = Terminal(self.root, 'main', self.store, None)
        terminal.draft = '/goal'
        terminal.submit()
        self.assertIn('Nenhuma meta', terminal.notice)
        terminal.draft = '/goal todos os testes passam'
        with patch('centaur_cli.terminal.check_support'), patch.object(terminal, 'start_work') as start:
            terminal.submit()
        start.assert_called_once()
        self.assertEqual(terminal.chat['goal']['condition'], 'todos os testes passam')
        self.assertEqual(terminal.chat['messages'][-1]['content'], '$goal todos os testes passam')  # Leva a skill.
        terminal.draft = '/goal clear'
        terminal.submit()
        self.assertNotIn('goal', terminal.chat)


if __name__ == '__main__':
    unittest.main()
