#!/usr/bin/env bash
# Install or check the AI agent manuals kept in this folder.
#
#   ./install.sh [--check|--install] [target...]
#
# Targets: mac beelink asus-pve fedora (default: all). --check (the default)
# only shows differences; --install copies the repository version over the host
# copy, keeping a dated backup of any file it replaces (the newest 3 per file).
#
# beelink, asus-pve and fedora are reached over SSH (aliases from ~/.ssh/config),
# so run this from WSL or the Mac. The Mac has no SSH server: the `mac` target
# works only when this script runs on the Mac itself (see README.md).
#
# Exit status: 0 everything matches or was installed, 1 differences found by
# --check, 2 a host was unreachable or a step failed.
set -uo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
mode=check
targets=()
for arg in "$@"; do
  case "$arg" in
    --check) mode=check ;;
    --install) mode=install ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    mac|beelink|asus-pve|fedora) targets+=("$arg") ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done
[ ${#targets[@]} -eq 0 ] && targets=(mac beelink asus-pve fedora)

stamp="$(date +%Y%m%d-%H%M%S)"
pointer='@AGENTS.md'
rc=0
drift() { [ "$rc" -lt 1 ] && rc=1; }
fail() { echo "  FAILED: $*"; rc=2; }

# Remote host: AGENTS.md and CLAUDE.md in the login user's home directory.
remote() {
  local host="$1" src="$here/hosts/$1/AGENTS.md" ssh=(ssh -o BatchMode=yes -o ConnectTimeout=15 "$1")
  echo "== $host"
  local current
  if ! current="$("${ssh[@]}" 'cat AGENTS.md 2>/dev/null; echo "--claude--"; cat CLAUDE.md 2>/dev/null')"; then
    fail "cannot reach $host"; return
  fi
  local agents="${current%%--claude--*}" claude="${current##*--claude--}"
  agents="${agents%$'\n'}"; claude="${claude#$'\n'}"; claude="${claude%$'\n'}"

  if [ "$agents" = "$(cat "$src")" ]; then
    echo "  AGENTS.md matches"
  elif [ "$mode" = check ]; then
    echo "  AGENTS.md differs (- host, + repository):"
    diff -u <(printf '%s\n' "$agents") "$src" | tail -n +3 | sed 's/^/    /'
    drift
  else
    "${ssh[@]}" "set -e; [ -f AGENTS.md ] && cp -p AGENTS.md AGENTS.md.bak-$stamp || true; cat > AGENTS.md.new && mv AGENTS.md.new AGENTS.md; ls -1t AGENTS.md.bak-* 2>/dev/null | tail -n +4 | xargs -r rm -f --" < "$src" \
      && echo "  AGENTS.md installed (old copy: AGENTS.md.bak-$stamp)" || fail "copy AGENTS.md to $host"
  fi

  if [ "$claude" = "$pointer" ]; then
    echo "  CLAUDE.md points to AGENTS.md"
  elif [ "$mode" = check ]; then
    echo "  CLAUDE.md is not '$pointer'"; drift
  else
    "${ssh[@]}" "set -e; [ -f CLAUDE.md ] && cp -p CLAUDE.md CLAUDE.md.bak-$stamp || true; printf '%s\n' '$pointer' > CLAUDE.md; ls -1t CLAUDE.md.bak-* 2>/dev/null | tail -n +4 | xargs -r rm -f --" \
      && echo "  CLAUDE.md set to '$pointer'" || fail "write CLAUDE.md on $host"
  fi
}

# Each install keeps a dated copy of what it replaces; keep only the newest 3 per file (audit DOC-14).
keep_newest() {
  ls -1t "$1".bak-* 2>/dev/null | tail -n +4 | while IFS= read -r f; do rm -f -- "$f"; done
}

# The Mac: OPERATOR.md, the two files it points to, plus the two links that point Claude Code and Codex at it.
mac() {
  echo "== mac"
  if [ "$(uname -s)" != Darwin ]; then
    echo "  skipped: run this script on the Mac for the mac target (see README.md)"; return
  fi
  local name src dest
  # OPERATOR.md is read by every session; the other two only when a session opens them
  for name in MEDIA.md AUTOMATION.md OPERATOR.md; do
    src="$here/hosts/mac-mini-macos/$name" dest="$HOME/.config/agents/$name"
    if [ -f "$dest" ] && cmp -s "$src" "$dest"; then
      echo "  $name matches"
    elif [ "$mode" = check ]; then
      echo "  $name differs (- Mac, + repository):"
      diff -u "$dest" "$src" 2>&1 | tail -n +3 | sed 's/^/    /'; drift
    else
      mkdir -p "$(dirname "$dest")"
      if [ -L "$dest" ] || { [ -e "$dest" ] && [ ! -f "$dest" ]; }; then fail "$dest is not a plain file"; return; fi
      if [ -f "$dest" ] && ! cp -p "$dest" "$dest.bak-$stamp"; then fail "back up $name"; return; fi
      if cp "$src" "$dest"; then echo "  $name installed"; else fail "copy $name"; return; fi
      keep_newest "$dest"
    fi
  done

  local link
  for link in "$HOME/.claude/CLAUDE.md" "$HOME/.codex/AGENTS.md"; do
    if [ "$(readlink "$link" 2>/dev/null)" = "$dest" ]; then
      echo "  ${link/#$HOME/~} -> OPERATOR.md"
    elif [ "$mode" = check ]; then
      echo "  ${link/#$HOME/~} does not link to OPERATOR.md"; drift
    else
      mkdir -p "$(dirname "$link")"
      if [ -e "$link" ] || [ -L "$link" ]; then mv "$link" "$link.bak-$stamp"; fi
      keep_newest "$link"
      ln -s "$dest" "$link" && echo "  ${link/#$HOME/~} linked" || fail "link $link"
    fi
  done
}

for t in "${targets[@]}"; do
  case "$t" in
    mac) mac ;;
    *) remote "$t" ;;
  esac
done
exit $rc
