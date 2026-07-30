#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"

if [[ ! -x ./huawei-scale || huawei_scale_connector.m -nt ./huawei-scale ]]; then
  ./build.sh
fi

echo "正在连接华为智能体脂秤 3 Pro（纯测量模式）……"
echo "请先轻踩唤醒后马上离开；看到 ready 后，再赤脚完整上秤。"
echo
/usr/bin/python3 ./scale_agent.py --measure-once --scan-timeout 180

echo
echo "连接器已结束。按回车关闭窗口。"
read
