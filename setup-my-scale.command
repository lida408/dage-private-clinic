#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"

if [[ ! -x ./huawei-scale || huawei_scale_connector.m -nt ./huawei-scale ]]; then
  ./build.sh
fi

echo "正在设置华为智能体脂秤 3 Pro……"
echo "仅在恢复出厂或需要重写用户档案后运行此脚本。"
echo "请踩亮并站上秤，保持到 local_bind_saved 和 profile_saved 出现。"
echo
/usr/bin/python3 ./scale_agent.py --setup-scale --scan-timeout 180

echo
echo "设置已结束。请下秤等待屏幕熄灭，再运行 connect-my-scale.command 完整测量。"
echo "按回车关闭窗口。"
read
