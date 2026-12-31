#!/bin/bash
set -euo pipefail
: "${P12_BASE64:?Missing IOS_P12_BASE64}" "${P12_PASSWORD:?Missing IOS_P12_PASSWORD}" "${PROFILE_BASE64:?Missing IOS_PROFILE_BASE64}"
umask 077
d=$(mktemp -d)
kc="$d/sign.keychain-db"
trap 'security delete-keychain "$kc" >/dev/null 2>&1 || true; rm -rf "$d"' EXIT
pass=$(openssl rand -hex 24)
printf %s "$P12_BASE64" | base64 -D > "$d/key.p12"
printf %s "$PROFILE_BASE64" | base64 -D > "$d/profile.mobileprovision"
unset P12_BASE64 PROFILE_BASE64
security cms -D -i "$d/profile.mobileprovision" > "$d/profile.plist"
cd "$d"
python3 - <<'PY'
import plistlib,datetime
from pathlib import Path
p=plistlib.loads(Path("profile.plist").read_bytes())
e=p["Entitlements"]
bid="org.attendvision.near"
if not p.get("ProvisionedDevices") or e.get("get-task-allow") or p["ExpirationDate"]<=datetime.datetime.utcnow() or e["application-identifier"]!=p["ApplicationIdentifierPrefix"][0]+"."+bid:
    raise SystemExit("Expected current Ad Hoc profile for org.attendvision.near")
keys=["application-identifier","com.apple.developer.team-identifier"]
Path("app.plist").write_bytes(plistlib.dumps({k:e[k] for k in keys}))
PY
cd - >/dev/null
security create-keychain -p "$pass" "$kc"
security unlock-keychain -p "$pass" "$kc"
security list-keychains -d user -s "$kc"
security import "$d/key.p12" -P "$P12_PASSWORD" -k "$kc" -T /usr/bin/codesign >/dev/null
unset P12_PASSWORD
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$pass" "$kc" >/dev/null
identity=$(security find-identity -v -p codesigning "$kc" | awk '/Apple Distribution:/{print $2;exit}')
test -n "$identity"
mkdir -p "$d/Payload"
app="$d/Payload/AttendVision.app"
ditto build/Build/Products/Release-iphoneos/AttendVision.app "$app"
cp "$d/profile.mobileprovision" "$app/embedded.mobileprovision"
codesign --force --sign "$identity" --entitlements "$d/app.plist" --generate-entitlement-der "$app"
codesign --verify --strict --deep "$app"
codesign -d --extract-certificates "$d/cert" "$app"
python3 - "$d" <<'PY'
import sys,plistlib
from pathlib import Path
d=Path(sys.argv[1])
if (d/"cert0").read_bytes() not in plistlib.loads((d/"profile.plist").read_bytes())["DeveloperCertificates"]:
    raise SystemExit("Profile and certificate do not match")
PY
ditto -c -k --keepParent "$d/Payload" AttendVision.ipa
