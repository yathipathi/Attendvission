#!/bin/bash
set -eu
cd "$(dirname "$0")"
xcodegen generate
if [ -z "${TEAM_ID:-}" ]; then
  xcodebuild -project AttendVision.xcodeproj -scheme AttendVision -destination 'generic/platform=iOS' CODE_SIGNING_ALLOWED=NO build
  exit 0
fi
xcodebuild -project AttendVision.xcodeproj -scheme AttendVision -destination 'generic/platform=iOS' -allowProvisioningUpdates DEVELOPMENT_TEAM="$TEAM_ID" -archivePath build/AttendVision.xcarchive archive
cat > build/export.plist <<EOF
<plist version="1.0"><dict><key>method</key><string>release-testing</string><key>teamID</key><string>$TEAM_ID</string><key>signingStyle</key><string>automatic</string></dict></plist>
EOF
xcodebuild -exportArchive -archivePath build/AttendVision.xcarchive -exportOptionsPlist build/export.plist -exportPath build/export -allowProvisioningUpdates
