"""Entrada do executável centaur."""

import argparse
import curses
import shutil
import sys
from pathlib import Path

from . import __version__

from .history import ChatStore
from .credentials import CredentialStore
from .backends import BACKENDS, create_client, resolve_selection, resolve_effort, resolve_approval_mode, resolve_speed
from .permissions import APPROVAL_MODES
from .config import EFFORTS, save_config, validate, load_config
from .setup import configure_key
from .terminal import Terminal
from .subagents import COST_TIERS
from .startup import StartupWizard
from .login import LoginRequired, sign_in


def connect(backend, model):
    """Cria o cliente; se o CLI oficial perdeu o login, abre o login dele aqui e tenta de novo."""
    try:
        return create_client(backend, model)
    except LoginRequired as error:
        command = shutil.which(error.backend)
        if not (command and sys.stdin.isatty() and sys.stdout.isatty() and sign_in(error.backend, command)):
            raise
        return create_client(backend, model)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'diagnose':
        from .diagnostics import main as diagnose_main
        return diagnose_main(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'status':
        from .status_command import main as status_main
        return status_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description='Centaur CLI experimental: OpenRouter, Codex e Claude',
                                     epilog='Status sem abrir o chat: centaur status [pasta] [--ai]')
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    parser.add_argument('path', nargs='?', default='.', help='Pasta do projeto (padrão: atual)')
    parser.add_argument('--backend', choices=BACKENDS, default=None,
                        help='Backend conectado: openrouter (padrão), codex ou claude')
    parser.add_argument('--model', default=None,
                        help='Modelo principal; subagentes podem escolher modelos do mesmo backend')
    parser.add_argument('--effort', choices=EFFORTS, default=None,
                        help='Esforço de raciocínio do modelo principal (padrão: do provedor)')
    parser.add_argument('--speed', choices=('standard', 'fast'), default=None,
                        help='Velocidade: standard ou fast em modelos compatíveis; fast pode custar mais')
    parser.add_argument('--no-setup', action='store_true',
                        help='Abrir diretamente com flags/preferências, sem o seletor inicial')
    parser.add_argument('--approval-mode', choices=APPROVAL_MODES, default=None,
                        help='Permissões: ask pede aprovação; auto libera baixo risco; never não pergunta')
    parser.add_argument('--configure-key', action='store_true',
                        help='Cadastrar ou substituir a chave com entrada oculta, sem abrir um chat')
    parser.add_argument('--configure-credits-key', action='store_true',
                        help='Cadastrar chave de gerenciamento para consultar o saldo da conta')
    parser.add_argument('--max-subagent-tier', choices=COST_TIERS, default='high',
                        help='Somente OpenRouter: maior faixa de subagentes (padrão: high; não é teto monetário)')
    options = parser.parse_args()
    root = Path(options.path).expanduser().resolve()
    if not root.is_dir():
        parser.error('A pasta do projeto não existe.')
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error('O CLI precisa de um terminal interativo.')
    try:
        if options.configure_credits_key:
            configure_key(CredentialStore(), purpose='credits')
            return
        if options.configure_key:
            configure_key(CredentialStore())
            return
        invalid_config = False
        try:
            saved = load_config(root)
        except ValueError:
            saved, invalid_config = {}, True
        options.backend, model = resolve_selection(root, options.backend, options.model, saved=saved)
        effort = resolve_effort(root, options.backend, options.effort, saved=saved)
        approval_mode = resolve_approval_mode(root, options.approval_mode, saved=saved)
        speed = resolve_speed(root, options.backend, options.speed, saved=saved)
        if not invalid_config and (options.no_setup or saved.get('setup_complete', False)):
            client = connect(options.backend, model)
            if callable(getattr(client, 'check_speed', None)): client.check_speed(model, speed)
        else:
            wizard = StartupWizard(options.backend, model, effort, approval_mode, speed)
            wizard.root = root
            if invalid_config:
                wizard.picker.error = 'Configuração inválida. Revise e salve; o original será preservado em backup.'
            while True:
                selection = curses.wrapper(wizard.run)
                if selection is None:
                    print('Inicialização cancelada.')
                    return
                if selection == 'configure_credits':
                    try:
                        configure_key(CredentialStore(), purpose='credits')
                        wizard.picker.error = ''
                        wizard.picker.catalog_status = 'Chave de créditos cadastrada.'
                    except (RuntimeError, OSError, ValueError) as error:
                        wizard.picker.error = str(error)
                    continue
                backend, model, effort, approval_mode = selection
                speed = wizard.picker.speed
                try:
                    validate(backend, model, effort, approval_mode)
                    # Leave curses before credential entry, preserving masked input.
                    client = connect(backend, model)
                    if callable(getattr(client, 'check_speed', None)): client.check_speed(model, speed)
                    if any(secret and secret in model for secret in getattr(client, 'secrets', ())):
                        raise ValueError('Chave detectada no modelo; informe apenas o ID do modelo.')
                    save_config(root, backend, model, effort, approval_mode, speed)
                except (RuntimeError, OSError, ValueError) as error:
                    wizard.picker.error = str(error)
                    wizard.picker.page, wizard.picker.row = 'fields', len(wizard.picker.fields) - 1
                    continue
                break
        farewell = curses.wrapper(Terminal(root, model, ChatStore(root), client,
                                options.max_subagent_tier, effort=effort, approval_mode=approval_mode, speed=speed).run)
        if isinstance(farewell, str):
            print(farewell)
    except (RuntimeError, ValueError) as error:
        parser.exit(1, f'{error}\n')
    except (OSError, curses.error) as error:
        parser.exit(1, f'Falha no terminal ou histórico: {error}\n')


if __name__ == '__main__':
    main()
