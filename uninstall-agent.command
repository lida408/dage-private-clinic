#!/bin/zsh
set -euo pipefail

label="com.loopengine.huawei-scale-agent"
target="$HOME/Library/LaunchAgents/$label.plist"
status_label="com.loopengine.huawei-scale-status"
status_target="$HOME/Library/LaunchAgents/$status_label.plist"

launchctl bootout "gui/$UID/$label" >/dev/null 2>&1 || true
launchctl bootout "gui/$UID/$status_label" >/dev/null 2>&1 || true
rm -f "$target"
rm -f "$status_target"
echo "已停止并移除后台采集服务。本地 SQLite 数据没有删除。"
