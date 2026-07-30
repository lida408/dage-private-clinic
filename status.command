#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"
install_dir="$HOME/Library/Application Support/HuaweiScaleAgent"
echo "后台服务："
launchctl print "gui/$UID/com.loopengine.huawei-scale-agent" 2>/dev/null |
  sed -n '1,45p' || echo "未安装"
echo
echo "菜单栏组件："
launchctl print "gui/$UID/com.loopengine.huawei-scale-status" 2>/dev/null |
  sed -n '1,35p' || echo "未安装"
echo
echo "本地记录："
if [[ -f "$install_dir/scale_agent.py" ]]; then
  /usr/bin/python3 "$install_dir/scale_agent.py" --summary
else
  /usr/bin/python3 ./scale_agent.py --summary
fi
