#!/usr/bin/env bash
# Pre-push secret gate. Exits non-zero if anything sensitive is found.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
fail=0

echo "▶ 1/4 gitleaks: git history"
gitleaks git --config .gitleaks.toml --redact --no-banner . || fail=1

echo "▶ 2/4 gitleaks: working tree (tracked + untracked, respecting .gitignore)"
tmp=$(mktemp -d)
git ls-files -co --exclude-standard -z | xargs -0 -I{} sh -c 'mkdir -p "'"$tmp"'/$(dirname "{}")" && cp "{}" "'"$tmp"'/{}" 2>/dev/null' || true
gitleaks dir --config .gitleaks.toml --redact --no-banner "$tmp" || fail=1
rm -rf "$tmp"

echo "▶ 3/4 tracked sensitive filenames"
if git ls-files | grep -Ei '(^|/)\.env($|\.)|\.pem$|\.key$|\.p12$|id_rsa|credentials.*\.json$' | grep -v '\.env\.example$'; then
  echo "✖ sensitive file is tracked"; fail=1
fi

echo "▶ 4/4 pattern grep in tracked files"
if git grep -nIE 'sk-(proj-|svcacct-)?[A-Za-z0-9_-]{20,}|QSTASH_(TOKEN|CURRENT_SIGNING_KEY|NEXT_SIGNING_KEY)=[^[:space:]]+|postgres(ql)?(\+[a-z0-9]+)?://[^:[:space:]/]+:[^@[:space:]]+@' -- . ':!scripts/secret-scan.sh' ':!.gitleaks.toml' ':!plan.md' | grep -v 'rudra:rudra@'; then
  echo "✖ secret-like pattern found"; fail=1
fi

if [ "$fail" -ne 0 ]; then echo "❌ SECRET SCAN FAILED — do not push"; exit 1; fi
echo "✅ secret scan clean"
