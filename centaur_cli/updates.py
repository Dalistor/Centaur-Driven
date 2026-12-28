"""Versão mais recente do Centaur CLI e atualização da instalação em uso.

A consulta segue o redirecionamento da página pública de releases (sem API, chave ou dados do projeto).
A instalação reaproveita o install.sh da própria release, que confere o SHA-256 do pacote, com o mesmo
instalador (uv ou pipx) e os mesmos extras do ambiente atual.
"""

from dataclasses import dataclass
from importlib import metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

from . import __version__

REPO = 'Dalistor/Centaur-Driven'
LATEST_URL = f'https://github.com/{REPO}/releases/latest'
INSTALLER_URL = 'https://raw.githubusercontent.com/' + REPO + '/cli-v{version}/install.sh'
CHECK_SECONDS = 6 * 3600
VERSION = re.compile(r'\d+(?:\.\d+){1,3}')


def enabled():
    return os.environ.get('CENTAUR_UPDATE_CHECK', '').strip().lower() not in ('0', 'off', 'false', 'no')


def newer(candidate, current=__version__):
    if not all(isinstance(value, str) and VERSION.fullmatch(value) for value in (candidate, current)):
        return False
    def key(value):
        parts = [int(part) for part in value.split('.')]
        return parts + [0] * (4 - len(parts))
    return key(candidate) > key(current)


def latest_version():
    """Versão da release mais recente; RuntimeError quando não dá para saber."""
    try:
        with urlopen(Request(LATEST_URL, method='HEAD', headers={'User-Agent': 'centaur-cli'}), timeout=10) as response:
            tag = urlparse(response.geturl()).path.rpartition('/tag/cli-v')[2]
    except (OSError, ValueError) as error:
        raise RuntimeError('não foi possível consultar as releases no GitHub') from error
    if not VERSION.fullmatch(tag):
        raise RuntimeError('a release mais recente não é do Centaur CLI')
    return tag


@dataclass(frozen=True)
class Installation:
    installer: str = ''   # uv ou pipx; vazio quando o Centaur não deve se atualizar sozinho.
    extras: tuple = ()
    source: str = ''      # Pasta do código, em instalação editável.


def source_folder():
    """Pasta do repositório quando o pacote roda direto do código, sem cópia instalada."""
    try:
        direct = json.loads(metadata.distribution('centaur-cli').read_text('direct_url.json') or '{}')
    except (metadata.PackageNotFoundError, OSError, ValueError):
        direct = {}
    if (direct.get('dir_info') or {}).get('editable'):
        return unquote(urlparse(direct.get('url', '')).path)
    root = Path(__file__).resolve().parents[1]
    return str(root) if (root / 'pyproject.toml').is_file() else ''


def installation(prefix=None):
    """Como este Centaur foi instalado, pelos registros que uv e pipx deixam no ambiente."""
    source = source_folder()
    if source:
        return Installation(source=source)
    prefix = Path(prefix or sys.prefix)
    installer, listed = '', ''
    try:
        if (prefix / 'uv-receipt.toml').is_file():
            installer = 'uv'
            found = re.search(r'name\s*=\s*"centaur-cli"[^}]*?extras\s*=\s*\[([^\]]*)\]',
                              (prefix / 'uv-receipt.toml').read_text(encoding='utf-8'))
            listed = found.group(1) if found else ''
        elif (prefix / 'pipx_metadata.json').is_file():
            installer = 'pipx'
            package = json.loads((prefix / 'pipx_metadata.json').read_text(encoding='utf-8'))['main_package']
            if package.get('package') != 'centaur-cli':
                return Installation()
            found = re.search(r'\[([\w,\s-]+)\]', package.get('package_or_url') or '')
            listed = found.group(1) if found else ''
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return Installation()  # Registro ilegível: melhor orientar do que reinstalar perdendo extras.
    return Installation(installer, tuple(dict.fromkeys(re.findall(r'[a-z]+', listed))))


def manual(current):
    """Orientação quando a atualização não é automática."""
    if current.source:
        return f'Instalação de desenvolvimento: atualize o código com git -C {current.source} pull.'
    return 'Instalação sem uv nem pipx: atualize pelo mesmo meio usado para instalar, ou pelo install.sh do README.'


def install(version, current):
    """Instala a versão no mesmo ambiente, com a saída no terminal. RuntimeError explica a falha."""
    if not VERSION.fullmatch(version) or current.installer not in ('uv', 'pipx'):
        raise RuntimeError(manual(current))
    try:
        with urlopen(Request(INSTALLER_URL.format(version=version), headers={'User-Agent': 'centaur-cli'}), timeout=30) as response:
            script = response.read()
    except (OSError, ValueError) as error:
        raise RuntimeError('não foi possível baixar o instalador da release; nada foi alterado') from error
    if not script.startswith(b'#!/bin/sh'):
        raise RuntimeError('o instalador baixado não é o esperado; nada foi alterado')
    environment = {**os.environ, 'CENTAUR_VERSION': version, 'CENTAUR_INSTALLER': current.installer,
                   'CENTAUR_EXTRAS': ','.join(current.extras), 'CENTAUR_COMPANIONS': 'none'}
    try:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'install.sh'
            path.write_bytes(script)
            if subprocess.run(['sh', str(path)], env=environment).returncode:
                raise RuntimeError('o instalador falhou; veja a saída acima')
        # O instalador pode ter terminado bem em outro ambiente: confira o que está em uso.
        shown = subprocess.run([str(Path(sys.prefix) / 'bin' / 'centaur'), '--version'],
                               capture_output=True, text=True, timeout=60).stdout.split()
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f'não foi possível concluir a instalação ({type(error).__name__})') from error
    if shown[-1:] != [version]:
        raise RuntimeError('o instalador terminou, mas esta instalação continua em outra versão')
