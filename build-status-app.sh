#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"
app_dir="$PWD/build/Huawei Scale Status.app"
contents="$app_dir/Contents"
executable="$contents/MacOS/HuaweiScaleStatus"

mkdir -p "$contents/MacOS"
cp HuaweiScaleStatus-Info.plist "$contents/Info.plist"

xcrun swiftc \
  -swift-version 5 \
  -O \
  -framework AppKit \
  -framework UserNotifications \
  HuaweiScaleStatus.swift \
  -o "$executable"

plutil -lint "$contents/Info.plist"
codesign --force --deep --sign - "$app_dir"
echo "构建完成：$app_dir"
