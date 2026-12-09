#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
APP_DIR="$PROJECT_DIR/MaidChanPet.app"
BIN_DIR="$APP_DIR/Contents/MacOS"

mkdir -p "$BIN_DIR"

cat > "$APP_DIR/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>女僕醬桌寵</string>
  <key>CFBundleDisplayName</key>
  <string>女僕醬桌寵</string>
  <key>CFBundleIdentifier</key>
  <string>local.sakurasou.maidchan.pet</string>
  <key>CFBundleVersion</key>
  <string>1.0</string>
  <key>CFBundleShortVersionString</key>
  <string>1.0</string>
  <key>CFBundleExecutable</key>
  <string>MaidChanPet</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>LSUIElement</key>
  <true/>
  <key>NSAppTransportSecurity</key>
  <dict>
    <key>NSAllowsArbitraryLoads</key>
    <true/>
  </dict>
</dict>
PLIST

echo "🔨 Compiling MaidChanPet.swift..."
swiftc -O \
  -framework Cocoa \
  -framework WebKit \
  "$SCRIPT_DIR/MaidChanPet.swift" \
  -o "$BIN_DIR/MaidChanPet"

chmod +x "$BIN_DIR/MaidChanPet"
echo "✅ Built: $APP_DIR"
