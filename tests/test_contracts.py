"""Tela de contratos: leitura formatada, aprovação só pelo dev e pedidos de edição à IA."""
import json
from pathlib import Path
import tempfile
import unittest

from centaur_cli import contracts, specs
from centaur_cli.history import ChatStore
from centaur_cli.openrouter import ModelReply
from centaur_cli.subagents import SubagentTools
from centaur_cli.terminal import Terminal
from centaur_cli.tools import ProjectTools
from test_terminal_settings import Screen


def contract(version=1, **changes):
    return {'schema': 1, 'id': 'agendamento', 'version': version, 'title': 'Reservar um horário', 'scope': 'master',
            'status': 'draft', 'intent': 'Paciente reserva um horário sem duplicidade.', 'extends': [],
            'boundaries': ['Preservar autenticação'], 'autonomy': ['Organizar funções internas'], 'decisions': [],
            'rules': [{'id': 'RES-01', 'description': 'Impedir duas reservas no mesmo horário',
                       'acceptance': ['Em duas tentativas concorrentes, apenas uma é confirmada'], 'depends_on': []}], **changes}


class ContractTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.folder = self.root / '.centaur' / 'contracts' / 'agendamento'
        self.folder.mkdir(parents=True)

    def write(self, data):
        path = self.folder / f'v{data["version"]:03d}.json'
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
        return path

    def test_the_model_cannot_approve_or_change_an_approved_version(self):
        tools = ProjectTools(self.root, lambda description: True)
        target = '.centaur/contracts/agendamento/v001.json'
        approved = contract(status='approved', approval={'by': 'IA', 'at': '2026-01-01', 'reference': 'pode seguir'})
        self.assertIn('só pelo dev', tools.execute('write_file', {'path': target, 'content': json.dumps(approved)}))
        self.assertFalse((self.root / target).exists())
        self.assertIn('Arquivo gravado', tools.execute('write_file', {'path': target, 'content': json.dumps(contract(), indent=2)}))
        self.assertIn('só pelo dev', tools.execute('edit_file', {'path': target, 'old_string': '"status": "draft"',
                                                               'new_string': '"status": "approved"'}))
        document = contracts.documents(self.root)[0]
        contracts.approve(self.root, document)
        tools.execute('read_file', {'path': target})
        self.assertIn('imutável', tools.execute('edit_file', {'path': target, 'old_string': 'Reservar um horário',
                                                             'new_string': 'Outra coisa'}))
        self.assertEqual(contracts.documents(self.root)[0]['state'], 'approved')

    def test_reading_view_shows_the_contract_as_a_document_with_what_changed(self):
        self.write(contract())
        contracts.approve(self.root, contracts.documents(self.root)[0])
        self.write(contract(2, decisions=['Definir o prazo de cancelamento'], rules=[
            {'id': 'RES-01', 'description': 'Impedir duas reservas no mesmo horário',
             'acceptance': ['Só uma reserva é confirmada, com aviso à outra'], 'depends_on': []},
            {'id': 'RES-02', 'description': 'Cancelar até o prazo', 'acceptance': ['Cancelamento libera o horário'], 'depends_on': ['RES-01']}]))
        found = contracts.documents(self.root)
        # O rascunho que aguarda vem primeiro; a versão aprovada vigente continua visível.
        self.assertEqual([(item['label'], item['state']) for item in found],
                         [('agendamento v2', 'draft'), ('agendamento v1', 'approved')])
        text = '\n'.join(contracts.render(found[0], 80))
        for expected in ('Reservar um horário', 'aguarda aprovação', 'Muda em relação à v1: 1 regra(s) nova(s) · 1 alterada(s)',
                         'RES-02 · Cancelar até o prazo   [+ nova]', '✓ Cancelamento libera o horário', 'depende de RES-01',
                         'LIMITES · o que a IA não pode mudar', 'DECISÕES ABERTAS · bloqueiam a aprovação'):
            self.assertIn(expected, text)
        self.assertNotIn('{', text)
        self.assertEqual(contracts.pending(self.root), 1)

    def test_dev_approves_on_the_screen_and_asks_the_ai_for_edits(self):
        path = self.write(contract(decisions=['Definir o prazo']))
        spec = self.root / '.centaur' / 'specs' / 'reserva'
        spec.mkdir(parents=True)
        (spec / 'README.md').write_text('# Spec de reserva\n\n**Status:** A implementar\n\nTexto **forte**.\n', encoding='utf-8')
        terminal = Terminal(self.root, 'model', ChatStore(self.root), None)
        terminal.draft = '/contracts'
        terminal.submit()
        self.assertTrue(terminal.browser and terminal.browser_mode == 'contracts')
        screen = Screen((34, 120))
        terminal.view.draw(screen, terminal)
        for expected in ('2 aguardando sua aprovação', 'agendamento v1', 'SPECS', 'O QUE SERÁ FEITO', 'RES-01'):
            self.assertIn(expected, screen.text())
        terminal.handle('a')
        self.assertIn('decisão(ões) aberta(s)', terminal.notice)
        self.assertEqual(json.loads(path.read_text())['status'], 'draft')
        self.write(contract())
        terminal.refresh_browser()
        terminal.handle('a')
        self.assertIn('Aprovar agendamento v1', terminal.notice)
        terminal.handle('x')  # Qualquer tecla que não confirme cancela.
        self.assertEqual(json.loads(path.read_text())['status'], 'draft')
        terminal.handle('a')
        terminal.handle('y')
        saved = json.loads(path.read_text())
        self.assertEqual(saved['status'], 'approved')
        self.assertTrue(saved['approval']['by'] and saved['approval']['reference'].startswith(contracts.SEAL))
        self.assertEqual(contracts.state(saved), 'approved')
        self.assertIn('Aprovei o contrato agendamento v1', terminal.draft)  # Pronto para avisar a IA; nada é enviado sozinho.
        # Alterar o conteúdo por fora invalida a aprovação: a tela volta a pedir a leitura do dev.
        saved['rules'][0]['description'] = 'Regra trocada depois'
        path.write_text(json.dumps(saved), encoding='utf-8')
        terminal.refresh_browser()
        self.assertEqual(terminal.review['documents'][0]['state'], 'unsealed')
        terminal.draft = ''
        terminal.handle('e')
        self.assertFalse(terminal.browser)
        self.assertTrue(terminal.draft.startswith('$spec Crie a próxima versão, em rascunho, do contrato agendamento'))
        self.assertEqual(terminal.cursor, len(terminal.draft))
        terminal.draft = '/contracts'
        terminal.submit()
        terminal.handle('n')
        self.assertIn('Objetivo: \nLimites (não mexer): ', terminal.draft)
        self.assertEqual(terminal.draft[:terminal.cursor], contracts.NEW_REQUEST)
        # Leitura de uma spec em tela cheia, já sem os marcadores de Markdown.
        terminal.draft = '/contracts'
        terminal.submit()
        terminal.review['selected'] = next(i for i, item in enumerate(terminal.review['documents']) if item['kind'] == 'spec')
        terminal.handle('\n')
        screen = Screen((34, 80))
        terminal.view.draw(screen, terminal)
        self.assertIn('Texto forte.', screen.text())
        terminal.handle('a')
        self.assertIn('falta a versão em linguagem simples', terminal.notice)
        terminal.handle('\x1b')
        terminal.handle('\x1b')
        self.assertFalse(terminal.browser)


PLAN = """# Reserva técnica

**Status:** Pendente
**Contrato:** agendamento@1
**Regras:** RES-01

## Objetivo e demonstração
Impedir reserva dupla.

## Tasks
### Task 01 — Trava

## Checklist de conclusão
- [ ] Task 01
"""


class SpecApprovalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.contract = self.root / '.centaur/contracts/agendamento/v001.json'
        self.spec = self.root / '.centaur/specs/0001'
        self.contract.parent.mkdir(parents=True)
        self.spec.mkdir(parents=True)
        self.contract.write_text(json.dumps(contract()), encoding='utf-8')
        (self.spec / 'README.md').write_text(PLAN, encoding='utf-8')
        (self.spec / 'resumo.md').write_text('# Sem horário duplicado\n\nA segunda pessoa recebe um aviso.\n', encoding='utf-8')

    def document(self, kind='spec'):
        return next(item for item in contracts.documents(self.root) if item['kind'] == kind)

    def approve_both(self):
        contracts.approve(self.root, self.document('contract'))
        contracts.approve(self.root, self.document())

    def test_run_opens_the_plain_reading_and_starts_only_after_the_dev_approves(self):
        terminal = Terminal(self.root, 'model', ChatStore(self.root), None)
        started = []
        terminal.start_work = lambda: started.append(True)
        for command in ('$run master/0001', '/run 0001'):
            terminal.browser, terminal.draft = False, command
            terminal.submit()
            self.assertTrue(terminal.browser and terminal.browser_mode == 'contracts')
            self.assertEqual((started, terminal.draft), ([], command))
        screen = Screen((34, 120))
        terminal.view.draw(screen, terminal)
        for expected in ('Sem horário duplicado', 'A segunda pessoa recebe um aviso', 'precisa da sua aprovação'):
            self.assertIn(expected, screen.text())
        self.assertNotIn('Impedir reserva dupla', screen.text())
        terminal.handle('t')
        screen = Screen((34, 120))
        terminal.view.draw(screen, terminal)
        self.assertIn('Impedir reserva dupla', screen.text())
        terminal.handle('a')
        self.assertIn('aprove antes o contrato agendamento v1', terminal.notice)
        contracts.approve(self.root, self.document('contract'))
        terminal.refresh_browser()
        terminal.handle('a')
        summary = self.spec / 'resumo.md'
        original = summary.read_text(encoding='utf-8')
        summary.write_text('# Outra coisa', encoding='utf-8')
        terminal.refresh_browser()
        terminal.handle('y')  # O texto trocou entre o A e a confirmação: nada é aprovado.
        self.assertIn('mudou', terminal.notice)
        self.assertEqual(self.document()['state'], 'draft')
        summary.write_text(original, encoding='utf-8')
        terminal.refresh_browser()
        terminal.handle('a')
        terminal.handle('y')
        self.assertEqual(self.document()['state'], 'approved')
        terminal.handle('\x1b')
        terminal.draft = '$run master/0001'
        terminal.submit()
        self.assertEqual(started, [True])

    def test_the_agent_cannot_approve_nor_start_an_unapproved_spec(self):
        tools = ProjectTools(self.root, lambda description: True)
        readme = {'path': '.centaur/specs/0001/README.md', 'old_string': 'Pendente', 'new_string': 'Em andamento'}
        self.assertIn('só pelo dev', tools.execute('write_file', {'path': '.centaur/specs/0001/spec-approval.json', 'content': '{}'}))
        tools.execute('read_file', {'path': readme['path']})
        self.assertIn('ainda não tem a aprovação', tools.execute('edit_file', readme))
        self.approve_both()
        self.assertNotIn('Erro', tools.execute('edit_file', readme))
        self.assertEqual(self.document()['state'], 'approved')  # Andamento não desfaz a aprovação.
        tools.execute('edit_file', {**readme, 'old_string': '- [ ] Task 01', 'new_string': '- [x] Task 01'})
        self.assertEqual(self.document()['state'], 'approved')
        tools.execute('edit_file', {**readme, 'old_string': 'Impedir reserva dupla', 'new_string': 'Trocar o banco'})
        self.assertEqual(self.document()['state'], 'unsealed')

    def test_delegation_is_refused_until_the_cited_spec_is_approved(self):
        self.assertEqual(specs.waiting(self.root, 'master/0001 — Task 01', '')['label'], 'master/0001')
        self.assertEqual(specs.waiting(self.root, 'Task 01', 'Leia .centaur/specs/0001/README.md')['label'], 'master/0001')
        self.assertIsNone(specs.waiting(self.root, 'master/00012 — Task 01', 'texto livre'))
        class Client:
            def complete(inner, *args, **kwargs):
                return ModelReply({'role': 'assistant', 'content': 'Relatório'}, 'provider/model')
        tools = SubagentTools(ProjectTools(self.root, lambda _: False), Client(), 'a' * 32, lambda _: None)
        task = {'title': 'master/0001 — Task 01', 'task': 'Criar a trava'}
        self.assertIn('ainda não tem a aprovação', tools.execute('delegate_task', task))
        self.assertEqual(json.loads(tools.execute('delegate_task', {**task, 'mode': 'explore'}))['status'], 'reported')
        self.approve_both()
        self.assertEqual(json.loads(tools.execute('delegate_task', task))['status'], 'reported')

    def test_open_decision_in_the_plan_blocks_and_architecture_is_part_of_the_agreement(self):
        readme = self.spec / 'README.md'
        plan = PLAN + '\n## Arquitetura\nTrava por horário.\n\n## Decisões abertas\n- Qual o fuso?\n'
        readme.write_text(plan, encoding='utf-8')
        contracts.approve(self.root, self.document('contract'))
        with self.assertRaisesRegex(ValueError, 'decisão'):
            contracts.approve(self.root, self.document())
        readme.write_text(plan.replace('- Qual o fuso?', '—'), encoding='utf-8')
        contracts.approve(self.root, self.document())
        readme.write_text(readme.read_text(encoding='utf-8').replace('Trava por horário', 'Fila'), encoding='utf-8')
        self.assertEqual(self.document()['state'], 'unsealed')

ROADMAP = """# Agenda completa

**Status:** Proposto
**Aprovação:** pendente — o dev aprova em /contracts

## Arquitetura
Serviço de reservas com trava por horário.

## Decisões abertas
- Qual o fuso das reservas?

## Andamento
"""


class RoadmapApprovalTests(unittest.TestCase):
    """Roadmap: o dev sela o plano na tela; decisões abertas bloqueiam; andamento não invalida o selo."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.path = self.root / '.centaur/roadmaps/v1/README.md'
        self.path.parent.mkdir(parents=True)
        self.path.write_text(ROADMAP, encoding='utf-8')

    def document(self):
        return next(item for item in contracts.documents(self.root) if item['kind'] == 'roadmap')

    def test_open_decision_blocks_and_the_seal_covers_only_the_plan(self):
        self.assertEqual(contracts.pending(self.root), 1)
        with self.assertRaisesRegex(ValueError, 'decisão'):
            contracts.approve(self.root, self.document())
        self.assertIn('ask_user', contracts.edit_request(self.document()))
        self.path.write_text(ROADMAP.replace('- Qual o fuso das reservas?', '—'), encoding='utf-8')
        contracts.approve(self.root, self.document())
        self.assertEqual(self.document()['state'], 'approved')
        self.path.write_text(self.path.read_text() + 'M1 em andamento\n')
        self.assertEqual(self.document()['state'], 'approved')
        self.path.write_text(self.path.read_text().replace('trava por horário', 'fila'))
        self.assertEqual(self.document()['state'], 'unsealed')

    def test_the_screen_approves_a_roadmap_after_y(self):
        self.path.write_text(ROADMAP.replace('- Qual o fuso das reservas?', '—'), encoding='utf-8')
        terminal = Terminal(self.root, 'model', ChatStore(self.root), None)
        terminal.open_chats('contracts')
        terminal.handle('a')
        terminal.handle('y')
        self.assertIn('aprovado por', terminal.notice)
        self.assertEqual(self.document()['state'], 'approved')

    def test_the_model_cannot_seal_a_roadmap(self):
        tools = ProjectTools(self.root, lambda _: True, approval_mode='never')
        sealed = ROADMAP.replace('pendente — o dev aprova em /contracts', 'IA em hoje · ' + contracts.SEAL + '0' * 64)
        result = tools.execute('write_file', {'path': '.centaur/roadmaps/v1/README.md', 'content': sealed})
        self.assertIn('só pelo dev', result)


if __name__ == '__main__':
    unittest.main()
