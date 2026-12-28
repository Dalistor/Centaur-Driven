"""Contratos, specs e registros de implementação: leitura formatada e aprovação de contratos e specs pelo dev."""

from datetime import datetime, timezone
import getpass
import hashlib
import json
from pathlib import Path
import re
import subprocess
import textwrap
from uuid import uuid4

from .conversation import TranscriptLine
from . import specs

# A referência de uma aprovação feita na tela carrega o hash do conteúdo aprovado: qualquer mudança depois a invalida.
SEAL = specs.SEAL
KINDS = {'contract': 'CONTRATOS', 'roadmap': 'ROADMAPS', 'spec': 'SPECS', 'implement': 'IMPLEMENTAÇÕES'}
# O roadmap é Markdown: a aprovação fica no campo **Aprovação:** e o selo cobre o plano, não o andamento.
APPROVAL_LINE = re.compile(r'^\*\*Aprovação:\*\*[ \t]*(.*)$', re.M)
PROGRESS_SECTIONS = ('Andamento',)
STATES = {'draft': '● aguarda aprovação', 'approved': '✓ aprovado', 'unsealed': '! aprovação não conferida',
          'retired': '○ retirado', 'invalid': '! inválido', 'closed': '○ encerrada'}
WAITING = specs.WAITING
KNOWN = ('schema', 'id', 'version', 'title', 'scope', 'status', 'intent', 'extends', 'boundaries', 'autonomy',
         'decisions', 'rules', 'approval')
IMPLEMENT_LIMIT = 40
NEW_REQUEST = ('$spec Crie um contrato em rascunho preenchendo só o que cabe neste escopo; o que faltar vira decisão aberta.\n'
               'Objetivo: ')
NEW_FIELDS = '\nLimites (não mexer): \nFora do escopo: \nAutonomia da IA: '


def fingerprint(data):
    body = {key: value for key, value in data.items() if key not in ('status', 'approval')}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def state(data):
    if not isinstance(data, dict):
        return 'invalid'
    status = data.get('status')
    if status == 'approved':
        approval = data.get('approval')
        sealed = isinstance(approval, dict) and approval.get('reference') == SEAL + fingerprint(data)
        return 'approved' if sealed else 'unsealed'
    return status if status in ('draft', 'retired') else 'invalid'


def is_contract(relative):
    parts = Path(relative).parts
    return len(parts) >= 3 and parts[:2] == ('.centaur', 'contracts') and Path(relative).suffix.lower() == '.json'


def parsed(text):
    try:
        data = json.loads(text) if text else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def plan_fingerprint(text):
    """Hash do plano de um roadmap: sem a linha de aprovação, o status e as seções de andamento."""
    kept, skipping = [], False
    for line in str(text).splitlines():
        heading = re.match(r'^##\s+(.+?)\s*$', line)
        if heading:
            skipping = heading.group(1) in PROGRESS_SECTIONS
        if skipping or re.match(r'^\*\*(Status|Aprovação):\*\*', line):
            continue
        kept.append(line.rstrip())
    return hashlib.sha256('\n'.join(kept).strip().encode('utf-8')).hexdigest()


def markdown_state(text):
    """None sem o campo; senão draft, approved ou unsealed (plano mudou depois do selo)."""
    match = APPROVAL_LINE.search(str(text or ''))
    if not match:
        return None
    seal = re.search(re.escape(SEAL) + r'([0-9a-f]{64})', match.group(1))
    if not seal:
        return 'draft'
    return 'approved' if seal.group(1) == plan_fingerprint(text) else 'unsealed'


def guard(root, relative, before, content):
    """Recusa o que só o dev pode fazer: aprovar contrato, spec ou roadmap, alterar versão aprovada e iniciar spec sem aprovação."""
    specs.guard(root, relative, before, content)
    path = Path(relative)
    if path.suffix.lower() == '.md' and 'roadmaps' in path.parts:
        after_line, before_line = APPROVAL_LINE.search(content or ''), APPROVAL_LINE.search(before or '')
        if after_line and SEAL in after_line[0] and (not before_line or before_line[0] != after_line[0]):
            raise ValueError('A aprovação de roadmap é registrada só pelo dev, na tela /contracts: mantenha '
                             '"**Aprovação:** pendente" e peça a ele para ler e aprovar.')
    if not is_contract(relative):
        return
    if (parsed(before) or {}).get('status') == 'approved':
        raise ValueError('Versão aprovada de contrato é imutável: crie a próxima versão (vNNN+1) como draft.')
    after = parsed(content)
    if after and (after.get('status') == 'approved' or 'approval' in after):
        raise ValueError('A aprovação de contrato é registrada só pelo dev, na tela /contracts: grave status draft, sem '
                         'approval, e peça a ele para abrir /contracts e aprovar.')


def author(root):
    try:
        name = subprocess.run(['git', '-C', str(root), 'config', 'user.name'], capture_output=True, text=True,
                              timeout=5, stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        name = ''
    return name or getpass.getuser()


def write_atomic(path, text):
    temporary = path.with_name(f'.{path.name}.{uuid4().hex[:8]}.tmp')
    try:
        temporary.write_text(text, encoding='utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def approve_roadmap(root, document):
    """Sela o plano do roadmap: autor, data e o hash do plano no campo **Aprovação:**."""
    path = Path(document['path'])
    text = path.read_text(encoding='utf-8')
    if text != document['data']['plan']:
        raise ValueError('o roadmap mudou depois que você o abriu; releia antes de aprovar')
    by, at = author(root), datetime.now(timezone.utc).isoformat(timespec='seconds')
    line = f'**Aprovação:** {by} em {at[:16].replace("T", " ")} UTC · {SEAL}{plan_fingerprint(text)}'
    write_atomic(path, APPROVAL_LINE.sub(lambda _: line, text, count=1))
    return {'by': by, 'at': at}


def obstacle(root, document):
    """Por que este documento não pode ser aprovado agora; vazio quando pode."""
    if document['kind'] not in ('contract', 'roadmap', 'spec'):
        return 'registros de implementação não têm aprovação'
    if document['kind'] == 'roadmap' and not document['state']:
        return 'falta o campo **Aprovação:** neste roadmap; peça à IA com E'
    if document['state'] not in WAITING:
        return 'não está aguardando aprovação (' + STATES.get(document['state'], document['state']).lstrip('✓○! ') + ')'
    data = document['data']
    if document['kind'] != 'contract':
        decisions = specs.open_decisions(data['plan'])
        if decisions:
            return f'há {len(decisions)} decisão(ões) aberta(s); peça à IA para resolvê-las com E'
        if document['kind'] == 'roadmap':
            return ''
    if document['kind'] == 'spec':
        if not data['summary'].strip():
            return 'falta a versão em linguagem simples desta spec; peça à IA com E'
        contract = specs.contract_path(root, data['plan'])
        if contract and state(read_contract(contract)) != 'approved':
            return f'aprove antes o contrato {contract.parent.name} v{version_of(contract)}, que define as regras desta spec'
        return ''
    if data.get('decisions'):
        return f'há {len(data["decisions"])} decisão(ões) aberta(s); peça à IA para resolvê-las com E'
    if not data.get('rules') or not str(data.get('title', '')).strip():
        return 'contrato sem título ou sem regras'
    return ''


def read_contract(path):
    try:
        return parsed(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError):
        return None


def reading(document):
    """Identifica o conteúdo que o dev tem na tela, para não aprovar outro que o substituiu."""
    data = document['data']
    if document['kind'] != 'contract':
        decisions = specs.open_decisions(data['plan'])
        if decisions:
            return f'há {len(decisions)} decisão(ões) aberta(s); peça à IA para resolvê-las com E'
        if document['kind'] == 'roadmap':
            return ''
    if document['kind'] == 'spec':
        return specs.fingerprint(document['label'], data['plan'], data['summary'])
    return fingerprint(data) if data else ''


def approve(root, document):
    """Registra a aprovação do dev e devolve os dados dela."""
    reason = obstacle(root, document)
    if reason:
        raise ValueError(reason)
    if document['kind'] == 'roadmap':
        return approve_roadmap(root, document)
    if document['kind'] == 'spec':
        return specs.approve(document, author(root))
    path = Path(document['path'])
    data = parsed(path.read_text(encoding='utf-8'))
    if fingerprint(data) != fingerprint(document['data']):
        raise ValueError('o contrato mudou depois que você o abriu; releia antes de aprovar')
    data['status'] = 'approved'
    data['approval'] = {'by': author(root), 'at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                        'reference': SEAL + fingerprint(data)}
    write_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + '\n')
    data['kind'] = 'contract'
    return data


def version_of(path):
    match = re.fullmatch(r'v(\d+)', Path(path).stem)
    return int(match.group(1)) if match else 0


def documents(root):
    """O que o dev lê nesta pasta: o que aguarda aprovação primeiro, depois contratos, specs e implementações."""
    root = Path(root).resolve()
    found = []
    for directory in sorted((root / '.centaur' / 'contracts').glob('*/')):
        versions = sorted((path for path in directory.glob('v*.json') if version_of(path)), key=version_of)
        loaded = []
        for path in versions:
            try:
                data = parsed(path.read_text(encoding='utf-8'))
            except OSError:
                data = None
            loaded.append((path, data))
        for index, (path, data) in enumerate(loaded):
            current = state(data)
            latest = index == len(loaded) - 1
            # Além da última versão, fica visível a aprovada vigente que um rascunho ainda não substituiu.
            vigent = current in ('approved', 'unsealed') and not any(state(later) in ('approved', 'unsealed') for _, later in loaded[index + 1:])
            if not (latest or vigent):
                continue
            found.append({'kind': 'contract', 'path': path, 'relative': path.relative_to(root).as_posix(), 'data': data,
                          'state': current, 'label': f'{directory.name} v{version_of(path)}',
                          'title': str((data or {}).get('title') or directory.name),
                          'previous': next((earlier for _, earlier in reversed(loaded[:index]) if earlier), None)})
    for path in sorted((root / '.centaur' / 'roadmaps').glob('*/README.md')):
        try:
            text = path.read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            continue
        heading = re.search(r'^#\s+(.+)', text, re.M)
        found.append({'kind': 'roadmap', 'path': path, 'relative': path.relative_to(root).as_posix(), 'data': {'plan': text},
                      'state': markdown_state(text) or '', 'label': path.parent.name,
                      'title': heading.group(1).strip() if heading else path.parent.name, 'previous': None})
    found += specs.documents(root)
    records = sorted((root / '.centaur' / 'implements').glob('*/README.md'), reverse=True)[:IMPLEMENT_LIMIT]
    for path in records:
        try:
            heading = re.search(r'^#\s+(.+)', path.read_text(encoding='utf-8'), re.M)
        except OSError:
            heading = None
        found.append({'kind': 'implement', 'path': path, 'relative': path.relative_to(root).as_posix(), 'data': None,
                      'state': '', 'label': path.parent.name, 'title': heading.group(1).strip() if heading else path.parent.name,
                      'previous': None})
    order = {'draft': 0, 'unsealed': 0, 'invalid': 1}
    return sorted(found, key=lambda item: (list(KINDS).index(item['kind']), order.get(item['state'], 2)))


def pending(root):
    return sum(item['state'] in WAITING for item in documents(root))


def changes(previous, current):
    """Diferença entre duas versões em termos de regras e cláusulas; marcas por ID de regra."""
    before = {rule.get('id'): rule for rule in previous.get('rules', []) if isinstance(rule, dict)}
    after = {rule.get('id'): rule for rule in current.get('rules', []) if isinstance(rule, dict)}
    marks = {identifier: '+ nova' for identifier in after if identifier not in before}
    marks.update({identifier: '~ alterada' for identifier in after
                  if identifier in before and after[identifier] != before[identifier]})
    removed = [identifier for identifier in before if identifier not in after]
    names = {'intent': 'intenção', 'boundaries': 'limites', 'autonomy': 'autonomia', 'decisions': 'decisões abertas', 'extends': 'herança'}
    clauses = [label for key, label in names.items() if previous.get(key) != current.get(key)]
    parts = [f'{sum(mark == "+ nova" for mark in marks.values())} regra(s) nova(s)' if '+ nova' in marks.values() else '',
             f'{sum(mark == "~ alterada" for mark in marks.values())} alterada(s)' if '~ alterada' in marks.values() else '',
             'removida(s): ' + ', '.join(map(str, removed)) if removed else '',
             'mudou ' + ', '.join(clauses) if clauses else '']
    return ' · '.join(part for part in parts if part) or 'sem diferença de regras ou cláusulas', marks


def render(document, width, technical=False):
    """Linhas prontas para a tela: o contrato como documento, não como JSON; a spec pelo resumo, salvo `technical`."""
    width = max(20, width)
    lines = []

    def add(text='', style='text', indent='', hanging=None):
        hanging = indent if hanging is None else hanging
        wrapped = textwrap.wrap(str(text), width, initial_indent=indent, subsequent_indent=hanging) or ['']
        lines.extend(TranscriptLine(line, style) for line in wrapped)

    def section(title, items, note=''):
        if not items:
            return
        add()
        add(title + (' · ' + note if note else ''), 'green')
        if isinstance(items, str):
            return add(items, 'text', '  ')
        for item in items:
            add(item if isinstance(item, str) else json.dumps(item, ensure_ascii=False), 'text', '  · ', '    ')

    if document['kind'] == 'spec':
        from .markdown import render as render_markdown
        plan, summary, current = document['data']['plan'], document['data']['summary'], document['state']
        add(f'{document["label"]} · {STATES[current]} · andamento: {document["progress"]}', 'warning' if current in WAITING else 'ok')
        if current == 'unsealed':
            add('O combinado mudou depois da sua aprovação. Leia de novo e use A para aprovar.', 'warning')
        if not summary.strip():
            add('Ainda não há versão em linguagem simples; E pede à IA. Abaixo, o plano técnico.', 'warning')
        elif technical:
            add('Plano técnico, usado pela IA · T volta à versão simples', 'muted')
        else:
            add('T mostra o plano técnico', 'muted')
        add()
        return lines + list(render_markdown(plan if technical or not summary.strip() else summary, width, 'text', ''))
    if document['kind'] != 'contract':
        try:
            body = Path(document['path']).read_text(encoding='utf-8')
        except OSError as error:
            return [TranscriptLine(f'Não foi possível ler {document["relative"]}: {error}', 'warning')]
        add(document['relative'], 'muted')
        approval = document['state'] if document['kind'] == 'roadmap' else ''
        if approval == 'approved':
            add('✓ plano aprovado · o conteúdo confere com a aprovação', 'ok')
        elif approval == 'unsealed':
            add('! o plano mudou depois da aprovação · leia e use A para aprovar de novo', 'warning')
        elif approval == 'draft':
            decisions = specs.open_decisions(body)
            add(f'● aguarda sua aprovação · {len(decisions)} decisão(ões) aberta(s): E pede à IA para resolver' if decisions
                else '● aguarda sua aprovação · revise marcos e arquitetura e use A para aprovar', 'warning')
        add()
        from .markdown import render as render_markdown  # Tardio: a tela importa as ferramentas, que importam este módulo.
        return lines + list(render_markdown(body, width, 'text', ''))
    data = document['data']
    if data is None:
        add('JSON inválido em ' + document['relative'], 'warning')
        try:
            add(Path(document['path']).read_text(encoding='utf-8')[:4000], 'muted')
        except OSError:
            pass
        return lines
    current = document['state']
    add(data.get('title') or data.get('id', ''), 'title')
    add(f'{data.get("id", "?")} · v{data.get("version", "?")} · escopo {data.get("scope", "?")} · {STATES.get(current, current)}',
        'warning' if current in ('draft', 'unsealed', 'invalid') else 'ok')
    approval = data.get('approval') if isinstance(data.get('approval'), dict) else {}
    if current == 'approved':
        add(f'Aprovado por {approval.get("by", "?")} em {str(approval.get("at", "?"))[:16].replace("T", " ")} · conteúdo confere com a aprovação', 'muted')
    elif current == 'unsealed':
        add('Marcado como aprovado fora desta tela, ou alterado depois de aprovado'
            + (f' (por {approval["by"]})' if approval.get('by') else '') + '. Leia e use A para registrar a sua aprovação.', 'warning')
    marks = {}
    if document.get('previous'):
        summary, marks = changes(document['previous'], data)
        add(f'Muda em relação à v{document["previous"].get("version", "?")}: {summary}', 'blue')
    section('INTENÇÃO', data.get('intent'))
    rules = [rule for rule in data.get('rules', []) if isinstance(rule, dict)]
    if rules:
        add()
        add(f'O QUE SERÁ FEITO · {len(rules)} regra(s)', 'green')
    for rule in rules:
        mark = marks.get(rule.get('id'))
        add(f'{rule.get("id", "?")} · {rule.get("description", "")}' + (f'   [{mark}]' if mark else ''), 'title', '  ', '    ')
        for criterion in rule.get('acceptance', []) or []:
            add(criterion, 'text', '    ✓ ', '      ')
        if rule.get('depends_on'):
            add('depende de ' + ', '.join(map(str, rule['depends_on'])), 'muted', '    ')
        for key, value in rule.items():
            if key not in ('id', 'description', 'acceptance', 'depends_on') and value not in (None, '', [], {}):
                add(f'{key}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}', 'muted', '    ', '      ')
    section('LIMITES', data.get('boundaries'), 'o que a IA não pode mudar')
    section('AUTONOMIA', data.get('autonomy'), 'o que a IA decide sozinha')
    section('DECISÕES ABERTAS', data.get('decisions'), 'bloqueiam a aprovação')
    section('HERDA DE', data.get('extends'))
    for key, value in data.items():
        if key not in KNOWN and value not in (None, '', [], {}):
            section(key.upper(), value if isinstance(value, (list, str)) else json.dumps(value, ensure_ascii=False))
    add()
    add(document['relative'], 'muted')
    return lines


def edit_request(document):
    """Início do pedido de edição que vai para o campo de mensagem; o dev completa com o que quer mudar."""
    if document['kind'] in ('spec', 'roadmap'):
        decisions = specs.open_decisions(document['data']['plan'])
        skill = '$roadmap' if document['kind'] == 'roadmap' else '$spec'
        if decisions:
            return (f'{skill} Resolva comigo as {len(decisions)} decisão(ões) aberta(s) de {document["relative"]}, uma pergunta '
                    'por vez com ask_user em campo aberto; registre cada resposta no plano e retire-a de "Decisões abertas". ')
        if document['kind'] == 'roadmap':
            return f'$roadmap Edite o plano de {document["relative"]} (a aprovação será pedida de novo). Alteração: '
    if document['kind'] == 'spec':
        if not document['data']['summary'].strip():
            return (f'$spec Escreva a versão em linguagem simples ({specs.SUMMARY}) da spec {document["label"]} '
                    f'({document["relative"]}), sem mudar o plano. ')
        return f'$spec Edite a spec {document["label"]} ({document["relative"]}) e a versão em linguagem simples dela. Alteração: '
    if document['kind'] != 'contract' or document['data'] is None:
        return f'Edite {document["relative"]}. Alteração: '
    data = document['data']
    if document['state'] == 'draft' and data.get('decisions'):
        return (f'$spec Resolva comigo as {len(data["decisions"])} decisão(ões) aberta(s) do contrato {data.get("id")} '
                f'v{data.get("version")} ({document["relative"]}), uma pergunta por vez com ask_user em campo aberto; '
                'registre cada resposta nas regras, limites ou autonomia e retire-a de decisions. ')
    if document['state'] == 'draft':
        return f'$spec Edite o contrato {data.get("id")} v{data.get("version")} ({document["relative"]}), ainda em rascunho. Alteração: '
    return (f'$spec Crie a próxima versão, em rascunho, do contrato {data.get("id")} a partir de {document["relative"]}, '
            'preservando os IDs das regras. Alteração: ')
