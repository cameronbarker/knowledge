#!/usr/bin/env bash
# Run from a normal Debian/Ubuntu root terminal. No service or vault setup.
set -eo pipefail
umask 022

die() { printf 'Setup stopped: %s\n' "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || die "Run this script as root."
[[ $HOME == /root ]] || die "Expected root's HOME to be /root."
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
[[ -f "$project/tests/test_qmd.py" ]] || die "Keep setup-qmd.sh in the Knowledge project root."
command -v apt-get >/dev/null || die "This installer expects Debian or Ubuntu."
cd /root

printf 'Checking DNS and prerequisites...\n'
for host in registry.npmjs.org nodejs.org; do
    getent hosts "$host" >/dev/null || die "Cannot resolve $host. Check DNS or run outside the sandbox."
done
missing=()
for package in ca-certificates curl git build-essential python3 python3-yaml; do
    if [[ $(dpkg-query -W -f='${Status}' "$package" 2>/dev/null) != "install ok installed" ]]; then
        missing+=("$package")
    fi
done
if (( ${#missing[@]} )); then
    apt-get update
    apt-get install --no-remove -y "${missing[@]}"
fi
/usr/bin/python3 -I -c 'import sys,yaml; sys.exit(0 if sys.version_info >= (3,10) and yaml.__version__.startswith("6.") else 1)' ||
    die "System Python 3.10+ and PyYAML 6 are required."
curl -fsS --connect-timeout 10 --max-time 30 -o /dev/null https://registry.npmjs.org/@tobilu%2fqmd/latest ||
    die "Could not reach QMD on the npm registry."

export NVM_DIR=/root/.nvm
if [[ ! -s "$NVM_DIR/nvm.sh" ]]; then
    [[ ! -e "$NVM_DIR" ]] || die "Existing /root/.nvm is incomplete. Inspect it before retrying."
    git clone --quiet --depth 1 --branch v0.42.0 https://github.com/nvm-sh/nvm.git "$NVM_DIR"
fi
# Avoid editing shell startup files or changing existing Node defaults.
source "$NVM_DIR/nvm.sh" --no-use
if [[ $(nvm version 24) == N/A ]]; then
    nvm install 24
fi
nvm use 24
[[ $(npm prefix -g) == "${NVM_BIN%/bin}" ]] ||
    die "Unexpected npm global prefix. Check NVM configuration."
if [[ ! -x "$NVM_BIN/qmd" ]]; then
    npm install --global --registry=https://registry.npmjs.org/ --no-fund --no-audit @tobilu/qmd
fi
hash -r
[[ $(command -v qmd) == "$NVM_BIN/qmd" ]] || die "QMD missing from the selected Node installation."
node --version
npm --version
qmd --version

printf 'Running QMD keyword refresh and MCP stdio checks with synthetic records...\n'
cd "$project"
RUN_QMD=1 /usr/bin/python3 -E -s -B -m unittest tests.test_qmd -v
printf 'QMD checks passed. To enable QMD in your current Bash or Zsh shell, run:\n'
printf '%s\n' 'export NVM_DIR=/root/.nvm' 'source "$NVM_DIR/nvm.sh" --no-use' 'nvm use 24'

cat <<'HELP'

For automatic setup in every new interactive Zsh session, run the following
once instead. Skip this if ~/.zshrc already loads NVM. This uses NVM's
default Node version. If needed, run "nvm alias default 24" after loading NVM.

echo 'export NVM_DIR="$HOME/.nvm"' >> ~/.zshrc
echo '[[ -s "$NVM_DIR/nvm.sh" ]] && source "$NVM_DIR/nvm.sh"' >> ~/.zshrc
source ~/.zshrc
qmd --version
HELP
