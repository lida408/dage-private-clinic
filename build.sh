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
  body_scale_connector.m \
  -o body-scale

./body-scale --self-test
echo "构建完成：$PWD/body-scale"
