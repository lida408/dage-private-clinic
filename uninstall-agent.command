#!/bin/zsh
set -euo pipefail

label="com.loopengine.body-scale-agent"
target="$HOME/Library/LaunchAgents/$label.plist"
status_label="com.loopengine.body-scale-status"
status_target="$HOME/Library/LaunchAgents/$status_label.plist"
legacy_label="com.loopengine.huawei-scale-agent"
legacy_status_label="com.loopengine.huawei-scale-status"

launchctl bootout "gui/$UID/$label" >/dev/null 2>&1 || true
launchctl bootout "gui/$UID/$status_label" >/dev/null 2>&1 || true
launchctl bootout "gui/$UID/$legacy_label" >/dev/null 2>&1 || true
launchctl bootout "gui/$UID/$legacy_status_label" >/dev/null 2>&1 || true
rm -f "$target"
rm -f "$status_target"
rm -f "$HOME/Library/LaunchAgents/$legacy_label.plist"
rm -f "$HOME/Library/LaunchAgents/$legacy_status_label.plist"
echo "已停止并移除后台采集服务。本地 SQLite 数据没有删除。"
