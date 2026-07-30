#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"
./build-status-app.sh

label="com.loopengine.body-scale-status"
legacy_label="com.loopengine.huawei-scale-status"
source_app="$PWD/build/达哥的私人黑诊所.app"
target_app="$HOME/Applications/达哥的私人黑诊所.app"
neutral_legacy_app="$HOME/Applications/Body Scale Status.app"
legacy_app="$HOME/Applications/Huawei Scale Status.app"
launch_agent="$HOME/Library/LaunchAgents/$label.plist"
legacy_launch_agent="$HOME/Library/LaunchAgents/$legacy_label.plist"

mkdir -p "$HOME/Applications" "$HOME/Library/LaunchAgents"
launchctl bootout "gui/$UID/$label" >/dev/null 2>&1 || true
launchctl bootout "gui/$UID/$legacy_label" >/dev/null 2>&1 || true
ditto "$source_app" "$target_app"
sed "s|__HOME__|$HOME|g" com.loopengine.body-scale-status.plist > "$launch_agent"
plutil -lint "$launch_agent"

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

rm -f "$legacy_launch_agent"
if [[ -d "$legacy_app" ]]; then
  rm -rf "$legacy_app"
fi
if [[ -d "$neutral_legacy_app" ]]; then
  rm -rf "$neutral_legacy_app"
fi

echo "菜单栏组件已安装并启动。"
echo "应用：$target_app"
