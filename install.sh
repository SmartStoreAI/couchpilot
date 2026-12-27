#!/bin/sh
# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
# Sets up CouchPilot on this Mac: fetches what is missing (after asking once), builds the app, starts it.
# Free from couchpilot.smartfront.ai. Not open source. Nobody else may sell or republish it.
# Safe to run again, for an update or a repair.   sh install.sh [--yes]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
. "$here/packaging/names.sh"
cd /  # the folder this was started from may be the one that gets replaced
PATH="$HOME/.local/bin:$search:$PATH"; export PATH
unset UV_PYTHON UV_OFFLINE UV_PROJECT_ENVIRONMENT VIRTUAL_ENV PYTHONPATH PYTHONHOME  # somebody's own Python work
me=$(id -u)
# The window may have been closed. In a shell of its own, or what could not be printed turns up in the next $(...).
say() { (printf '%s\n' "$*") 2>/dev/null || true; }
tmp=$(mktemp -d)
# The new version is made beside the old one and takes its place at the very end, so until then nothing has changed.
# If that last step goes wrong, what was there comes back.
new_place=; built=; old_place=; old_app=; stopped=
put_back() {
  rm -rf "${new_place:-$tmp/none}" "${built:-$tmp/none}"
  if [ -n "$old_place" ] && [ -e "$old_place" ]; then rm -rf "$place"; mv "$old_place" "$place" || true; fi
  if [ -n "$old_app" ] && [ -e "$old_app" ]; then rm -rf "$app"; mv "$old_app" "$app" || true; fi
  if [ -n "$stopped" ] && [ -f "$agent" ]; then launchctl bootstrap "gui/$me" "$agent" 2>/dev/null || true; say "Your previous version was restored."; fi
}
how=asking  # then: working, installed
locked=
leave() {
  code=$?; rm -rf "$tmp"; [ -z "$locked" ] || rm -rf "$lock"
  [ "$code" = 0 ] || case $how in
    asking) ;;
    working) put_back; say "Installation failed. You can run it again.";;
    installed) say "$name is installed. If it does not open, open it in Applications.";;
  esac
}
trap leave EXIT
trap '[ $how != asking ] || say "Canceled. Nothing was installed."; exit 1' HUP INT TERM
quote() { printf "'%s'" "$(printf %s "$1" | sed "s/'/'\\\\''/g")"; }
fetch() { curl -fL --proto '=https' --retry 3 --connect-timeout 20 --speed-limit 1000 --speed-time 30 -m 1800 -# -o "$2" "$1"; }

# Pinned, with the checksums it must have: Martin Riedl's builds, signed by him and notarized by Apple.
FFMPEG=https://ffmpeg.martin-riedl.de/download/macos
case "$(uname -m)" in
  arm64) build=arm64/1795207104_9.1
    ffmpeg_sum=1f66e9a690a7f1c9e60b012379f8869c11818d1797f45b21dbb2f2564ba61ae1
    ffprobe_sum=6ef2df5f575042923a28537ab37adf936f28bf3e7b85de23a1447ed447ec1dbd;;
  *) build=amd64/1795212433_9.1
    ffmpeg_sum=35b3d82cccc2c1d644d49d15f5e57eb913a08ef68f798042c90eecec62c51f1e
    ffprobe_sum=41ca7b7cba7992e33f1da3f1bf54db8ec103a4d387b1bfac3162062e8b1074ad;;
esac
UV=https://astral.sh/uv/0.14.0/install.sh    # it checks its own download, with sha256sum

# ---- what is missing, said at once, with one question for all of it ----
if [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 13 ]; then say "CouchPilot needs macOS 13 or later."; exit 1; fi
if [ ! -f "$here/bin/couchpilot" ] && ! xcode-select -p >/dev/null 2>&1; then say "Apple's command line tools are required. Run xcode-select --install, or use CouchPilot.zip."; exit 1; fi
want=; list=
if [ -e "$app" ] && [ "$(bundle_id "$app")" != "$id" ]; then say "$app belongs to a different app. Move it, then try again."; exit 1; fi
# One that is there but too old, or does not start, is as good as none.
uv run --help 2>/dev/null | grep -q -- '--script' || { want="$want uv"; list="$list
  - uv, from astral.sh (25 MB)"; }
for at in "$place/tools" "$here/tools"; do [ ! -x "$at/ffprobe" ] || PATH="$at:$PATH"; done
{ ffmpeg -version && ffprobe -version; } >/dev/null 2>&1 || { want="$want ffmpeg"; list="$list
  - ffmpeg, from ffmpeg.martin-riedl.de (60 MB)"; }
fresh=; [ -e "$app" ] || fresh=yes
short() { case "$1" in "$HOME"/*) printf %s "~/${1#"$HOME"/}";; *) printf %s "$1";; esac; }
if [ -n "$fresh$want" ]; then
  [ -z "$fresh" ] || say "This installs:
  - App: $app (opens at login)
  - Files: $(short "$place")
  - Settings: $(short "$state")
  - Command: $(short "$link")
"
  [ -z "$want" ] || say "Free tools to download:$list
"
  [ -z "$fresh" ] || say "No admin password needed.
Uninstall: sh $(short "$place")/uninstall.sh --everything
"
  if [ "${1:-}" != --yes ]; then
    [ -t 0 ] || { say "Run this in Terminal, or add --yes."; exit 1; }
    while read -r -t 1 answer 2>/dev/null; do :; done  # keys pressed before the question was there
    printf 'Continue? [Y/n] '; read -r answer || answer=no
    case "$answer" in ''|[yY]*) ;; *) say "Canceled. Nothing was installed."; exit 1;; esac
  fi
fi

# One at a time: two would take each other's half-made app away.
if ! mkdir "$lock" 2>/dev/null; then
  if installing; then say "$name is already being installed. Wait for it to finish."; exit 1; fi
  mkdir -p "$lock"
fi
echo $$ > "$lock/pid"; locked=yes; how=working

# ---- a downloaded copy moves to its own place; a developer's checkout stays where it is ----
there=$here  # where it will be
if [ ! -e "$here/.git" ] && [ "$here" != "$place" ]; then
  there=$place
  if [ -e "$place" ] && [ ! -f "$place/.couchpilot" ]; then say "Your home folder already has a different item named CouchPilot. Rename it, then try again."; exit 1; fi
  new_place=$(mktemp -d "$place.XXXXXX"); chmod 755 "$new_place"
  # Without the marks macOS puts on downloaded files: you have just chosen to run this.
  (cd "$here" && COPYFILE_DISABLE=1 tar --no-xattrs --exclude ./tools -cf - .) | tar -xf - -C "$new_place"
  for kept in tools extension/config.local.js; do [ ! -e "$place/$kept" ] || cp -Rp "$place/$kept" "$new_place/$kept"; done
  here=$new_place
fi
[ -e "$here/.git" ] || : > "$here/.couchpilot"

for one in $want; do case $one in
  uv) say "Downloading uv"
    fetch "$UV" "$tmp/uv.sh"
    command -v sha256sum >/dev/null || { mkdir -p "$tmp/bin"; printf '#!/bin/sh\nexec /usr/bin/shasum -a 256 "$@"\n' > "$tmp/bin/sha256sum"; chmod +x "$tmp/bin/sha256sum"; PATH="$PATH:$tmp/bin"; }
    UV_NO_MODIFY_PATH=1 UV_INSTALL_DIR="$HOME/.local/bin" sh "$tmp/uv.sh" >"$tmp/said" 2>&1 || { cat "$tmp/said"; exit 1; };;
  ffmpeg) say "Downloading ffmpeg"; mkdir -p "$here/tools"
    for part in ffmpeg ffprobe; do
      fetch "$FFMPEG/$build/$part.zip" "$tmp/$part.zip"
      eval "sum=\$${part}_sum"
      [ "$(shasum -a 256 "$tmp/$part.zip" | cut -d' ' -f1)" = "$sum" ] || { say "Checksum mismatch: $part. Installation stopped."; exit 1; }
      unzip -qo "$tmp/$part.zip" "$part" -d "$here/tools"
    done; PATH="$here/tools:$PATH";;
esac; done

say "Installing dependencies (1 to 2 minutes the first time)"
"$here/tv.py" --version >/dev/null

# ---- the TV, when there is no doubt which; otherwise the app asks ----
mkdir -p "$state"
if [ -z "${TV_NAME:-}" ] && ! plutil -extract tv_name raw -o - "$state/config.json" >/dev/null 2>&1; then
  say "Looking for your TV"
  found=$("$here/tv.py" devices 2>/dev/null || true)
  if [ "$(printf '%s' "$found" | grep -c "$(printf '\t')" || true)" = 1 ]; then
    tv=$(printf '%s\n' "$found" | cut -f1); "$here/tv.py" choose -- "$tv" >/dev/null && say "Found $tv"
  fi
fi

# The port: the one given now, the one it had, or the first that is free.
listening() { /usr/sbin/lsof -nP -tiTCP:"$1" -sTCP:LISTEN 2>/dev/null | head -1; }
# Taken by anybody, also in another account, except by the copy that is about to be replaced.
taken() {
  /usr/bin/nc -z -G 1 127.0.0.1 "$1" >/dev/null 2>&1 || return 1
  at=$(listening "$1"); [ -z "$at" ] || case "$(ps -p "$at" -o command= 2>/dev/null)" in *"$place/tv.py"*|*"$there/tv.py"*) return 1;; esac
}
run_before="$app/Contents/Resources/run"
port=${TV_PORT:-$(sed -n "s/^export TV_PORT='\([0-9]*\)'$/\1/p" "$run_before" 2>/dev/null || true)}
if [ -z "$port" ]; then
  port=8766
  if [ ! -e "$app" ]; then for port in 8766 $(seq 8770 8789); do ! taken "$port" || continue; break; done; fi  # 8767 is Away From Home
fi

# ---- the app ----
say "Installing $name in $apps"
mkdir -p "$apps" "$(dirname "$agent")" "$(dirname "$log")" "$(dirname "$link")"
rm -rf "$apps/.$name."*.new.app  # from a time it was interrupted
built="$apps/.$name.$$.new.app"
mkdir -p "$built/Contents/MacOS" "$built/Contents/Resources"
if [ -f "$here/bin/couchpilot" ]; then cat "$here/bin/couchpilot" > "$built/Contents/MacOS/couchpilot"; chmod +x "$built/Contents/MacOS/couchpilot"
else cc -fobjc-arc -O1 -framework Cocoa -framework Carbon -framework WebKit -framework QuartzCore -o "$built/Contents/MacOS/couchpilot" "$here/mac/app.m"; fi
sips -s format icns "$here/web/icon.png" --out "$built/Contents/Resources/icon.icns" >/dev/null 2>&1 || true

path="$HOME/.local/bin${search:+:$search}:/usr/bin:/bin:/usr/sbin:/sbin"
for tool in uv ffmpeg claude codex agy adb; do
  at=$(command -v "$tool" || true); [ -n "$at" ] && [ "$(dirname "$at")" != "$here/tools" ] && [ "$(dirname "$at")" != "$there/tools" ] || continue
  case ":$path:" in *":$(dirname "$at"):"*) ;; *) path="$(dirname "$at"):$path";; esac
done
{
  echo '#!/bin/sh'
  echo "# How the app starts tv. Written by install.sh."
  echo "export HOME=$(quote "$HOME") PATH=$(quote "$there/tools:$path")"
  echo "unset UV_PYTHON UV_OFFLINE VIRTUAL_ENV PYTHONPATH PYTHONHOME"
  echo "export COUCH_APP=$(quote "$program")"
  # Settings given now stay in force, also after an update: TV_DIRS=~/Films sh install.sh
  for v in TV_NAME TV_DIRS TV_STATE_DIR TV_FAKE; do
    eval "value=\${$v:-}"
    if [ -n "$value" ]; then echo "export $v=$(quote "$value")"; else grep "^export $v=" "$run_before" 2>/dev/null || true; fi
  done
  [ "$port" = 8766 ] || echo "export TV_PORT='$port'"
  echo "[ \"\$1\" != __remote ] || exec $(quote "$there/tv.py") __remote >/dev/null 2>>$(quote "$log")"
  echo "exec $(quote "$there/tv.py") \"\$@\""
} > "$built/Contents/Resources/run"

cat > "$built/Contents/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>$id</string>
  <key>CFBundleName</key><string>$name</string>
  <key>CFBundleExecutable</key><string>couchpilot</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>NSHumanReadableCopyright</key><string>CouchPilot by Kanata Juichiro | SmartFront AI</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>LSUIElement</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/><key>NSAllowsArbitraryLoadsInWebContent</key><true/></dict>
  <key>NSLocalNetworkUsageDescription</key><string>Finds your TV and plays videos on it.</string>
  <key>NSAppleEventsUsageDescription</key><string>So that a shortcut can send the file, photos or pages in front of you to the TV.</string>
  <key>CFBundleDocumentTypes</key><array><dict>
    <key>CFBundleTypeName</key><string>Video</string>
    <key>CFBundleTypeRole</key><string>Viewer</string>
    <key>LSHandlerRank</key><string>Alternate</string>
    <key>LSItemContentTypes</key><array><string>public.movie</string><string>public.mpeg-2-transport-stream</string><string>org.matroska.mkv</string></array>
  </dict></array>
</dict></plist>
P
codesign --force --sign - "$built" 2>"$tmp/said" || { cat "$tmp/said"; exit 1; }

next="$tmp/agent.plist"
plutil -create xml1 "$next"
plutil -insert Label -string "$id" "$next"
plutil -insert ProgramArguments -array "$next"
for word in /usr/bin/open -g -W -a "$app" --args --quietly; do plutil -insert ProgramArguments -string "$word" -append "$next"; done
plutil -insert RunAtLoad -bool true "$next"
plutil -insert KeepAlive -bool true "$next"
plutil -insert ThrottleInterval -integer 15 "$next"

# ---- take the place of an older copy: a few seconds that nothing may interrupt ----
# Nothing is printed here: a closed window would end it halfway.
moved=; skipped=
trap '' HUP INT TERM
stopped=yes; stop_agent "$id"
stop_program "$program"
for old in "$login"/Library/LaunchAgents/*.plist; do  # its first name was TV Remote
  [ -f "$old" ] && grep -q '/TV Remote.app</string>' "$old" || continue
  stop_agent "$(plutil -extract Label raw -o - "$old")"
  stop_program "$apps/TV Remote.app/Contents/MacOS/tv-remote"
  rm -f "$old"
  case "$(bundle_id "$apps/TV Remote.app")" in *.tv-remote) rm -rf "$apps/TV Remote.app";; esac
  if osadecompile "$apps/Cast to TV.app" 2>/dev/null | grep -q 'tv play'; then rm -rf "$apps/Cast to TV.app"; fi
  moved="Updated. Your settings were kept."
done
if [ -n "$new_place" ]; then
  if [ -e "$place" ]; then old_place=$(mktemp -u "$place.XXXXXX"); mv "$place" "$old_place"; fi
  mv "$new_place" "$place"; new_place=; here=$place
  moved="Installed in $(short "$here")."
fi
if [ -e "$app" ]; then old_app="$apps/.$name.$$.old.app"; mv "$app" "$old_app"; fi
mv "$built" "$app"; built=
if [ ! -e "$link" ] && [ ! -L "$link" ] || case "$(readlink "$link" 2>/dev/null)" in */tv.py) true;; *) false;; esac; then ln -sf "$here/tv.py" "$link"
else skipped="Skipped $(short "$link"): used by another program. CouchPilot works without it."; fi
mv -f "$next" "$agent"
# From here on the new one is the one there is.
set -- "${old_place:-$tmp/none}" "${old_app:-$tmp/none}"; old_place=; old_app=; stopped=; how=installed
# ---- start now, and at every login ----
for try in 1 2 3 4 5; do launchctl bootstrap "gui/$me" "$agent" 2>/dev/null && break; sleep 1; done
rm -rf "$@" || true
trap 'exit 1' HUP INT TERM
[ -z "$moved" ] || say "$moved"
[ -z "$skipped" ] || say "$skipped"
say "Starting $name. If macOS asks for local network access, choose Allow."
case "$here$HOME$(command -v uv)" in *"/Volumes/"*) say "If macOS asks for access to a removable volume, choose Allow. CouchPilot can't start without it.";; esac
# It is up when the program answering on the port was started by this very app, not by something else.
ours() {
  at=$(listening "$port")
  while [ "${at:-0}" -gt 1 ]; do
    case "$(spelt "$(ps -p "$at" -o comm= 2>/dev/null)")" in "$(spelt "$program")"|"$(real "$program")") return 0;; esac
    at=$(ps -p "$at" -o ppid= 2>/dev/null | tr -d ' ')
  done
  return 1
}
until=$(($(date +%s) + ${COUCHPILOT_WAIT:-90}))  # a first start on a busy Mac can take a while
while ! ours; do
  [ "$(date +%s)" -lt "$until" ] || {
    if [ -n "$(listening "$port")" ]; then say "$name is installed, but another program uses its port ($port). To use a different one: curl -fsSL https://couchpilot.smartfront.ai/install | TV_PORT=8790 sh"
    else say "$name has not started. If macOS shows a permission request, choose Allow, then open $name in Applications. Log: $log"; fi
    trap - EXIT; rm -rf "$tmp" "$lock"; exit 1; }
  sleep 1
done

say "" 
say "$name is installed. Open it to finish setup."
say "CouchPilot is free. If you paid for it, you were cheated: https://couchpilot.smartfront.ai"
[ -n "${COUCHPILOT_QUIET:-}" ] || open -a "$app"
