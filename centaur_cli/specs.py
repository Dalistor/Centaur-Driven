"""Aprovação de specs: o resumo que o dev lê, o registro do que ele aprovou e as travas que dependem disso."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from uuid import uuid4

from .status import field, inside, snapshot, workspace_scopes

SUMMARY = 'resumo.md'
APPROVAL = 'spec-approval.json'
SEAL = 'centaur-tui:sha256:'
WAITING = ('draft', 'unsealed')
CLOSED = ('Concluída', 'Cancelada')
STARTED = ('Em andamento', 'Em revisão', 'Concluída')
NO_DECISION = ('—', '-', 'nenhuma', 'nenhuma.', 'sem decisões abertas', 'sem decisões abertas.')
# O que o dev aprova. Tasks, checklist, status e diferenças do plano mudam durante a execução sem pedir nova aprovação.
AGREED_FIELDS = ('Contrato', 'Regras')
AGREED_SECTIONS = ('Objetivo e demonstração', 'Impacto previsto', 'Autonomia e decisões', 'Validação e integração')


def section(plan, title):
    match = re.search(r'^## ' + re.escape(title) + r'[ \t]*$(.*?)(?=^## |\Z)', plan, re.M | re.S)
    return match.group(1).strip() if match else ''


def open_decisions(text):
    """Itens da seção "## Decisões abertas" de uma spec ou roadmap; travessão ou "Nenhuma" não contam."""
    items = re.findall(r'^\s*(?:[-*]|\d+[.)])\s+(?:\[ \]\s*)?(.+?)\s*$', section(str(text or ''), 'Decisões abertas'), re.M)
    return [item for item in items if item.casefold() not in NO_DECISION and not item.startswith('[x]')]


def fingerprint(identifier, plan, summary):
    agreed = [identifier, summary.strip(), *(field(plan, name) for name in AGREED_FIELDS),
              *(section(plan, title) for title in AGREED_SECTIONS)]
    # Só entra quando existe: aprovações de planos sem a seção continuam valendo.
    agreed += filter(None, [section(plan, 'Arquitetura')])
    return hashlib.sha256(json.dumps(agreed, ensure_ascii=False).encode('utf-8')).hexdigest()


def read(path):
    try:
        return Path(path).read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return ''


def approval_state(identifier, folder, plan):
    """draft: nunca aprovada; unsealed: o combinado mudou depois; approved: confere com o que o dev leu."""
    try:
        reference = json.loads(read(folder / APPROVAL))['reference']
    except (ValueError, KeyError, TypeError):
        return 'draft'
    return 'approved' if reference == SEAL + fingerprint(identifier, plan, read(folder / SUMMARY)) else 'unsealed'


def documents(root):
    root, found = Path(root).resolve(), []
    for spec in snapshot(root)['specs'].values():
        path = root / spec['path']
        plan, summary = read(path), read(path.parent / SUMMARY)
        heading = re.search(r'^#\s+(.+)', summary, re.M)
        state = 'closed' if spec['status'].startswith(CLOSED) else approval_state(spec['id'], path.parent, plan)
        found.append({'kind': 'spec', 'path': path, 'relative': spec['path'], 'data': {'plan': plan, 'summary': summary},
                      'state': state, 'progress': spec['status'], 'label': spec['id'],
                      'title': heading.group(1).strip() if heading else spec['title'], 'previous': None})
    return found


def contract_path(root, plan):
    match = re.search(r'([\w.-]+)@v?(\d+)', field(plan, 'Contrato'))
    return Path(root) / '.centaur' / 'contracts' / match.group(1) / f'v{int(match.group(2)):03d}.json' if match else None


def approve(document, by):
    path, data = Path(document['path']), document['data']
    seen = fingerprint(document['label'], data['plan'], data['summary'])
    if fingerprint(document['label'], read(path), read(path.parent / SUMMARY)) != seen:
        raise ValueError('a spec mudou depois que você a abriu; releia antes de aprovar')
    approval = {'by': by, 'at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'reference': SEAL + seen}
    target = path.parent / APPROVAL
    temporary = target.with_name(f'.{target.name}.{uuid4().hex[:8]}.tmp')
    try:
        temporary.write_text(json.dumps(approval, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return approval


def identify(root, relative):
    """ID qualificado da spec cujo README é este caminho; None para qualquer outro arquivo."""
    path = Path(relative)
    if path.name != 'README.md':
        return None
    try:
        for scope, config in workspace_scopes(root).items():
            if inside(root, config['specs']) == root / path.parent.parent:
                return f'{scope}/{path.parent.name}'
    except (OSError, ValueError, KeyError, TypeError):
        pass  # Workspace inválido já é relatado por /status; aqui não há spec reconhecível.
    return None


def guard(root, relative, before, content):
    """Recusa que o agente aprove uma spec ou a coloque em execução sem a aprovação do dev."""
    if Path(relative).name.lower() == APPROVAL:
        raise ValueError('A aprovação de spec é registrada só pelo dev, na tela /contracts: peça a ele para ler e aprovar.')
    status = field(content, 'Status')
    if not status.startswith(STARTED) or status == field(before or '', 'Status'):
        return
    identifier = identify(Path(root).resolve(), relative)
    if identifier and approval_state(identifier, (Path(root) / relative).parent, content) != 'approved':
        raise ValueError(refusal(identifier))


def refusal(identifier):
    return (f'A spec {identifier} ainda não tem a aprovação do dev para o conteúdo atual, e sem ela a execução não começa. '
            f'Confira se {SUMMARY} existe ao lado do README da spec e peça a ele para ler e aprovar na tela /contracts.')


def mentioned(document, text):
    scope, name = document['label'].split('/', 1)
    number = re.match(r'\d+(?=-)', name)
    names = [document['label'], Path(document['relative']).parent.as_posix(), *([f'{scope}/{number.group()}'] if number else [])]
    return any(re.search(r'(?<![\w/-])' + re.escape(item) + r'(?![\w-])', text) for item in names)


def waiting(root, *texts):
    """A primeira spec sem aprovação citada; o primeiro texto que cita alguma spec decide."""
    found = documents(root)
    for text in texts:
        cited = [item for item in found if mentioned(item, text)]
        if cited:
            return next((item for item in cited if item['state'] in WAITING), None)
    return None


def waiting_run(root, command):
    """A spec sem aprovação que um pedido $run ou /run quer executar; aceita o ID sem o escopo."""
    match = re.match(r'[$/]run\s+(\S+)', command)
    if not match:
        return None
    wanted = match.group(1)
    return waiting(root, command) or next((item for item in documents(root) if item['state'] in WAITING
                                           and item['label'].split('/', 1)[1] == wanted), None)
