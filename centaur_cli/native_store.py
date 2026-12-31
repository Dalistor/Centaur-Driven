"""Registro da conversa nativa (Claude ou Codex CLI) de cada chat, para retomá-la em outro processo.

Guarda só identificadores e impressões digitais: o texto fica na transcrição do próprio CLI. O registro
existe apenas entre etapas concluídas; durante uma etapa ele é retirado, porque a transcrição pode
terminar em qualquer ponto e retomá-la duplicaria mensagens.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .credentials import credentials_path

IDENTIFIER = re.compile(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}')
OWNER = re.compile(r'[0-9a-f]{32}')


def lifetime(backend='claude'):
    """Por quanto tempo o cache do provedor ainda pode existir; depois disso, retomar não economiza.

    O CLI pede cache de uma hora na assinatura e de cinco minutos com chave de API.
    A OpenAI não informa um prazo ao Codex; meia hora é o mesmo tempo em que uma sessão ociosa fica aberta.
    """
    if backend == 'codex':
        return 1800
    return 300 if os.environ.get('ANTHROPIC_API_KEY', '').strip() else 3600


def workspace():
    """Pasta fixa e vazia onde o CLI roda: ela entra no contexto dele e localiza a transcrição."""
    path = credentials_path().parent / 'native'
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def record_path(owner):
    return credentials_path().parent / 'native-sessions' / (owner + '.json') if OWNER.fullmatch(str(owner or '')) else None


def transcripts(identifier, backend='claude'):
    if not IDENTIFIER.fullmatch(str(identifier or '')):
        return []
    if backend == 'codex':
        base = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'sessions'
        return list(base.glob('*/*/*/rollout-*' + identifier + '*'))
    base = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects'
    return list(base.glob('*/' + identifier + '*'))


def save(owner, value):
    path = record_path(owner)
    if path is None:
        return
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor, temporary = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
        with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
            json.dump({**value, 'pid': os.getpid(), 'used_at': time.time()}, output)
        os.replace(temporary, path)
    except OSError:
        # Sem registro a próxima abertura reenvia o histórico, como sempre foi.
        if temporary:
            Path(temporary).unlink(missing_ok=True)


def read(owner):
    path = record_path(owner)
    try:
        value = json.loads(path.read_text(encoding='utf-8')) if path else None
    except (OSError, ValueError):
        return None
    if (not isinstance(value, dict) or not IDENTIFIER.fullmatch(str(value.get('session')))
            or not isinstance(value.get('synced'), list) or not isinstance(value.get('roles'), list)
            or value.setdefault('backend', 'claude') not in ('claude', 'codex')
            or type(value.get('used_at')) not in (int, float) or type(value.get('pid')) is not int):
        return None
    return value


def recent(owner):
    value = read(owner)
    return value if value and 0 <= time.time() - value['used_at'] < lifetime(value['backend']) else None


def busy(owner):
    """Outro Centaur aberto está com esta conversa: não retomar, nem apagar o que é dele."""
    value = recent(owner)
    if not value or value['pid'] == os.getpid():
        return False
    try:
        os.kill(value['pid'], 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def usable(owner):
    """O registro, se a conversa ainda deve estar no cache e nenhum outro Centaur aberto a usa."""
    return None if busy(owner) else recent(owner)


def unlink(owner):
    path = record_path(owner)
    if path:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def erase(identifier, backend='claude'):
    if backend == 'codex' and IDENTIFIER.fullmatch(str(identifier or '')) and (command := shutil.which('codex')):
        # O Codex também indexa a conversa em um banco próprio; só ele a remove por inteiro.
        try:
            subprocess.run([command, 'delete', '--force', identifier], stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass
    for path in transcripts(identifier, backend):
        try:
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink(missing_ok=True)
        except OSError:
            pass


def forget(owner):
    """Apaga o registro e a transcrição correspondente do CLI."""
    value = read(owner)
    if value:
        erase(value['session'], value['backend'])
    unlink(owner)
