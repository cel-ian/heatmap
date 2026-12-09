#!/bin/bash
# First-time setup on a Mac: double-click this file.
# Finds Python 3.10 or newer (offers to install it, free), then opens the setup page in your browser.
cd "$(dirname "$0")" || exit 1

ok() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }

find_python() {
  PY=""
  # python.org and Homebrew first. /usr/bin/python3 is Apple's: without the developer tools it pops up
  # an install window, and with them it is often too old, so it is only tried when those tools exist.
  for p in /Library/Frameworks/Python.framework/Versions/3.*/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if [ -x "$p" ] && ok "$p"; then PY="$p"; return; fi
  done
  p="$(command -v python3)"
  if [ -n "$p" ] && [ "$p" != /usr/bin/python3 ] && ok "$p"; then PY="$p"; return; fi
  if xcode-select -p >/dev/null 2>&1 && ok /usr/bin/python3; then PY=/usr/bin/python3; fi
}

# python.org's Python needs its certificates installed once, or it can't talk to Strava securely
fix_certificates() {
  case "$PY" in /Library/Frameworks/*) ;; *) return ;; esac
  "$PY" -c 'import os, ssl, sys; sys.exit(not os.path.exists(ssl.get_default_verify_paths().openssl_cafile or ""))' 2>/dev/null && return
  ver="$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
  script="/Applications/Python $ver/Install Certificates.command"
  if [ -x "$script" ]; then echo "Setting up Python's security certificates (once)..."; "$script" >/dev/null 2>&1; fi
}

find_python
if [ -z "$PY" ]; then
  echo
  echo "Heatmap needs Python, a free program, and it is not on this Mac yet."
  echo
  read -r -p "Install Python now (free, about 2 minutes)? [y/n] " answer
  case "$answer" in
    [yY]*) ;;
    *) echo; echo "No problem. Install Python from https://www.python.org/downloads/ when you like,"
       echo "then double-click this file again."; read -r -n 1 -p "Press any key to close."; exit 1 ;;
  esac
  echo
  echo "Your browser opens python.org. There:"
  echo "  1. Click the yellow \"Download Python\" button."
  echo "  2. Open the downloaded file (in Downloads) and click Continue, Agree, then Install."
  echo "  3. Type your Mac password if asked. When it says \"The installation was successful\", come back here."
  open "https://www.python.org/downloads/macos/"
  while [ -z "$PY" ]; do
    echo
    read -r -p "Press Enter when the installer is finished. " _
    find_python
    [ -z "$PY" ] && echo "Python is not found yet. Finish the installer, then press Enter here again."
  done
  echo
  echo "Python is installed. Continuing..."
  echo
fi

fix_certificates
"$PY" heatmap.py setup || echo "The setup stopped with an error: see the message above."
echo
read -r -n 1 -p "Press any key to close this window."
