"""Sessão persistente do Codex pelo app-server, exercitada com um servidor de fixture."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from centaur_cli import native_session, native_store
from centaur_cli.agent import run_turn
from centaur_cli.codex_session import CodexSession, REQUIRED_FIELDS, capabilities
from centaur_cli.history import ChatStore
from centaur_cli.interaction import TurnCancelled
from centaur_cli.native_client import NativeClient
from centaur_cli.tools import ProjectTools

# Fala o protocolo do `codex app-server`: JSON-RPC por linha, eventos de turno e ferramentas dinâmicas.
FAKE_CODEX = r'''#!/usr/bin/env python3
import json, os, sys, uuid
from pathlib import Path
arguments, home = sys.argv[1:], Path(os.environ['CODEX_HOME'])
log = open(os.environ['FAKE_LOG'], 'a')
def note(**value):
    log.write(json.dumps({'pid': os.getpid(), **value}) + '\n'); log.flush()
if arguments[0] == 'delete':
    note(delete=arguments[-1]); sys.exit(0)
if 'generate-json-schema' in arguments:
    target = Path(arguments[-1], 'v2'); target.mkdir()
    fields = os.environ.get('FAKE_FIELDS', '').split(',')
    (target / 'ThreadStartParams.json').write_text(json.dumps({'properties': dict.fromkeys(fields, {})})); sys.exit(0)
def emit(value):
    sys.stdout.write(json.dumps(value) + '\n'); sys.stdout.flush()
def read():
    line = sys.stdin.readline()
    if not line: sys.exit(0)
    return json.loads(line)
thread, turns, total, identifier = None, 0, 0, 0
def event(method, **params):
    emit({'method': method, 'params': {'threadId': thread, **params}})
def usage():
    global total
    total += 100
    event('thread/tokenUsage/updated', turnId=turn, tokenUsage={'total': {'inputTokens': total},
          'last': {'inputTokens': 100, 'cachedInputTokens': 80, 'outputTokens': 7}})
def ended(status, error=None):
    event('turn/completed', turn={'id': turn, 'status': status, 'error': error})
class Interrupted(Exception): pass
def call(*requests):
    global identifier
    waiting, results = {}, []
    for name, values in requests:
        identifier += 1; waiting['s%d' % identifier] = name
        emit({'id': 's%d' % identifier, 'method': 'item/tool/call', 'params': {'threadId': thread, 'tool': name, 'arguments': values}})
    while waiting:
        message = read()
        if message.get('method') == 'turn/interrupt':
            emit({'id': message['id'], 'result': {}}); ended('interrupted'); raise Interrupted
        waiting.pop(message['id']); results.append(message['result']['contentItems'][0]['text'])
    usage()
    return results
while True:
    message = read()
    method, params = message.get('method'), message.get('params') or {}
    if 'id' not in message: continue
    if method == 'config/read':
        emit({'id': message['id'], 'result': {'config': {'mcp_servers': {'pessoal': {'command': 'x'}}}}})
    elif method in ('thread/start', 'thread/resume'):
        note(method=method, params=params)
        saved = home / 'sessions/2026/01/01'
        if method == 'thread/start':
            thread = str(uuid.uuid4())
            if not params['ephemeral']:
                saved.mkdir(parents=True, exist_ok=True); (saved / f'rollout-x-{thread}.jsonl').write_text('')
        else:
            thread = params['threadId']
            if not list(saved.glob('*' + thread + '*')):
                emit({'id': message['id'], 'error': {'message': 'no rollout found'}}); continue
            total = 5000
            emit({'method': 'thread/tokenUsage/updated', 'params': {'threadId': thread, 'turnId': 'antigo', 'tokenUsage': {
                  'total': {'inputTokens': 5000}, 'last': {'inputTokens': 5000, 'cachedInputTokens': 0, 'outputTokens': 1}}}})
        emit({'id': message['id'], 'result': {'thread': {'id': thread}, 'model': 'gpt-fixture-1'}})
    elif method == 'turn/start':
        turns += 1; turn = 'turno%d' % turns
        emit({'id': message['id'], 'result': {}}); event('turn/started', turn={'id': turn})
        text = '\n'.join(item.get('text', item['type']) for item in params['input'])
        note(text=text, effort=params.get('effort'), environments=params['environments'])
        try:
            if 'morra' in text: sys.exit(3)
            if 'falhe' in text: ended('failed', {'message': 'usage limit reached'}); continue
            if 'aprove' in text:
                emit({'id': 'nativo', 'method': 'item/commandExecution/requestApproval', 'params': {'threadId': thread}})
                note(approval=read())
            answer = 'eco'
            if 'leia' in text: answer = '|'.join(call(('read_file', {'path': 'a.txt'}), ('read_file', {'path': 'b.txt'})))
        except Interrupted: continue
        event('item/started', item={'type': 'agentMessage', 'text': ''})
        event('item/agentMessage/delta', delta=answer[:3])
        event('item/completed', item={'type': 'agentMessage', 'text': answer})
        usage(); ended('completed')
    else:
        emit({'id': message['id'], 'result': {}})
'''


class CodexSessionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(native_session.close_all)
        base = Path(temporary.name)
        self.root, self.home, self.log = base / 'project', base / 'codex-home', base / 'log.jsonl'
        self.root.mkdir(); self.home.mkdir(); self.log.touch()
        (self.root / 'a.txt').write_text('alfa'); (self.root / 'b.txt').write_text('beta')
        cli = base / 'bin' / 'codex'
        cli.parent.mkdir()
        cli.write_text(FAKE_CODEX.replace('#!/usr/bin/env python3', '#!' + sys.executable))
        cli.chmod(0o700)
        environment = patch.dict(os.environ, {
            'FAKE_LOG': str(self.log), 'XDG_CONFIG_HOME': str(base / 'config'), 'CODEX_HOME': str(self.home), 'CODEX_API_KEY': '',
            'FAKE_FIELDS': ','.join((*REQUIRED_FIELDS, 'isolatedDynamicTools')), 'PATH': str(cli.parent) + os.pathsep + os.environ['PATH']})
        environment.start()
        self.addCleanup(environment.stop)
        self.client = self.connect()
        self.store = ChatStore(self.root)
        self.chat = self.store.new('fixture', backend='codex')
        self.tools = ProjectTools(self.root, lambda action: True)

    def connect(self):
        client = NativeClient('codex', 'fixture')
        client.codex_fields = capabilities(client.command)
        client.session_mode = client.resume_mode = True
        return client

    def entries(self, key):
        return [entry for line in self.log.read_text().splitlines() if key in (entry := json.loads(line))]

    def turn(self, text):
        self.chat['messages'].append({'role': 'user', 'content': text})
        run_turn(self.chat, self.client, self.tools, self.store, lambda: None)
        return self.chat['messages'][-1]['content']

    def test_one_thread_serves_the_chat_and_only_the_news_is_sent(self):
        self.assertEqual(self.turn('leia os dois'), '1\talfa|1\tbeta')
        self.assertEqual(self.turn('e agora?'), 'eco')
        self.assertEqual([entry['text'] for entry in self.entries('text')],
                         ['<user_query>\nleia os dois\n</user_query>', '<user_query>\ne agora?\n</user_query>'])
        self.assertEqual(len(self.entries('method')), 1)
        self.assertEqual(len(self.chat['messages'][1]['tool_calls']), 2)  # Chamadas paralelas formam um lote só.
        self.assertNotIn('restarts', self.chat['spend'])
        self.assertEqual((self.chat['spend']['input'], self.chat['spend']['cached'], self.chat['spend']['output']), (300, 240, 21))
        self.assertTrue(self.chat['context_usage']['provider_count'])
        self.assertEqual(self.chat['models_used'][-1], 'gpt-fixture-1')

    def test_thread_is_isolated_from_the_personal_configuration(self):
        self.turn('aprove')
        params = self.entries('method')[0]['params']
        self.assertEqual((params['sandbox'], params['approvalPolicy'], params['environments']), ('read-only', 'never', []))
        self.assertIs(params['config']['mcp_servers.pessoal.enabled'], False)
        self.assertEqual(self.entries('text')[0]['environments'], [])
        self.assertIn('error', self.entries('approval')[0]['approval'])  # Aprovação nativa nunca é concedida.
        self.assertFalse(params['ephemeral'])
        self.client.complete('fixture', [{'role': 'user', 'content': 'oi'}], self.tools.definitions, session_id='f' * 32)
        child = self.entries('method')[1]['params']  # Subagente: nada gravado e só as ferramentas do Centaur.
        self.assertTrue(child['ephemeral'] and child['isolatedDynamicTools'])

    def test_environment_key_is_used_instead_of_the_saved_login(self):
        with patch.dict(os.environ, {'CODEX_API_KEY': 'sk-teste-987'}):
            self.turn('oi')
        params = self.entries('method')[0]['params']
        self.assertEqual(params['config']['model_providers.' + params['modelProvider']]['env_key'], 'CODEX_API_KEY')
        self.assertNotIn('sk-teste-987', self.log.read_text())

    def test_reopened_chat_resumes_the_thread_without_counting_the_old_usage(self):
        self.turn('oi')
        native_session.close_all()
        self.client = self.connect()
        self.turn('voltei')
        self.assertEqual([entry['method'] for entry in self.entries('method')], ['thread/start', 'thread/resume'])
        self.assertEqual(self.entries('text')[-1]['text'], '<user_query>\nvoltei\n</user_query>')
        self.assertEqual(self.chat['spend']['input'], 200)
        self.assertNotIn('restarts', self.chat['spend'])

    def test_missing_thread_falls_back_to_the_saved_history(self):
        self.turn('oi')
        native_session.close_all()
        for path in self.home.rglob('rollout-*'):
            path.unlink()
        self.client = self.connect()
        self.assertEqual(self.turn('voltei'), 'eco')
        self.assertIn('histórico anterior', self.entries('text')[-1]['text'])
        self.assertEqual(self.chat['spend']['restarts'], 1)
        self.assertTrue(self.client.session_mode)

    def test_deleted_chat_removes_the_thread_through_codex(self):
        self.turn('oi')
        native_session.close_all()
        identifier = native_store.read(self.chat['id'])['session']
        self.store.delete(self.chat['id'])
        self.assertEqual([entry['delete'] for entry in self.entries('delete')], [identifier])
        self.assertEqual(list(self.home.rglob('rollout-*')), [])

    def test_cancelled_turn_keeps_the_thread_for_the_next_message(self):
        self.tools.cancel_event = threading.Event()
        execute = self.tools.execute
        def cancel(*arguments):
            self.tools.cancel_event.set()
            return execute(*arguments)
        with patch.object(self.tools, 'execute', cancel), self.assertRaises(TurnCancelled):
            self.turn('leia os dois')
        self.tools.cancel_event.clear()
        self.assertEqual(self.turn('siga'), 'eco')
        self.assertEqual(len(self.entries('method')), 1)
        self.assertIn('siga', self.entries('text')[-1]['text'])

    def test_failed_turn_reports_the_cause_and_dead_process_uses_the_regular_call(self):
        with self.assertRaisesRegex(RuntimeError, 'codex não concluiu a resposta. Limite de uso atingido'):
            self.turn('falhe')
        session = CodexSession(self.client, 'k', '', 'default', 'standard', 's', [])
        with self.assertRaises(native_session.SessionUnavailable):
            session.advance([{'role': 'user', 'content': 'morra'}], [], timeout=20)
        session.close()

    def test_old_app_server_is_not_used(self):
        with patch.dict(os.environ, {'FAKE_FIELDS': 'dynamicTools'}):
            self.assertEqual(capabilities(self.client.command), frozenset())
        self.assertEqual(capabilities('/nao/existe'), frozenset())


if __name__ == '__main__':
    unittest.main()
