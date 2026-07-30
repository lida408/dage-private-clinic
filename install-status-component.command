#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"
./build-status-app.sh

label="com.loopengine.huawei-scale-status"
source_app="$PWD/build/Huawei Scale Status.app"
target_app="$HOME/Applications/Huawei Scale Status.app"
launch_agent="$HOME/Library/LaunchAgents/$label.plist"

mkdir -p "$HOME/Applications" "$HOME/Library/LaunchAgents"
ditto "$source_app" "$target_app"
sed "s|__HOME__|$HOME|g" com.loopengine.huawei-scale-status.plist > "$launch_agent"
plutil -lint "$launch_agent"

launchctl bootout "gui/$UID/$label" >/dev/null 2>&1 || true
for attempt in 1 2 3; do
  if launchctl bootstrap "gui/$UID" "$launch_agent"; then
    break
  fi
  if [[ "$attempt" -eq 3 ]]; then
    echo "菜单栏组件启动失败，请重新运行安装程序。" >&2
    exit 1
  fi
  sleep 1
done
launchctl enable "gui/$UID/$label"
launchctl kickstart -k "gui/$UID/$label"

echo "菜单栏组件已安装并启动。"
echo "应用：$target_app"
