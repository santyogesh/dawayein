#!/usr/bin/env bash
# Build a release APK on your own machine (no Expo account needed).
# Needs: Node 20+, JDK 17, Android SDK (ANDROID_HOME set; platform 35 + build-tools 35).
#   bash scripts/build-local-apk.sh                       # uses API from app.json (https://dawayein.vercel.app)
#   EXPO_PUBLIC_API_BASE=http://192.168.1.10:8000 bash scripts/build-local-apk.sh   # point at your LAN backend
set -euo pipefail
cd "$(dirname "$0")/.."
: "${ANDROID_HOME:?Set ANDROID_HOME to your Android SDK path}"
command -v java >/dev/null || { echo "JDK 17 is required"; exit 1; }

npm ci
npx expo prebuild --platform android --clean

# Release signing: create once with
#   keytool -genkeypair -v -storetype PKCS12 -keystore dawayein-release.keystore -alias dawayein -keyalg RSA -keysize 2048 -validity 10000
# then export DAWAYEIN_KEYSTORE / DAWAYEIN_KEYSTORE_PASSWORD / DAWAYEIN_KEY_PASSWORD.
if [[ -n "${DAWAYEIN_KEYSTORE:-}" ]]; then
  cp "$DAWAYEIN_KEYSTORE" android/app/dawayein-release.keystore
  cat >> android/gradle.properties <<PROPS
DAWAYEIN_UPLOAD_STORE_FILE=dawayein-release.keystore
DAWAYEIN_UPLOAD_KEY_ALIAS=${DAWAYEIN_KEY_ALIAS:-dawayein}
DAWAYEIN_UPLOAD_STORE_PASSWORD=${DAWAYEIN_KEYSTORE_PASSWORD}
DAWAYEIN_UPLOAD_KEY_PASSWORD=${DAWAYEIN_KEY_PASSWORD}
PROPS
  python3 - <<'PY'
import re
p = "android/app/build.gradle"
s = open(p).read()
s = s.replace("signingConfigs {", """signingConfigs {
        release {
            storeFile file(DAWAYEIN_UPLOAD_STORE_FILE)
            storePassword DAWAYEIN_UPLOAD_STORE_PASSWORD
            keyAlias DAWAYEIN_UPLOAD_KEY_ALIAS
            keyPassword DAWAYEIN_UPLOAD_KEY_PASSWORD
        }""", 1)
s = re.sub(r"(buildTypes \{.*?release \{.*?)signingConfig signingConfigs.debug", r"\1signingConfig signingConfigs.release", s, flags=re.S)
open(p, "w").write(s)
PY
else
  echo "WARNING: DAWAYEIN_KEYSTORE not set - APK will be signed with the debug key (fine for testing, not for Play)."
fi

(cd android && ./gradlew assembleRelease)
mkdir -p dist
cp android/app/build/outputs/apk/release/app-release.apk dist/dawayein-$(node -p "require('./app.json').expo.version").apk
echo "APK: $(ls dist/*.apk)"
echo "Install on a phone with USB debugging: adb install -r dist/*.apk"
