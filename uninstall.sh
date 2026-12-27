#!/bin/sh
# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
# Removes what install.sh made and fetched for CouchPilot alone. What it remembers stays unless you add --everything.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
. "$here/packaging/names.sh"
cd /
say() { printf '%s\n' "$*"; }
gone() { if [ -e "$1" ] || [ -L "$1" ]; then rm -rf "$1"; say "Removed $1"; fi; }
# Away From Home: only if that address leads to us. Anything else shared through Tailscale is not ours to touch.
stop_sharing() {
  PATH="$PATH:/usr/local/bin:/opt/homebrew/bin"
  tailscale=$(command -v tailscale || echo /Applications/Tailscale.app/Contents/MacOS/Tailscale)
  [ -x "$tailscale" ] || return 0
  shared=$("$tailscale" serve status --json </dev/null 2>/dev/null) || return 0
  ours=$(osascript -l JavaScript - "$shared" "http://127.0.0.1:${port:-8766}" <<'J' 2>/dev/null || true
function run([shared, us]) {
  const web = JSON.parse(shared).Web || {}
  const at = Object.keys(web).filter(k => k.endsWith(":8767")).flatMap(k => Object.values(web[k].Handlers || {}))
  return at.length > 0 && at.every(h => h.Proxy === us) ? "yes" : "no"
}
J
)
  [ "$ours" != yes ] || { "$tailscale" serve --https=8767 off </dev/null >/dev/null 2>&1 && say "Turned off Away From Home in Tailscale"; } || say "Could not turn off Away From Home. In Terminal: tailscale serve --https=8767 off"
}

{  # read whole before it starts, since it can remove the folder it is in
port=$(sed -n "s/^export TV_PORT='\([0-9]*\)'$/\1/p" "$app/Contents/Resources/run" 2>/dev/null || true)
[ "$(bundle_id "$app")" != "$id" ] || stop_sharing
stop_agent "$id"
stop_program "$program"
stop_keepers "$here"; stop_keepers "$place"
# Other AI agents it was added to: only an entry that leads to this very program, by that agent's own command.
PATH="$PATH:$HOME/.local/bin:$search"
door="127.0.0.1:${port:-8766}/agent/mcp"
take_out() { if "$@" </dev/null >/dev/null 2>&1; then say "Took CouchPilot out of $1"; else say "Left to do by hand: $*"; fi; }
if grep -qsF "$door" "$HOME/.claude.json"; then take_out claude mcp remove --scope user couchpilot; fi
if grep -qsF "$door" "$HOME/.codex/config.toml"; then take_out codex mcp remove couchpilot; fi
if command -v agy >/dev/null && agy mcp list </dev/null 2>/dev/null | grep -qF "$door"; then take_out agy mcp remove couchpilot; fi
gone "$agent"
# Only if it is ours: another program could have the same name.
[ "$(bundle_id "$app")" != "$id" ] || gone "$app"
case "$(readlink "$link" 2>/dev/null)" in "$here/tv.py"|"$place/tv.py") gone "$link";; esac
gone "$log"
kept="$login/Library/WebKit/$id"  # the sign-ins of its own browser
if [ "${1:-}" = --everything ]; then
  gone "$kept"
  case "$state" in */state/tv) gone "$state";; *) say "Left $state alone: it is not the usual place. Remove it yourself if you want to.";; esac
elif [ -d "$state" ]; then
  say "Kept what it remembered (your TV, sites, history, phones) in $state"
  [ ! -d "$kept" ] || say "Kept your website sign-ins in $kept"
  say "To remove that too, run this with --everything."
fi
say "Left to do by hand: remove 'CouchPilot TV' at chrome://extensions."
say "uv, and any AI you connected, are still here; other programs may use them."
gone "$here/tools"; gone "$here/extension/config.local.js"
[ ! -f "$place/.couchpilot" ] || gone "$place"
exit
}
