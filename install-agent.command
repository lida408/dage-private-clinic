#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"
./build.sh
mkdir -p data "$HOME/Library/LaunchAgents"

label="com.loopengine.huawei-scale-agent"
target="$HOME/Library/LaunchAgents/$label.plist"
install_dir="$HOME/Library/Application Support/HuaweiScaleAgent"
mkdir -p "$install_dir/data"

cp huawei-scale scale_agent.py body_analytics.py configure.py \
  setup-notion-direct.command "$install_dir/"
chmod +x \
  "$install_dir/huawei-scale" \
  "$install_dir/scale_agent.py" \
  "$install_dir/body_analytics.py" \
  "$install_dir/configure.py" \
  "$install_dir/setup-notion-direct.command"
if [[ -f config.json ]]; then
  cp config.json "$install_dir/config.json"
  chmod 600 "$install_dir/config.json"
elif [[ ! -f "$install_dir/config.json" ]]; then
  echo "缺少 config.json；请先运行 setup-config.command。" >&2
  exit 2
fi
if [[ -f data/scale.sqlite3 && ! -f "$install_dir/data/scale.sqlite3" ]]; then
  cp data/scale.sqlite3 "$install_dir/data/scale.sqlite3"
fi

# The proprietary Huawei body-composition library is intentionally excluded
# from this project.  Preserve a runtime already installed by the owner, or
# copy an explicitly supplied local bodycomp directory.
if [[ -d bodycomp ]]; then
  ditto bodycomp "$install_dir/bodycomp"
elif [[ ! -d "$install_dir/bodycomp" ]]; then
  echo "提示：未安装可选华为模型运行文件；公开连接器和个人趋势仍可使用。" >&2
fi

sed "s|__HOME__|$HOME|g" com.loopengine.huawei-scale-agent.plist > "$target"
plutil -lint "$target"

launchctl bootout "gui/$UID/$label" >/dev/null 2>&1 || true
for attempt in 1 2 3 4 5; do
  if launchctl bootstrap "gui/$UID" "$target"; then
    break
  fi
  if [[ "$attempt" -eq 5 ]]; then
    echo "后台采集服务启动失败，请重新运行安装程序。" >&2
    exit 1
  fi
  # launchd may need a few seconds to retire the prior KeepAlive process.
  sleep $((attempt * 2))
done
launchctl enable "gui/$UID/$label"
launchctl kickstart -k "gui/$UID/$label"

"$install_dir/scale_agent.py" --backfill-model || true
./install-status-component.command

echo "已安装并启动：$label"
echo "运行目录：$install_dir"
echo "本地数据：$install_dir/data/scale.sqlite3"
echo "状态命令：./status.command"
echo "Notion 直连：双击 setup-notion-direct.command 完成一次性授权"
