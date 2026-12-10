#!/usr/bin/env bash
# Build with Expo Application Services (cloud). Needs a free Expo account.
#   bash scripts/build-cloud.sh apk    -> installable APK for testing
#   bash scripts/build-cloud.sh aab    -> Play Store bundle
#   bash scripts/build-cloud.sh submit -> upload latest AAB to Play internal testing
set -euo pipefail
cd "$(dirname "$0")/.."
npx --yes eas-cli@latest whoami >/dev/null 2>&1 || npx --yes eas-cli@latest login
if grep -q REPLACE_WITH_EAS_PROJECT_ID app.json; then npx --yes eas-cli@latest init --non-interactive --force; fi
case "${1:-apk}" in
  apk) npx --yes eas-cli@latest build -p android --profile preview ;;
  aab) npx --yes eas-cli@latest build -p android --profile production ;;
  submit) npx --yes eas-cli@latest submit -p android --profile production --latest ;;
  *) echo "usage: $0 apk|aab|submit"; exit 1 ;;
esac
