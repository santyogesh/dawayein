# Dawayein: Android app for pharmacy owners

Built with Expo (React Native + TypeScript). It talks to the same API as the web dashboard.

Screens:

- Login by OTP or PIN
- Dashboard
- Medicines: add, edit and remove, with barcode scan and quantity +/-
- CSV/Excel upload with preview and confirm
- Weekly publish: review, tick confirmation, publish, then history
- Pharmacy profile, with pharmacist photo from camera or gallery
- QR code (PNG, SVG, PDF poster, WhatsApp share)
- Notifications and preferences
- Devices: log out of all devices, set PIN

## Run in development

```bash
npm install
# backend running on your PC at :8000
EXPO_PUBLIC_API_BASE=http://<your-PC-LAN-IP>:8000 npx expo start
# Press "a" for an emulator. For a real phone use a development build (camera and push need native modules).
```

Demo login: mobile `9000000001`. In development the OTP is shown on screen.

## Build an installable APK

**Quickest: one command (cloud build, no Android SDK needed)**

```bash
cd android
npm install
npx eas-cli@latest login        # free Expo account, first time only
npx eas-cli@latest init         # first time only: links the project and fills extra.eas.projectId
npx eas-cli@latest build -p android --profile apk
```

When the build finishes (about 10 to 15 minutes) EAS prints a link and a QR code. Open it on the phone,
download the `.apk` and install it (allow "Install unknown apps" for your browser). The `apk` profile points
the app at the live API, `https://dawayein.vercel.app`. To use another backend, change `EXPO_PUBLIC_API_BASE`
in `eas.json`.

**Option A: cloud build script**

```bash
bash scripts/build-cloud.sh apk      # prints a download link / QR for the APK
bash scripts/build-cloud.sh aab      # Play Store bundle
bash scripts/build-cloud.sh submit   # upload to Play Console internal testing (needs play-service-account.json)
```

**Option B: build on your own machine**

Needs JDK 17 and the Android SDK with `ANDROID_HOME` set.

```bash
bash scripts/build-local-apk.sh                    # debug-signed release APK in dist/
DAWAYEIN_KEYSTORE=./dawayein-release.keystore DAWAYEIN_KEYSTORE_PASSWORD=... DAWAYEIN_KEY_PASSWORD=... \
  bash scripts/build-local-apk.sh                  # properly signed for Play
adb install -r dist/dawayein-1.0.0.apk
```

## Before publishing on Google Play

- Set `extra.apiBase` in `app.json` to your production API.
- Replace `assets/icon.png` with the final icon.
- Run `eas init` so `extra.eas.projectId` is filled in. Push notifications need it.
- The Play listing needs a privacy policy URL, and Data safety answers covering mobile number, photos and push token.
- The app bundle ID is `in.dawayein.owner`. It cannot be changed after the first upload.
