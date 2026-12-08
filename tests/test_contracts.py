"""Tela de contratos: leitura formatada, aprovação só pelo dev e pedidos de edição à IA."""
import json
from pathlib import Path
import tempfile
import unittest

from centaur_cli import contracts
from centaur_cli.history import ChatStore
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
        for expected in ('1 aguardando sua aprovação', 'agendamento v1', 'SPECS', 'O QUE SERÁ FEITO', 'RES-01'):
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
        self.assertIn('só contratos', terminal.notice)
        terminal.handle('\x1b')
        terminal.handle('\x1b')
        self.assertFalse(terminal.browser)


if __name__ == '__main__':
    unittest.main()
