#!/bin/zsh
set -euo pipefail

service="com.loopengine.huawei-scale.notion"
install_dir="$HOME/Library/Application Support/HuaweiScaleAgent"
agent="$install_dir/scale_agent.py"
config="$install_dir/config.json"
integration_url="https://www.notion.so/profile/integrations/internal"

if [[ ! -x "$agent" ]]; then
  echo "请先双击 install-agent.command 安装体脂秤组件。"
  read -r "?按回车关闭…"
  exit 1
fi
if [[ ! -f "$config" ]]; then
  echo "缺少 $config；请先运行 setup-config.command 后重新安装。"
  read -r "?按回车关闭…"
  exit 1
fi

detail_url=$(/usr/bin/python3 -c \
  'import json,sys; print((json.load(open(sys.argv[1]))["notion"].get("detail_url") or ""))' \
  "$config")
daily_url=$(/usr/bin/python3 -c \
  'import json,sys; print((json.load(open(sys.argv[1]))["notion"].get("daily_url") or ""))' \
  "$config")
detail_id=$(/usr/bin/python3 -c \
  'import json,sys; print((json.load(open(sys.argv[1]))["notion"].get("detail_data_source_id") or ""))' \
  "$config")
daily_id=$(/usr/bin/python3 -c \
  'import json,sys; print((json.load(open(sys.argv[1]))["notion"].get("daily_data_source_id") or ""))' \
  "$config")
if [[ -z "$detail_id" || -z "$daily_id" ]]; then
  echo "config.json 尚未填写 Notion 的两个 data_source_id。"
  echo "可先不配置 Notion；本地采集与个人趋势功能不受影响。"
  read -r "?按回车关闭…"
  exit 1
fi

echo "华为体脂秤 → Notion 组件直连设置"
echo
echo "只需设置一次。密钥会直接写入 macOS 钥匙串，不会写入脚本、数据库或日志。"
echo
echo "1. 在即将打开的 Notion 页面创建一个内部集成，例如“华为体脂秤 Mac”。"
echo "2. 权限只开启：读取内容、插入内容、更新内容。"
echo "3. 分别打开两个数据库，在右上角“…”→“连接”中添加该集成。"
echo "4. 回到集成页面复制内部集成密钥。"
echo
open "$integration_url"
[[ -n "$detail_url" ]] && open "$detail_url"
[[ -n "$daily_url" ]] && open "$daily_url"
read -r "?完成以上四步后，按回车继续…"

echo
echo "请粘贴内部集成密钥，然后按回车。输入不会显示："
IFS= read -r -s notion_token
echo
if [[ "${#notion_token}" -lt 20 ]]; then
  echo "密钥长度不合理，未写入钥匙串。"
  unset notion_token
  read -r "?按回车关闭…"
  exit 2
fi
printf '%s\n%s\n' "$notion_token" "$notion_token" |
  /usr/bin/security add-generic-password \
  -U \
  -a "$USER" \
  -s "$service" \
  -l "Huawei Scale direct Notion integration" \
  -w
unset notion_token

echo
echo "正在验证两个数据库的最小权限…"
if ! "$agent" --notion-status; then
  echo
  echo "验证失败。请确认两个数据库都已添加该集成，且密钥复制完整。"
  echo "本地测量仍会安全保留，组件不会重复创建 Notion 记录。"
  read -r "?按回车关闭…"
  exit 2
fi

echo
echo "权限验证成功，正在按记录ID回写已有测量并回读核对…"
if ! "$agent" --ensure-notion-schema; then
  echo
  echo "无法新增个人分析字段。请确认集成拥有“更新内容”权限。"
  read -r "?按回车关闭…"
  exit 3
fi
if ! "$agent" --sync-now --resync-all; then
  echo
  echo "首次同步未完全通过。记录仍保留在本地待重试；请从菜单栏点“立即同步 Notion”。"
  read -r "?按回车关闭…"
  exit 3
fi

echo
echo "完成：今后每次完整测量都由本机组件直接同步到 Notion。"
read -r "?按回车关闭…"
