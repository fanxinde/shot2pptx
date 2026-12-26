#!/usr/bin/env bash
# Install the shot2pptx skill into an agent's user-level skills directory.
#
#   ./install.sh                       # ~/.trae-cn/skills/shot2pptx
#   ./install.sh -p trae               # ~/.trae/skills/shot2pptx    (Trae, international)
#   ./install.sh -p claude             # ~/.claude/skills/shot2pptx  (Claude Code)
#   ./install.sh -d /opt/skills/shot2pptx -f
#
# The destination folder must be named shot2pptx: SKILL.md declares that name.
set -euo pipefail

product='trae-cn'
dest=''
force=0

usage() {
    sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
    exit "${1:-0}"
}

while getopts ':p:d:fh' opt; do
    case "$opt" in
        p) product="$OPTARG" ;;
        d) dest="$OPTARG" ;;
        f) force=1 ;;
        h) usage 0 ;;
        *) usage 1 ;;
    esac
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
src="$here/skill"
[ -f "$src/SKILL.md" ] || { echo "skill/SKILL.md not found in '$here'" >&2; exit 1; }

if [ -z "$dest" ]; then
    case "$product" in
        trae-cn) dest="$HOME/.trae-cn/skills/shot2pptx" ;;
        trae)    dest="$HOME/.trae/skills/shot2pptx" ;;
        claude)  dest="$HOME/.claude/skills/shot2pptx" ;;
        *) echo "unknown product '$product' (use trae-cn, trae or claude)" >&2; exit 1 ;;
    esac
fi

if [ -e "$dest" ] && [ -n "$(ls -A "$dest" 2>/dev/null)" ]; then
    if [ "$force" -ne 1 ]; then
        echo "'$dest' already exists and is not empty. Use -f to replace it, or -d to install elsewhere." >&2
        exit 1
    fi
    rm -rf "$dest"
fi

mkdir -p "$(dirname "$dest")"
cp -R "$src" "$dest"
find "$dest" -type d -name __pycache__ -prune -exec rm -rf {} +

echo "Installed shot2pptx -> $dest  ($(find "$dest" -type f | wc -l | tr -d ' ') files)"
echo
echo "Next: install the Python dependencies once"
echo "  pip install -r \"$dest/requirements.txt\""
echo
echo "Then ask your agent for a task such as:"
echo '  "rebuild this slide screenshot as an editable pptx"'
