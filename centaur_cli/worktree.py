"""Cópia de trabalho e branch próprias de um executor; o coordenador revisa e integra."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from .tools import ProjectTools, stop_background

BRANCH_PREFIX = 'centaur/'
# Artefatos de execução nunca viram parte do trabalho de um executor.
EXCLUDED = ('.centaur/tool-output', '.centaur/worktrees', '.centaur/tmp')
IDENTITY = {'GIT_AUTHOR_NAME': 'Centaur', 'GIT_AUTHOR_EMAIL': 'centaur@localhost',
            'GIT_COMMITTER_NAME': 'Centaur', 'GIT_COMMITTER_EMAIL': 'centaur@localhost'}
STATE_TOOLS = ('read_file', 'write_file', 'edit_file', 'list_files', 'glob', 'grep', 'view_image')
DIFFSTAT_LIMIT = 4000
# Dependências instaladas que o Git ignora: a cópia aponta para as do projeto em vez de cada executor refazê-las.
SHARED_DIRECTORIES = ('node_modules', '.venv', 'venv')


class IsolationUnavailable(Exception):
    """Não há como isolar aqui (sem Git, sem commit); o executor trabalha na árvore do coordenador."""


class MergeConflict(Exception):
    """A integração exigiria resolver conflitos; nada foi alterado."""


def git(root, *arguments, env=None, data=None, check=True, timeout=120):
    try:
        done = subprocess.run(['git', '-C', str(root), '-c', 'core.quotepath=off', *arguments], input=data,
                              capture_output=True, timeout=timeout, stdin=None if data is not None else subprocess.DEVNULL,
                              env={**os.environ, **IDENTITY, 'GIT_TERMINAL_PROMPT': '0', **(env or {})})
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f'git {arguments[0]} não concluiu: {error}') from error
    if check and done.returncode:
        raise RuntimeError(f'git {arguments[0]} falhou: ' + ' '.join(done.stderr.decode('utf-8', 'replace').split())[:300])
    return done


def text(done):
    return done.stdout.decode('utf-8', 'replace').strip()


def stage(root, env=None):
    """Tudo o que o Git rastrearia, menos os artefatos de execução (um pathspec de exclusão falha se já forem ignorados)."""
    git(root, 'add', '-A', env=env)
    git(root, 'reset', '-q', 'HEAD', '--', *EXCLUDED, env=env, check=False)  # Voltam a ser o que o HEAD tem, se tiver.


def snapshot(root):
    """Commit com o estado atual da árvore (rastreados e novos não ignorados), sem tocar no índice nem no HEAD."""
    head = text(git(root, 'rev-parse', '--verify', '--quiet', 'HEAD^{commit}', check=False))
    if not head:
        raise IsolationUnavailable('o repositório ainda não tem commit')
    index = Path(text(git(root, 'rev-parse', '--path-format=absolute', '--git-path', 'index')))
    with tempfile.TemporaryDirectory(prefix='centaur-index-') as directory:
        temporary = Path(directory) / 'index'
        if index.is_file():
            shutil.copyfile(index, temporary)  # Parte do índice real: só o que mudou é relido.
        env = {'GIT_INDEX_FILE': str(temporary)}
        stage(root, env)
        tree = text(git(root, 'write-tree', env=env))
    if tree == text(git(root, 'rev-parse', head + '^{tree}')):
        return head
    return text(git(root, 'commit-tree', tree, '-p', head, '-m', 'centaur: estado de trabalho do coordenador'))


def slug(title):
    words = re.sub(r'[^a-z0-9]+', '-', str(title).lower()).strip('-')
    return words[:32].strip('-') or 'task'


class Isolation:
    """A cópia de trabalho de um executor, da criação ao registro do que ele fez."""

    def __init__(self, source, project, agent_id, title):
        self.source, self.project = Path(source).resolve(), Path(project).resolve()
        # Sem .git na raiz não há o que consultar: nenhum processo é iniciado em projetos fora do Git.
        if not (self.source / '.git').exists() or not shutil.which('git'):
            raise IsolationUnavailable('a pasta não é a raiz de um repositório Git')
        self.base = snapshot(self.source)
        self.branch = f'{BRANCH_PREFIX}{agent_id[:8]}-{slug(title)}'
        holder = self.project / '.centaur' / 'worktrees'
        holder.mkdir(parents=True, exist_ok=True, mode=0o700)
        ignore = holder / '.gitignore'
        if not ignore.exists():
            ignore.write_text('*\n', encoding='utf-8')  # A pasta se ignora sozinha, sem mexer no .gitignore do projeto.
        self.path = holder / agent_id[:8]
        git(self.source, 'worktree', 'prune', check=False)
        if self.path.exists():
            raise IsolationUnavailable('já existe uma cópia de trabalho com este identificador')
        git(self.source, 'worktree', 'add', '--quiet', '-b', self.branch, str(self.path), self.base, timeout=600)
        self.path = self.path.resolve()
        # Projeto que não versiona .centaur: specs e registros continuam no lugar de sempre.
        self.shared_state = not (self.path / '.centaur').exists()
        self.commit = self.base
        for name in SHARED_DIRECTORIES:
            origin, link = self.source / name, self.path / name
            ignored = origin.is_dir() and not git(self.source, 'check-ignore', '-q', name, check=False).returncode
            if ignored and not link.exists() and not link.is_symlink():
                try:
                    link.symlink_to(origin, target_is_directory=True)
                except OSError:
                    pass

    def unlink_shared(self):
        """Links para pastas do projeto (os daqui ou os que o executor criou) não fazem parte do trabalho."""
        for entry in self.path.iterdir():
            if entry.is_symlink() and self.source in (entry.resolve(), *entry.resolve().parents):
                entry.unlink()

    def finish(self, title):
        """Registra o trabalho na branch e desfaz a cópia; devolve o que o coordenador precisa para revisar."""
        try:
            stop_background(self.path)
            self.unlink_shared()
            stage(self.path)
            if git(self.path, 'diff', '--cached', '--quiet', check=False).returncode:
                git(self.path, '-c', 'commit.gpgsign=false', 'commit', '--quiet', '--no-verify', '-m', 'centaur: ' + str(title)[:120])
            self.commit = text(git(self.path, 'rev-parse', 'HEAD'))
        finally:
            git(self.source, 'worktree', 'remove', '--force', str(self.path), check=False)
            shutil.rmtree(self.path, ignore_errors=True)
            git(self.source, 'worktree', 'prune', check=False)
        if self.commit == self.base:
            git(self.source, 'branch', '-D', self.branch, check=False)
            return {'isolation': 'branch', 'branch': None, 'integration': 'nothing',
                    'integration_note': 'O executor não alterou arquivos do repositório; não há o que integrar.'}
        stat = text(git(self.source, 'diff', '--stat', self.base, self.commit))
        return {'isolation': 'branch', 'branch': self.branch, 'base': self.base, 'commit': self.commit,
                'integration': 'pending', 'diffstat': stat[:DIFFSTAT_LIMIT],
                'integration_note': (f'O trabalho está só na branch {self.branch}; nada entrou na sua cópia de trabalho. '
                                     f'Revise o diff {self.base[:12]}..{self.branch} (delegate_task mode=explore com diff, '
                                     'ou git diff) e, se estiver certo, integre com merge_agent_work; '
                                     'action=discard descarta.')}


def merge(target, base, commit, before_change=None):
    """Integra base..commit na árvore de target por merge de três vias com o estado atual; sem commit.

    Devolve os arquivos alterados. Conflito ou árvore mudando no meio deixam tudo como estava.
    """
    current = snapshot(target)
    merged = git(target, 'merge-tree', '--write-tree', '--name-only', '--merge-base=' + base, current, commit, check=False)
    lines = text(merged).split('\n')
    if merged.returncode == 1:
        files = lines[1:lines.index('')] if '' in lines else lines[1:]  # Nomes; depois da linha vazia vêm as mensagens.
        raise MergeConflict('conflito em ' + (', '.join(dict.fromkeys(files)) or 'arquivos alterados dos dois lados'))
    if merged.returncode:
        raise RuntimeError('git merge-tree não está disponível nesta versão do Git (requer 2.40 ou mais recente): '
                           + ' '.join(merged.stderr.decode('utf-8', 'replace').split())[:200])
    tree = lines[0]
    changed = [name for name in text(git(target, 'diff', '--name-only', '-z', current, tree)).split('\0') if name]
    if not changed:
        return []
    patch = git(target, 'diff', '--binary', '--full-index', current, tree).stdout
    for name in changed:
        if before_change:
            before_change(Path(target) / name)
    applied = git(target, 'apply', '--whitespace=nowarn', '-', data=patch, check=False)
    if applied.returncode:
        raise MergeConflict('a cópia de trabalho mudou durante a integração; tente de novo')
    return changed


def discard(source, branch):
    git(source, 'branch', '-D', branch, check=False)


class IsolatedTools(ProjectTools):
    """Ferramentas de um executor na sua cópia; num projeto que não versiona .centaur, esses caminhos são os do projeto."""

    def __init__(self, isolation, *arguments, **options):
        super().__init__(isolation.path, *arguments, project=isolation.project, **options)
        self.state = ProjectTools(isolation.project, *arguments, **options) if isolation.shared_state else None

    def _execute(self, name, arguments):
        target = arguments.get('path') if isinstance(arguments, dict) else None
        if self.state and name in STATE_TOOLS and isinstance(target, str) and Path(target).parts[:1] == ('.centaur',):
            self.state.owned, self.state.executor, self.state.cancel_event = self.owned, self.executor, self.cancel_event
            return self.state._execute(name, arguments)
        return super()._execute(name, arguments)
