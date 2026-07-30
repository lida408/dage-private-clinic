#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"

echo "华为智能体脂秤 3 Pro 本地配置"
echo "资料只写入 git 忽略的 config.json。"
echo
read -r "device_mac?体脂秤蓝牙 MAC（AA:BB:CC:DD:EE:FF）："
read -r "sex?性别（male/female）："
read -r "birth_year?出生年份："
read -r "height_cm?身高 cm："
read -r "initial_weight?初始体重 kg："

/usr/bin/python3 ./configure.py \
  --device-mac "$device_mac" \
  --sex "$sex" \
  --birth-year "$birth_year" \
  --height "$height_cm" \
  --weight "$initial_weight"

echo
echo "配置完成。需要 Notion 时，再运行 setup-notion-direct.command。"
read -r "?按回车关闭…"
