#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"
app_dir="$PWD/build/达哥的私人黑诊所.app"
contents="$app_dir/Contents"
executable="$contents/MacOS/BodyScaleStatus"

mkdir -p "$contents/MacOS" "$contents/Resources"
cp BodyScaleStatus-Info.plist "$contents/Info.plist"
cp Assets/AppIcon.icns "$contents/Resources/AppIcon.icns"

xcrun swiftc \
  -swift-version 5 \
  -O \
  -framework AppKit \
  -framework UserNotifications \
  BodyScaleStatus.swift \
  -o "$executable"

plutil -lint "$contents/Info.plist"
codesign --force --deep --sign - "$app_dir"
echo "构建完成：$app_dir"
