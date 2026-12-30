#!/usr/bin/env bash
# Publica a versão de centaur_cli/__init__.py como release do GitHub: testa, empacota, confere e envia.
# Uso: scripts/release.sh            publica, a partir da main igual à origin/main
#      scripts/release.sh --dry-run  faz tudo menos publicar, em qualquer branch
set -euo pipefail
cd "$(dirname "$0")/.."
fail() { echo "release: $*" >&2; exit 1; }
dry=; [ "${1:-}" = --dry-run ] && dry=1

git diff --quiet HEAD || fail 'há alterações sem commit.'
commit=$(git rev-parse HEAD)
version=$(python3 -c 'from centaur_cli import __version__; print(__version__)')
tag="cli-v$version"
git fetch -q origin main
if [ -z "$dry" ]; then
    [ "$commit" = "$(git rev-parse origin/main)" ] || fail 'o commit atual não é o da origin/main.'
fi
[ -z "$(git ls-remote --tags origin "refs/tags/$tag")" ] || fail "$tag já existe; aumente a versão."
grep -q "^## $version " CHANGELOG.md || fail "CHANGELOG.md não tem a seção $version."

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
echo "Testes ($version)…"
# Um processo por arquivo, até seis de cada vez; a saída aparece só para o que falhar.
export work PYTHONDONTWRITEBYTECODE=1
ls tests/test_*.py | xargs -P6 -I{} sh -c 'name=$(basename "$1")
    python3 -m unittest discover -s tests -p "$name" > "$work/$name.log" 2>&1 || { cat "$work/$name.log"; exit 1; }' _ {} \
    || fail 'testes falharam.'

echo 'Pacotes…'
# A partir do commit, não da pasta: arquivos locais não entram no pacote.
mkdir "$work/source"
git archive "$commit" | tar -x -C "$work/source"
python3 -m venv "$work/venv"
"$work/venv/bin/pip" install -q build==1.3.0 twine==6.2.0 setuptools==80.9.0 wheel==0.45.1
cd "$work/source"
SOURCE_DATE_EPOCH=$(git -C "$OLDPWD" show -s --format=%ct "$commit"); export SOURCE_DATE_EPOCH
"$work/venv/bin/python" -m build --no-isolation > "$work/build.log" 2>&1 || { cat "$work/build.log"; fail 'build falhou.'; }
"$work/venv/bin/python" -m twine check --strict dist/*
"$work/venv/bin/python" scripts/check_dist.py dist
sha256sum dist/* > SHA256SUMS 2>/dev/null || shasum -a 256 dist/* > SHA256SUMS
cat SHA256SUMS
[ -z "$dry" ] || { echo "Ensaio concluído; $tag não foi publicada."; exit 0; }

awk -v head="## $version " 'index($0, head) == 1 { on = 1; next } /^## / { on = 0 } on' CHANGELOG.md > "$work/notes.md"
printf '\nInstalar ou atualizar: curl -fsSL https://raw.githubusercontent.com/Dalistor/Centaur-Driven/main/install.sh | sh\n' >> "$work/notes.md"
gh release create "$tag" dist/* SHA256SUMS --repo Dalistor/Centaur-Driven --target "$commit" --title "Centaur CLI $version" --notes-file "$work/notes.md"
