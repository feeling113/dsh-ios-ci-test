# DSH Vision (Swift / ARKit / Vision)

Native iOS Swift app for live camera AI demos:

- **Back camera**: Vision face landmarks (eyes / eyebrows / nose / mouth + computed forehead) + object classification (Chinese labels).
- **Front camera (TrueDepth)**: ARKit face tracking — 3D face mesh wireframe (1220 vertices / ~3500 edges) + blendShapes expression readout in Chinese.
- Top bar: live processed FPS, camera switch button, 3D mesh preview toggle (front AR only).
- Nothing detected → clean camera view, no overlays.

## Build (GitHub Actions)

Push to `main`. Workflow `ios-ci` installs XcodeGen, generates `DSHVision.xcodeproj`, builds unsigned IPA on macOS runner and uploads artifact `dshvision-unsigned-ipa`.

## Build locally on a Mac

```bash
brew install xcodegen
xcodegen generate

xcodebuild -project DSHVision.xcodeproj -scheme DSHVision \
  -configuration Release -sdk iphoneos \
  -destination "generic/platform=iOS" \
  -derivedDataPath build/dd \
  CODE_SIGNING_ALLOWED=NO CODE_SIGNING_REQUIRED=NO CODE_SIGN_IDENTITY="" build

APP="$(find build/dd/Build/Products/Release-iphoneos -maxdepth 1 -name '*.app' -print -quit)"
rm -rf Payload dshvision-unsigned.ipa
mkdir Payload && cp -R "$APP" Payload/
zip -qr dshvision-unsigned.ipa Payload
```

## Install

Drag `dshvision-unsigned.ipa` into Sideloadly, sign with free Apple ID, install over USB.
