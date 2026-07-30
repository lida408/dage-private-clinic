#!/bin/zsh
set -euo pipefail

cd -- "$(dirname -- "$0")"

clang \
  -fobjc-arc \
  -Wall \
  -Wextra \
  -framework Foundation \
  -framework CoreBluetooth \
  -framework Security \
  huawei_scale_connector.m \
  -o huawei-scale

./huawei-scale --self-test
echo "构建完成：$PWD/huawei-scale"
