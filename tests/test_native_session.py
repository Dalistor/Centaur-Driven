"""Sessão persistente do Claude com ferramentas via MCP, exercitada com um CLI de fixture."""
import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from datetime import date

from centaur_cli import models, native_session, native_store
from centaur_cli.agent import run_turn
from centaur_cli.agent_runtime import report_text
from centaur_cli.history import ChatStore
from centaur_cli.interaction import TurnCancelled
from centaur_cli.native_client import ModelReply, NativeClient
from centaur_cli.tools import ProjectTools

# Fala o mesmo protocolo do CLI real: stream-json em stdin/stdout e cliente MCP do servidor configurado.
FAKE_CLI = r'''#!/usr/bin/env python3
import json, os, queue, subprocess, sys, threading, time
arguments = sys.argv[1:]
if '--mcp-config' not in arguments:
    sys.exit(9)
server = json.loads(arguments[arguments.index('--mcp-config') + 1])['mcpServers']['centaur']
log = open(os.environ['FAKE_LOG'], 'a')
for flag in ('--session-id', '--resume'):
    if flag in arguments:
        log.write(json.dumps({'flag': [flag, arguments[arguments.index(flag) + 1]]}) + '\n'); log.flush()
        if flag == '--resume' and os.environ.get('FAKE_NO_RESUME'):
            print(json.dumps({'type': 'result', 'subtype': 'error_during_execution', 'is_error': True}), flush=True)
            sys.exit(1)
bridge = subprocess.Popen([server['command'], *server['args']], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
counter = [0]
def rpc(method, params):
    counter[0] += 1
    bridge.stdin.write(json.dumps({'jsonrpc': '2.0', 'id': counter[0], 'method': method, 'params': params}) + '\n')
    bridge.stdin.flush()
    return json.loads(bridge.stdout.readline())['result']
rpc('initialize', {'protocolVersion': '2025-06-18'})
names = [tool['name'] for tool in rpc('tools/list', {})['tools']]
def emit(value):
    sys.stdout.write(json.dumps(value) + '\n'); sys.stdout.flush()
def assistant(blocks):
    emitted[0] += 1
    usage = {'input_tokens': 5, 'cache_read_input_tokens': 100 * received, 'cache_creation_input_tokens': 0, 'output_tokens': 3}
    # Como o CLI real: a mesma mensagem sai em mais de um evento, com o mesmo id e o mesmo uso.
    for content in (blocks, []):
        emit({'type': 'assistant', 'message': {'id': 'msg%d' % emitted[0], 'content': content, 'usage': usage}})
class Interrupted(Exception):
    pass
def call(name, arguments):
    assistant([{'type': 'tool_use', 'id': 'toolu', 'name': 'mcp__centaur__' + name, 'input': arguments}])
    content = rpc('tools/call', {'name': name, 'arguments': arguments})['content']
    text = content[0]['text']
    log.write(json.dumps({'pid': os.getpid(), 'result': name, 'kinds': [block['type'] for block in content]}) + '\n'); log.flush()
    if text.startswith('Interrompida') and interrupted.wait(5):
        raise Interrupted
    return text
def final(text):
    emit({'type': 'stream_event', 'event': {'type': 'message_start'}})
    emit({'type': 'stream_event', 'event': {'type': 'content_block_delta', 'delta': {'type': 'text_delta', 'text': text[:4]}}})
    assistant([{'type': 'text', 'text': text}])
    emit({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': text, 'usage': {'input_tokens': 5, 'output_tokens': 7},
          'modelUsage': {'claude-fixture-9': {'contextWindow': 123000, 'maxOutputTokens': 4000}}})
emit({'type': 'system', 'subtype': 'init', 'tools': names, 'model': 'claude-fixture-9'})
received, inbox, interrupted, deaf, emitted = 0, queue.Queue(), threading.Event(), [False], [0]
def listen():
    for line in sys.stdin:
        message = json.loads(line)
        if message.get('type') != 'control_request':
            inbox.put(message)
        elif not deaf[0]:
            emit({'type': 'control_response', 'response': {'subtype': 'success', 'request_id': message['request_id']}})
            interrupted.set()
    inbox.put(None)
threading.Thread(target=listen, daemon=True).start()
def stopped():
    interrupted.clear()
    emit({'type': 'result', 'subtype': 'error_during_execution', 'is_error': True, 'result': ''})
while True:
    message = inbox.get()
    if message is None:
        break
    received += 1
    blocks = message['message']['content']
    said = lambda value: value.removeprefix('<user_query>\n').removesuffix('\n</user_query>') if isinstance(value, str) else value
    raw = blocks[0]['text']
    text = said(raw)
    log.write(json.dumps({'pid': os.getpid(), 'text': text, 'raw': raw, 'blocks': [said(block.get('text')) for block in blocks], 'system': open(arguments[arguments.index('--system-prompt-file') + 1]).read()[:40]}) + '\n'); log.flush()
    if text.startswith('morra'):
        sys.exit(3)
    if text.startswith('espere'):
        deaf[0] = 'surdo' in text
        if interrupted.wait(60):
            stopped()
        continue
    if 'leia' in text:
        assistant([{'type': 'text', 'text': 'Vou ler e registrar.'}])
        try:
            content = call('read_file', {'path': 'a.txt'})
            written = call('write_file', {'path': 'b.txt', 'content': 'copiado'})
        except Interrupted:
            stopped()
            continue
        final(f'{received}|{content}|{written}')
    elif 'imagem' in text:
        try:
            seen = call('view_image', {'path': 'tela.png'})
        except Interrupted:
            stopped()
            continue
        final(f'{received}|viu')
    elif 'inválida' in text:
        final(f'{received}|' + call('read_file', {'path': 5}))
    else:
        final(f'{received}|eco:{text[:30]}')
'''


class NativeSessionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(native_session.close_all)
        self.root = Path(temporary.name, 'project')
        self.root.mkdir()
        (self.root / 'a.txt').write_text('alfa')
        cli = Path(temporary.name, 'claude')
        cli.write_text(FAKE_CLI.replace('#!/usr/bin/env python3', '#!' + sys.executable))
        cli.chmod(0o700)
        self.log = Path(temporary.name, 'log.jsonl')
        self.log.touch()
        environment = patch.dict(os.environ, {'FAKE_LOG': str(self.log), 'XDG_CONFIG_HOME': str(Path(temporary.name, 'config')),
                                              'CLAUDE_CONFIG_DIR': str(Path(temporary.name, 'claude-home')), 'ANTHROPIC_API_KEY': ''})
        environment.start()
        self.addCleanup(environment.stop)
        with patch('centaur_cli.native_client.shutil.which', return_value=str(cli)):
            self.client = NativeClient('claude', 'fixture')
        self.client.session_mode = True
        self.store = ChatStore(self.root)
        self.chat = self.store.new('fixture', backend='claude')
        self.approvals = []
        self.tools = ProjectTools(self.root, lambda action: self.approvals.append(action) or True)

    def received(self):
        return [entry for entry in self.all_entries() if 'text' in entry]

    def all_entries(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def turn(self, text, tools=None):
        self.chat['messages'].append({'role': 'user', 'content': text})
        run_turn(self.chat, self.client, tools or self.tools, self.store, lambda: None)
        return self.chat['messages'][-1]['content']

    def test_tools_run_in_centaur_and_the_native_conversation_persists_between_turns(self):
        seen = []
        self.tools.stream_text = seen.append
        self.assertEqual(self.turn('leia o arquivo'), '1|1\talfa|Arquivo gravado. 1 linhas em b.txt.')
        self.assertEqual((self.root / 'b.txt').read_text(), 'copiado')
        self.assertEqual(len(self.approvals), 1)  # A permissão continua sendo do Centaur.
        roles = [(message['role'], bool(message.get('tool_calls'))) for message in self.chat['messages']]
        self.assertEqual(roles, [('user', False), ('assistant', True), ('tool', False), ('assistant', True), ('tool', False), ('assistant', False)])
        self.assertEqual(self.chat['messages'][1]['content'], 'Vou ler e registrar.')
        self.assertEqual(seen, ['1|1\t'])
        self.assertEqual(self.turn('e agora?'), '2|eco:e agora?')
        log = self.received()
        self.assertEqual([entry['text'] for entry in log], ['leia o arquivo', 'e agora?'])  # Só o que mudou é enviado.
        # A fala do usuário vai marcada: sem a marca, um turno não é ele.
        self.assertEqual(log[0]['raw'], '<user_query>\nleia o arquivo\n</user_query>')
        self.assertEqual(len({entry['pid'] for entry in log}), 1)
        self.assertTrue(log[0]['system'].startswith('Você é Centaur'))
        self.assertEqual(self.chat['context_usage']['provider_count'], True)
        # Cada etapa conta uma vez (três no primeiro turno, uma no segundo), não só a que encerra o turno do CLI.
        spend = self.chat['spend']
        self.assertEqual((spend['requests'], spend['input'], spend['cached'], spend['output']), (4, 625, 600, 15))  # Cinco mensagens do provedor em quatro etapas.
        # O CLI disse qual modelo atendeu o alias e sua janela: o chat e o seletor passam a saber.
        self.assertEqual(self.chat['models_used'][-1], 'claude-fixture-9')
        self.assertEqual((self.client.context_windows['fixture'], self.client.context_windows['claude-fixture-9']), (123000, 123000))
        self.assertEqual(models.load_learned('claude')['fixture'], {'id': 'claude-fixture-9', 'context': 123000, 'output': 4000, 'seen': date.today().isoformat()})

    def test_compaction_asks_the_live_session_instead_of_resending_the_history(self):
        from centaur_cli.context import active_messages, compact_chat
        self.turn('leia o arquivo')
        self.turn('leia o arquivo de novo')
        with patch.object(self.client, 'complete', side_effect=AssertionError('o histórico não deve ser reenviado')):
            state, before, after = compact_chat(self.chat, self.client)
        self.assertTrue(state['summary'].startswith('3|eco:[Centaur · pedido automático'))
        self.assertEqual(state['through'], 6)
        self.assertLess(after, before)
        log = self.received()
        self.assertEqual(len({entry['pid'] for entry in log}), 1)  # A mesma conversa nativa respondeu.
        self.assertIn('responda apenas com o resumo', log[-1]['text'])
        self.assertEqual(native_session.SESSIONS, [])  # O histórico mudou: a próxima etapa recomeça do resumo.
        # Sem sessão que corresponda ao histórico, vale o caminho de sempre.
        self.assertIsNone(self.client.summarize_session(self.chat['id'], active_messages(self.chat), 'x', timeout=5))

    def test_live_summary_recognizes_a_conversation_with_an_attached_image_and_counts_its_tokens(self):
        from centaur_cli import attachments
        from centaur_cli.context import compact_chat
        png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')
        with patch.object(attachments, 'load_copy', return_value=png), patch.object(attachments, 'check_support'):
            self.chat['messages'].append({'role': 'user', 'content': 'veja', 'attachments': [{'name': 'a.png', 'kind': 'image'}]})
            run_turn(self.chat, self.client, self.tools, self.store, lambda: None)
            self.turn('leia o arquivo')
            self.turn('leia o arquivo de novo')
            requests = self.chat['spend']['requests']
            with patch.object(self.client, 'complete', side_effect=AssertionError('o histórico não deve ser reenviado')):
                state, _, _ = compact_chat(self.chat, self.client, prepare=lambda view: attachments.provider_messages(
                    self.root, self.chat['id'], self.client, 'fixture', view))
        self.assertIn('pedido automático', state['summary'])
        self.assertEqual(self.chat['spend']['requests'], requests + 1)

    def test_live_summary_that_stalls_leaves_time_for_the_regular_one_and_is_still_counted(self):
        from centaur_cli.context import compact_chat
        self.turn('leia o arquivo')
        self.turn('leia o arquivo de novo')
        spent, limits = self.chat['spend']['input'], []
        def stalled(session, prompt, *, timeout, **options):
            limits.append(timeout)
            session.bill('resumo', {'input_tokens': 1000, 'output_tokens': 1})
        reply = ModelReply({'role': 'assistant', 'content': 'Resumo'}, 'fixture', {'prompt_tokens': 500, 'completion_tokens': 9})
        with patch.object(native_session.NativeSession, 'summary', stalled), patch.object(self.client, 'complete', return_value=reply):
            state, _, _ = compact_chat(self.chat, self.client, time_budget=360)
        self.assertEqual(state['summary'], 'Resumo')
        self.assertAlmostEqual(limits[0], 180, delta=5)
        self.assertEqual(self.chat['spend']['input'], spent + 1500)

    def test_live_summary_suspends_pending_tool_calls_and_ignores_a_session_that_diverged(self):
        system = {'role': 'system', 'content': 'Você é Centaur'}
        conversation = [{'role': 'user', 'content': 'leia o arquivo'}]
        reply = self.client.complete('fixture', [system, *conversation], self.tools.definitions, session_id='dono')
        conversation += [dict(reply), {'role': 'tool', 'tool_call_id': reply['tool_calls'][0]['id'], 'content': '1\talfa'}]
        other = [{'role': 'user', 'content': 'outra conversa'}, *conversation[1:]]
        self.assertIsNone(native_session.summarize(self.client, 'dono', other, 'RESUMA', timeout=10))
        self.assertEqual(len(native_session.SESSIONS), 1)  # Sessão que não corresponde fica intacta.
        text, seen = native_session.summarize(self.client, 'dono', conversation, 'RESUMA', timeout=10)
        self.assertEqual(seen, 2)  # O resultado pendente não foi visto: fica na parte recente, na íntegra.
        self.assertTrue(text.startswith('2|eco:O harness suspendeu'))
        asked = self.received()[-1]['text']
        self.assertIn('RESUMA', asked)
        # O CLI grava "STOP… wait for the user" ao ser interrompido: o pedido diz que isso não veio do usuário.
        self.assertIn('o usuário não interrompeu nada', asked)
        self.assertIn('wait for the user', asked)
        self.assertIn('não registre interrupção', asked)
        self.assertFalse((self.root / 'b.txt').exists())
        self.assertEqual(native_session.SESSIONS, [])

    def test_diverged_history_restarts_the_session_with_the_saved_conversation(self):
        self.turn('primeira')
        self.chat['messages'][:] = [{'role': 'user', 'content': 'Resumo de mensagens anteriores: algo'}]
        self.assertEqual(self.turn('continue')[:6], '1|eco:')
        log = self.received()
        self.assertEqual(len({entry['pid'] for entry in log}), 2)
        self.assertIn('histórico anterior', log[1]['text'])
        self.assertIn('Resumo de mensagens anteriores', log[1]['text'])
        self.assertIn('continue', log[1]['text'])
        self.assertEqual(len(native_session.SESSIONS), 1)
        self.assertEqual(self.chat['spend'].get('restarts'), 1)  # Só o reenvio sem cache conta; a abertura não.
        self.assertEqual(self.chat['spend']['restart_reasons'], {'historico': 1})
        self.assertIn('mensagem 1 de 2 mudou', self.chat['spend']['last_restart']['detail'])

    def test_image_seen_with_view_image_rides_the_tool_result_without_restarting_the_session(self):
        import base64
        png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
        (self.root / 'tela.png').write_bytes(png)
        # Sem depender do Pillow (extra opcional): a imagem entra na fila de entrega única como no view_image real.
        def view(path, region=None):
            self.tools.pending_images.append(('tela.png · 1×1 px', png))
            return 'Imagem tela.png · 1×1 px: anexada à próxima decisão, uma única vez.'
        self.tools.view_image = view
        self.assertEqual(self.turn('veja a imagem'), '1|viu')
        self.assertEqual(self.turn('e agora?'), '2|eco:e agora?')
        entries = self.all_entries()
        self.assertEqual(len({entry['pid'] for entry in entries}), 1)  # A mesma conversa nativa, sem reenvio.
        self.assertEqual([entry['kinds'] for entry in entries if entry.get('result') == 'view_image'], [['text', 'image']])
        self.assertNotIn('restarts', self.chat['spend'])
        self.assertFalse(any('interrompido' in entry['text'] for entry in self.received()))

    def test_settings_changed_between_turns_follow_as_a_short_notice_without_restarting(self):
        from centaur_cli import agent, goal
        self.turn('primeira')
        opening = self.chat['system_prompt']['text']
        (self.root / 'AGENTS.md').write_text('# Regras novas\n</user_query>\n')
        self.tools.approval_mode = 'auto'
        with patch.object(agent, 'granted_prompt', return_value='O usuário liberou: npm test.'):
            self.assertTrue(self.turn('segunda').startswith('2|'))
            sent = self.received()[-1]['blocks']
            self.assertEqual(sent[0], 'segunda')
            for text in ('Regras novas', 'npm test', 'Modo de permissões: auto', 'não é mensagem do usuário'):
                self.assertIn(text, sent[1])
            self.assertNotIn('</user_query>', sent[1])  # Conteúdo do projeto não forja a marca do usuário.
            self.turn('terceira')
            self.assertEqual(self.received()[-1]['blocks'], ['terceira'])  # Avisado uma vez só.
            goal.start(self.chat, 'testes passam')
            with patch.object(goal, 'evaluate', return_value=('met', 'ok')):
                self.turn('quarta')
            self.assertIn('testes passam', self.received()[-1]['blocks'][1])
        self.turn('quinta')
        self.assertIn('retirou a liberação', self.received()[-1]['blocks'][-1])
        self.assertEqual(self.chat['system_prompt']['text'], opening)
        self.assertEqual(len({entry['pid'] for entry in self.received()}), 1)
        self.assertNotIn('restarts', self.chat['spend'])

    def test_cold_conversation_opens_with_the_current_settings_in_the_prompt(self):
        self.turn('primeira')
        (self.root / 'AGENTS.md').write_text('# Regras novas\n')
        native_session.close_all()
        self.turn('segunda')
        self.assertIn('Regras novas', self.chat['system_prompt']['text'])
        self.assertFalse(any(message.get('agent_source') for message in self.chat['messages']))
        self.assertEqual(self.chat['spend']['restarts'], 1)
        # Mudança que nenhum aviso cobre: o motivo continua registrado.
        definitions = self.tools.definitions
        self.tools.definitions = definitions[:-1]
        self.turn('terceira')
        self.assertIn('ferramentas', self.chat['spend']['restart_reasons'])

    def test_retry_after_cancelling_continues_the_live_conversation(self):
        cancel = threading.Event()
        tools = self.cancelling_tools(cancel)
        self.turn('primeira', tools)
        threading.Timer(.5, cancel.set).start()
        with self.assertRaises(TurnCancelled):
            self.turn('espere', tools)
        cancel.clear()
        run_turn(self.chat, self.client, tools, self.store, lambda: None)
        log = self.received()
        self.assertEqual(len({entry['pid'] for entry in log}), 1)
        self.assertIn('retomar o turno que parou', log[-1]['text'])
        self.assertNotIn('primeira', log[-1]['text'])
        self.assertNotIn('restarts', self.chat['spend'])

    def reopen(self):
        """Fecha o Centaur e abre de novo: outro cliente e o chat lido do disco."""
        native_session.close_all()
        native_session.ENDED.clear()
        with patch('centaur_cli.native_client.shutil.which', return_value=self.client.command):
            self.client = NativeClient('claude', 'fixture')
        self.client.session_mode = self.client.resume_mode = True
        self.chat = json.loads(self.store.path(self.chat['id']).read_text())

    def flags(self):
        return [entry['flag'] for entry in self.all_entries() if 'flag' in entry]

    def test_reopened_chat_resumes_the_recorded_conversation_instead_of_resending_it(self):
        self.client.resume_mode = True
        self.turn('primeira')
        self.reopen()
        self.turn('segunda')
        self.assertEqual(self.received()[-1]['blocks'], ['segunda'])
        (opened, first), (resumed, second) = self.flags()
        self.assertEqual((opened, resumed, first), ('--session-id', '--resume', second))
        self.assertNotIn('restarts', self.chat['spend'])

    def test_recorded_conversation_that_expired_changed_or_is_missing_falls_back_to_the_history(self):
        self.client.resume_mode = True
        self.turn('primeira')
        self.reopen()
        with patch.object(native_store, 'lifetime', return_value=0):
            self.turn('expirou')
        self.reopen()
        self.chat['messages'][0]['content'] = 'outra'
        self.turn('mudou')
        self.assertEqual([flag for flag, _ in self.flags()], ['--session-id'] * 3)
        self.reopen()
        with patch.dict(os.environ, {'FAKE_NO_RESUME': '1'}):
            self.assertTrue(self.turn('sumiu').startswith('1|'))
        self.assertEqual([flag for flag, _ in self.flags()][3:], ['--resume', '--session-id'])
        self.assertIn('outra', self.received()[-1]['text'])
        self.assertEqual(self.chat['spend']['restarts'], 3)

    def test_chat_closed_in_the_middle_of_a_tool_batch_resumes_with_the_recorded_results(self):
        self.client.resume_mode = True
        system = {'role': 'system', 'content': 'Você é Centaur'}
        conversation = [{'role': 'user', 'content': 'leia o arquivo'}]
        ask = lambda: self.client.complete('fixture', [system, *conversation], self.tools.definitions, session_id=self.chat['id'], persist=True)
        reply = ask()
        conversation += [dict(reply), {'role': 'tool', 'tool_call_id': reply['tool_calls'][0]['id'], 'content': '1\talfa'}]
        self.store.save(self.chat)
        self.reopen()
        ask()
        sent = self.received()[-1]['text']
        self.assertIn('read_file {"path": "a.txt"}:\n1\talfa', sent)
        self.assertNotIn('histórico anterior', sent)

    def test_record_belongs_to_one_process_and_leaves_with_the_chat(self):
        self.client.resume_mode = True
        self.turn('primeira')
        record = native_store.read(self.chat['id'])
        self.assertIsNotNone(native_store.usable(self.chat['id']))
        path = native_store.record_path(self.chat['id'])
        path.write_text(json.dumps({**record, 'pid': os.getppid()}))
        self.assertTrue(native_store.busy(self.chat['id']))  # Aberto em outro Centaur: ninguém mais o retoma.
        self.assertIsNone(native_store.usable(self.chat['id']))
        path.write_text(json.dumps(record))
        native_session.close_all()
        transcript = self.root.parent / 'claude-home' / 'projects' / 'pasta' / (record['session'] + '.jsonl')
        transcript.parent.mkdir(parents=True)
        transcript.write_text('{}')
        self.store.delete(self.chat['id'])
        self.assertFalse(transcript.exists())
        self.assertFalse(path.exists())

    def test_invalid_call_is_answered_to_the_model_without_executing_anything(self):
        reply = self.turn('chamada inválida')
        self.assertIn('Chamada inválida', reply)
        self.assertIn('Nenhuma ferramenta', reply)
        self.assertEqual([message['role'] for message in self.chat['messages']], ['user', 'assistant'])

    def cancelling_tools(self, cancel):
        return ProjectTools(self.root, lambda _: True, cancel_event=cancel)

    def test_cancelling_interrupts_the_turn_and_keeps_the_native_conversation(self):
        cancel = threading.Event()
        tools = self.cancelling_tools(cancel)
        threading.Timer(.5, cancel.set).start()
        started = time.monotonic()
        with self.assertRaises(TurnCancelled):
            self.turn('espere', tools)
        self.assertLess(time.monotonic() - started, 6)
        self.assertEqual(len(native_session.SESSIONS), 1)
        cancel.clear()
        self.assertEqual(self.turn('de novo', tools), '2|eco:de novo')
        log = self.received()
        self.assertEqual([entry['text'] for entry in log], ['espere', 'de novo'])  # Nada do histórico é reenviado.
        self.assertEqual(len({entry['pid'] for entry in log}), 1)

    def test_cli_that_ignores_the_interrupt_is_killed_and_the_next_turn_starts_clean(self):
        cancel = threading.Event()
        tools = self.cancelling_tools(cancel)
        threading.Timer(.3, cancel.set).start()
        with patch.object(native_session, 'INTERRUPT_SECONDS', .5), self.assertRaises(TurnCancelled):
            self.turn('espere surdo', tools)
        self.assertEqual(native_session.SESSIONS, [])
        cancel.clear()
        self.assertEqual(self.turn('de novo', tools)[:2], '1|')
        self.assertIn('espere surdo', self.received()[-1]['text'])  # A sessão nova recebe o histórico salvo.

    def test_message_after_an_interrupted_tool_batch_ends_that_turn_and_carries_finished_results(self):
        cancel = threading.Event()
        tools = self.cancelling_tools(cancel)
        original = tools.execute
        def execute(name, arguments):
            result = original(name, arguments)
            cancel.set()  # O usuário interrompe logo depois da primeira ferramenta.
            return result
        tools.execute = execute
        with self.assertRaises(TurnCancelled):
            self.turn('leia o arquivo', tools)
        self.assertEqual([message['role'] for message in self.chat['messages']], ['user', 'assistant', 'tool'])
        cancel.clear()
        tools.execute = original
        # Duas mensagens acumuladas viram um único turno; a resposta é a delas, não a do turno interrompido.
        self.chat['messages'].append({'role': 'user', 'content': 'pare'})
        self.assertEqual(self.turn('e responda', tools)[:6], '2|eco:')
        log = self.received()
        self.assertEqual(len({entry['pid'] for entry in log}), 1)
        self.assertIn('interrompido pelo harness para entregar a mensagem', log[1]['blocks'][0])
        self.assertIn('read_file:\n1\talfa', log[1]['blocks'][0])
        self.assertEqual(log[1]['blocks'][1:], ['pare', 'e responda'])
        self.assertFalse((self.root / 'b.txt').exists())
        self.assertEqual(self.turn('fim', tools), '3|eco:fim')

    def test_agent_report_during_a_tool_batch_rides_the_result_instead_of_interrupting_the_turn(self):
        report = report_text({'id': 'c' * 32, 'title': 'Task 02', 'status': 'reported', 'report': 'CI pronto'})
        pending = [{'id': 'r1', 'message': {'role': 'user', 'content': report, 'agent_source': 'c' * 32, 'agent_kind': 'report'}}]
        ran = []
        original = self.tools.execute
        def execute(name, arguments):
            ran.append(name)
            return original(name, arguments)
        self.tools.execute = execute
        # O relatório fica disponível assim que a primeira ferramenta roda.
        self.tools.receive_messages = lambda: list(pending) if ran else []
        self.tools.acknowledge_messages = lambda identifiers: pending.clear()
        self.tools.has_messages = lambda: False
        answer = self.turn('leia o arquivo')
        self.assertEqual((self.root / 'b.txt').read_text(), 'copiado')  # A segunda chamada do turno não foi descartada.
        self.assertIn('<subagent_report', answer)
        self.assertIn('NÃO é mensagem do usuário e nada foi interrompido', answer)
        log = self.received()
        self.assertEqual(len(log), 1)  # Nenhum turno novo do "usuário" nem nota de interrupção.
        self.assertTrue(answer.endswith('Arquivo gravado. 1 linhas em b.txt.'))
        self.assertEqual(self.turn('fim'), '2|eco:fim')

    def test_cli_that_dies_before_answering_falls_back_to_one_call_per_step(self):
        # A fixture recusa (código 9) a invocação sem MCP: é o caminho de uma chamada por etapa.
        for expected_mode in (True, False):
            # A fixture não implementa `auth status`; o login é conferido em test_login.
            with patch('centaur_cli.login.logged_in', return_value=True), \
                    self.assertRaisesRegex(RuntimeError, 'claude encerrou com código'):
                self.client.complete('fixture', [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'morra'}], self.tools.definitions)
            self.assertEqual(self.client.session_mode, expected_mode)
        self.assertEqual(len(self.received()), 2)
        self.assertEqual(native_session.SESSIONS, [])

    def test_session_is_only_enabled_when_the_installed_cli_advertises_the_flags(self):
        base = '--model --safe-mode --tools --json-schema --strict-mcp-config --no-session-persistence '
        for text, expected in ((base, False), (base + ' '.join(native_session.REQUIRED_FLAGS), True)):
            with patch('centaur_cli.native_client.subprocess.run', return_value=unittest.mock.Mock(returncode=0, stdout=text)):
                self.client.check_available()
            self.assertEqual(self.client.session_mode, expected)
        with patch('centaur_cli.native_client.subprocess.run', return_value=unittest.mock.Mock(returncode=0, stdout=base + ' '.join(native_session.REQUIRED_FLAGS))), \
                patch.dict(os.environ, {'CENTAUR_NATIVE_SESSION': '0'}):
            self.client.check_available()
        self.assertFalse(self.client.session_mode)


if __name__ == '__main__':
    unittest.main()
