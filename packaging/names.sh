# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
# What install.sh makes, in one place so that uninstall.sh removes exactly that. Read by both; does nothing alone.
# Everything set through ${...:-} is there so a trial copy can live beside the real one.
name=${COUCHPILOT_NAME:-CouchPilot}
id="app.$(printf %s "$name" | tr 'A-Z ' 'a-z-')"
# The login's home is where macOS looks for login items. A shell can be given another HOME, where this program keeps its things.
login=${LOGIN_HOME:-$(dscl . -read "/Users/$(id -un)" NFSHomeDirectory 2>/dev/null | sed -n 's/^NFSHomeDirectory: *//p; s/^ \//\//p')}
login=${login:-$HOME}
apps=${COUCHPILOT_APPS:-/Applications}
[ -w "$apps" ] || apps="$login/Applications"
# Another person on this Mac has it there: theirs leads to their own files, so this account gets one of its own.
if [ -e "$apps/$name.app" ] && [ "$(/usr/bin/stat -f %u "$apps/$name.app")" != "$(id -u)" ]; then apps="$login/Applications"; fi
app="$apps/$name.app"
program="$app/Contents/MacOS/couchpilot"
agent="$login/Library/LaunchAgents/$id.plist"
log="$login/Library/Logs/$name.log"
link="$HOME/.local/bin/tv"
place="$HOME/CouchPilot"              # where a downloaded copy is put, and stays
search=${COUCHPILOT_SEARCH-/opt/homebrew/bin:/usr/local/bin}
state=${TV_STATE_DIR:-$HOME/.local/state/tv}

lock="${TMPDIR:-/tmp}/$id.lock"
# Is it being installed right now? A lock that was left behind, or whose number another program has by now, does not count.
installing() { case "$(ps -p "$(cat "$lock/pid" 2>/dev/null || echo 0)" -o command= 2>/dev/null)" in *install.sh*) return 0;; *) return 1;; esac; }

bundle_id() { plutil -extract CFBundleIdentifier raw -o - "$1/Contents/Info.plist" 2>/dev/null || true; }

# One path in one spelling: ps gives accents in pieces, and a home that is a link as the folder it leads to.
spelt() { printf %s "$1" | iconv -f UTF-8-MAC -t UTF-8 2>/dev/null || printf %s "$1"; }
real() { (cd "$(dirname "$1")" 2>/dev/null && spelt "$(pwd -P)/$(basename "$1")") || spelt "$1"; }
# Ends the program at exactly this path, and waits for it. Never matches on part of a command line.
stop_program() {
  set -- "$(spelt "$1")" "$(real "$1")"
  for try in 1 2 3 4 5 6; do
    pids=$(spelt "$(ps -axwwo pid=,comm=)" | while read -r pid at; do [ "$at" != "$1" ] && [ "$at" != "$2" ] || echo "$pid"; done)
    [ -n "$pids" ] || return 0
    kill $pids 2>/dev/null || true
    sleep 1
  done
}

# The programs that hold a video on the TV live on by themselves, and would write their place down again after us.
stop_keepers() {
  [ -d "$1" ] || return 0
  set -- "$(spelt "$(cd "$1" && pwd -P)")"
  for try in 1 2 3 4 5 6; do
    pids=$(spelt "$(ps -axwwo pid=,command=)" | while read -r pid line; do case "$line" in (*" $1/tv.py __serve") echo "$pid";; esac; done)
    [ -n "$pids" ] || return 0
    kill $pids 2>/dev/null || true
    sleep 1
  done
}

stop_agent() { launchctl bootout "gui/${me:-$(id -u)}/$1" 2>/dev/null || true; }
