"""/goal: o turno continua até o avaliador independente confirmar a condição, e o terminal gerencia a meta."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from centaur_cli import goal
from centaur_cli.agent import run_turn
from centaur_cli.agent_runtime import AgentGroup, report_text
from centaur_cli.appearance import TerminalView
from centaur_cli.history import ChatStore
from centaur_cli.interaction import TurnCancelled
from centaur_cli.openrouter import ModelReply
from centaur_cli.subagents import SubagentTools
from centaur_cli.terminal import Terminal
from centaur_cli.tools import ProjectTools
from test_terminal_settings import Screen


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

    def test_goal_check_counts_in_the_spend_of_the_chat(self):
        goal.start(self.chat, 'os testes passam')
        client = self.client(ModelReply({'role': 'assistant', 'content': '{"status": "met", "reason": "ok"}'}, 'main',
                                        {'prompt_tokens': 70, 'completion_tokens': 5}))
        goal.check(self.chat, client)
        self.assertEqual((self.chat['spend']['requests'], self.chat['spend']['input']), (1, 70))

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


class DelegatingClient:
    """Coordenador que delega `children` tasks e encerra o turno; os executores esperam `release`."""
    backend, allows_model_routing, fixed_model = 'claude', False, 'main'
    secrets, context_windows = (), {}

    def __init__(self, verdict='met', children=1):
        self.verdict, self.children = verdict, children
        self.release, self.idle = threading.Event(), threading.Event()
        self.evaluations, self.coordinator = [], 0

    def model_catalog(self):
        return {}

    def redact(self, text):
        return text

    def complete(self, model, messages, tools, **options):
        system = messages[0]['content']
        if system == goal.CHECK_PROMPT:
            self.evaluations.append(json.loads(messages[1]['content']))
            return {'role': 'assistant', 'content': json.dumps({'status': self.verdict, 'reason': 'motivo'})}
        if 'executor de UMA task' in system:
            self.release.wait(10)
            return {'role': 'assistant', 'content': 'Rodei: 12 passed.'}
        self.coordinator += 1
        if self.coordinator == 1:
            return {'role': 'assistant', 'content': '', 'tool_calls': [
                {'id': f'c{index}', 'type': 'function', 'function': {'name': 'delegate_task', 'arguments': json.dumps(
                    {'title': f'T{index}', 'task': 'rode os testes'})}} for index in range(self.children)]}
        self.idle.set()
        return {'role': 'assistant', 'content': 'Aguardando.'}


class GoalSubagentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = ChatStore(self.root)
        self.chat = self.store.new('main')
        self.chat['messages'] = [{'role': 'user', 'content': '$goal os testes passam'}]
        goal.start(self.chat, 'os testes passam')
        self.cancel = threading.Event()
        self.group = AgentGroup(self.root, self.chat['id'], self.cancel)
        self.error = None

    def start(self, client):
        base = ProjectTools(self.root, lambda _: True, cancel_event=self.cancel)
        tools = SubagentTools(base, client, self.chat['id'], lambda _: None, group=self.group, background=True)
        self.progress = []

        def work():
            try:
                run_turn(self.chat, client, tools, self.store, lambda: None, progress=self.progress.append)
            except TurnCancelled as error:
                self.error = error
        thread = threading.Thread(target=work, daemon=True)

        def finish():
            client.release.set()
            thread.join(10)
            self.until(lambda: not self.group.active)
        self.addCleanup(finish)
        thread.start()
        self.assertTrue(client.idle.wait(10))
        self.until(lambda: any('aguardando' in line for line in self.progress))
        return thread

    def until(self, condition):
        deadline = time.monotonic() + 10
        while not condition():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.01)

    def test_goal_waits_for_every_subagent_without_spending_turns(self):
        client = DelegatingClient(children=2)
        thread = self.start(client)
        time.sleep(.3)
        self.assertTrue(thread.is_alive())
        self.assertEqual((client.evaluations, client.coordinator, self.chat['goal']['turns']), ([], 2, 0))
        client.release.set()
        thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(client.coordinator, 3)  # Os dois relatórios chegam juntos.
        self.assertEqual(len(client.evaluations), 1)
        evaluation = client.evaluations[0]
        self.assertEqual([agent['status'] for agent in evaluation['subagentes']], ['reported', 'reported'])
        reports = [item for item in evaluation['conversa'] if item['role'] == 'subagente']
        self.assertEqual(len(reports), 2)
        self.assertIn('12 passed', reports[0]['content'])
        self.assertNotIn('goal', self.chat)

    def test_user_message_clear_and_cancel_end_the_wait(self):
        client = DelegatingClient()
        thread = self.start(client)
        with self.group.lock:
            self.group.queue(self.chat['id'], 'mude o foco', 'usuario', 'guidance')
        self.until(lambda: client.coordinator == 3)  # A mensagem foi tratada com o subagente ainda ativo.
        self.assertEqual((self.group.active, client.evaluations), (1, []))
        goal.clear(self.chat)
        thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual((self.group.active, client.evaluations), (1, []))

    def test_cancel_interrupts_the_wait(self):
        client = DelegatingClient()
        thread = self.start(client)
        self.cancel.set()
        thread.join(10)
        self.assertIsInstance(self.error, TurnCancelled)
        self.assertEqual(client.evaluations, [])

    def test_report_reactivates_a_blocked_goal_but_not_a_paused_one(self):
        for status, expected in (('blocked', 1), ('paused', 0)):
            with self.subTest(status=status):
                goal.start(self.chat, 'os testes passam')
                self.chat['goal']['status'] = status
                client = DelegatingClient()
                client.coordinator = 1  # Não delega: só trata o relatório que chegou.
                message = {'role': 'user', 'content': report_text({'id': 'a', 'status': 'reported', 'report': 'ok'}),
                           'agent_source': 'a', 'agent_kind': 'report'}
                pending = [{'id': status, 'message': message}]
                tools = ProjectTools(self.root, lambda _: True)
                tools.receive_messages = lambda: pending
                tools.acknowledge_messages = lambda ids: pending.clear()
                run_turn(self.chat, client, tools, self.store, lambda: None)
                self.assertEqual(len(client.evaluations), expected)

    def test_sample_attributes_reports_and_keeps_their_evidence(self):
        result = {'id': 'a', 'title': 'T', 'status': 'reported', 'report': 'x' * 1200 + ' 12 passed ' + 'y' * 1200}
        picked = goal.sample([
            {'role': 'user', 'content': 'pedido'},
            {'role': 'user', 'content': report_text(result), 'agent_source': 'a', 'agent_kind': 'report'},
            {'role': 'user', 'content': 'recado', 'agent_source': 'a', 'agent_kind': 'message'},
            {'role': 'user', 'content': '[Meta]', 'agent_source': 'goal', 'agent_kind': 'guidance'},
            {'role': 'tool', 'content': json.dumps({'active': 0, 'reports': [result]})}])
        self.assertEqual([item['role'] for item in picked],
                         ['user', 'subagente', 'subagente', 'harness', 'tool', 'subagente'])
        self.assertIn('12 passed', picked[1]['content'])
        self.assertIn('12 passed', picked[5]['content'])

    def test_borders_turn_blue_only_while_the_goal_is_engaged(self):
        terminal = Terminal(self.root, 'main', self.store, None)
        terminal.view.palette.configure_styles({'blue': 1 << 8})
        styles = terminal.view.palette.styles

        def borders():
            with patch.object(TerminalView, 'put', autospec=True) as put:
                terminal.view.draw(Screen((30, 100)), terminal)
            return {call.args[5] for call in put.call_args_list
                    if len(call.args) > 5 and set(call.args[4]) == {'─'}}
        self.assertEqual(borders(), {'line'})
        goal.start(terminal.chat, 'os testes passam')
        for status, style in (('active', 'goal_line'), ('blocked', 'goal_line'), ('paused', 'line')):
            terminal.chat['goal']['status'] = status
            self.assertEqual(borders(), {style}, status)
        self.assertEqual(styles['goal_line'], styles['blue'])
        terminal.view.palette.configure_styles({})  # Sem cor, a borda continua atenuada.
        self.assertEqual(styles['line'], terminal.view.palette.styles['goal_line'])


if __name__ == '__main__':
    unittest.main()
