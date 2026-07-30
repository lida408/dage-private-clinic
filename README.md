# Huawei Scale 3 Pro Mac Connector

一个直接连接华为智能体脂秤 3 Pro（HAG-B19）的 macOS 本地工具。它使用
CoreBluetooth 完成设备认证、离线绑定、档案写入和测量采集，不要求华为
账号或华为运动健康 App。

项目重点不是制造更多伪精确数字，而是把体脂秤变成一个透明的个人趋势
工具：保留原始信号、标明来源、建立个人基线，并在样本不足时拒绝下结论。

## 已实现

- 扫描并连接指定体脂秤；
- 双向身份认证和 AES-CTR 会话密钥；
- 恢复出厂后的本地绑定与用户档案；
- 完整 38 字节双频八电极测量包；
- 体重、秤体脂率、心率和十二路阻抗；
- 左右臂、躯干、左右腿等效阻抗；
- SQLite 本地历史与稳定测量去重；
- macOS 菜单栏状态和测量通知；
- 可选华为本地体成分模型重放；
- 直接、幂等、回读核验的 Notion 同步；
- 个人可信趋势与技术质量分析。

个人分析包括：

- 七日可信体重和二十八日趋势；
- FMI、FFMI、ASMI、脂肪/骨骼肌比；
- 躯干/四肢脂肪比；
- 左右肢体阻抗、肌肉和脂肪百分比差；
- 12%、15%、18% 体脂的目标体重数学情景；
- 双频阻抗相对个人基线的水分/接触扰动；
- 身体重组、秤上恢复信号和个人阻抗指纹；
- 技术质量分、同日复测一致性与复测提醒。

## 系统要求

- macOS；
- Xcode Command Line Tools；
- 支持蓝牙的 Mac；
- 华为智能体脂秤 3 Pro（HAG-B19）。

协议实现只在该型号上经过实机验证。其他型号即使名称相似，也不应假定
兼容。

## 配置

个人资料、设备 MAC 和 Notion 标识保存在 git 忽略的 `config.json`。

交互式创建：

```sh
./setup-config.command
```

也可以手动复制：

```sh
cp config.example.json config.json
```

然后填写：

```json
{
  "device": {
    "mac": "AA:BB:CC:DD:EE:FF",
    "name": "HUAWEI Scale 3 Pro"
  },
  "profile": {
    "sex": "male",
    "birth_year": 1990,
    "height_cm": 175,
    "initial_weight_kg": 70.0
  },
  "notion": {
    "detail_data_source_id": "",
    "daily_data_source_id": "",
    "detail_url": "",
    "daily_url": ""
  }
}
```

`config.json` 权限会设置为仅当前用户可读写。不要把它提交到版本库。

## 构建与安装

```sh
./build.sh
./install-agent.command
```

安装内容：

- 运行目录：`~/Library/Application Support/HuaweiScaleAgent`
- 数据库：`~/Library/Application Support/HuaweiScaleAgent/data/scale.sqlite3`
- 菜单应用：`~/Applications/Huawei Scale Status.app`
- 两个用户级 LaunchAgent。

安装脚本会保留已有数据库、配置和可选模型运行文件。

## 恢复出厂后的首次设置

双击 `setup-my-scale.command`，踩亮并站上秤，保持到终端出现：

- `local_bind_saved`
- `profile_saved`

设置完成后下秤，等待秤面熄灭。

## 日常测量

后台组件启动后：

1. 轻踩唤醒体脂秤并马上离开；
2. 等菜单栏显示“请上秤”；
3. 赤脚站上秤并拉起手柄；
4. 手掌贴紧四个手柄电极；
5. 保持不动，直到测量保存通知出现。

只有完整双频八电极包才会进入正式历史。短包、临时重量、通道缺失和明显
不属于当前档案的体重会被拒绝。

手动执行一次测量：

```sh
./connect-my-scale.command
```

查看状态：

```sh
./status.command
```

## 菜单栏内容

菜单栏显示最新体重和秤体脂率，子菜单提供：

- 十二路双频原始阻抗；
- 五段等效阻抗；
- 可选华为模型整体和分段指标；
- 个人可信趋势；
- 结构指数与目标体重模拟；
- 左右平衡分析；
- 水分、恢复和个人信号；
- 技术质量、提醒与科学边界；
- Notion 直连状态。

少于三个测量日时显示“建立基线”；至少七个不同日期后开始个人基线比较；
至少十四个不同日期后才标记“个人趋势可用”。

## Notion 直连

Notion 是可选功能。将两个数据库共享给一个最小权限内部集成，并在
`config.json` 填写对应的 `data_source_id` 与页面 URL，然后运行：

```sh
./setup-notion-direct.command
```

内部集成密钥只写入 macOS 钥匙串，服务名为：

```text
com.loopengine.huawei-scale.notion
```

同步过程：

1. 自动补充缺失的个人分析字段，不删除或重命名现有字段；
2. 以稳定测量 ID 查询原记录；
3. 创建或更新当天记录和测量明细；
4. 回读核对记录 ID、体重、体脂、BMI、分析版本和可信体重；
5. 只有核验成功才标记本地已同步；
6. 网络结果不明时先回查原记录，不创建替代血缘。

立即同步或安全回写全部历史：

```sh
"$HOME/Library/Application Support/HuaweiScaleAgent/scale_agent.py" --sync-now
"$HOME/Library/Application Support/HuaweiScaleAgent/scale_agent.py" \
  --sync-now --resync-all
```

完整原始包、十二路阻抗和五段阻抗默认不进入 Notion。

## 可选华为模型

本项目不分发华为运动健康的体成分二进制、APK 内容或其依赖。拥有合法本地
研究运行文件的用户可以把它们放在安装目录的 `bodycomp/` 下。没有这些
文件时，以下功能仍正常：

- 蓝牙连接和绑定；
- 体重、秤体脂率、心率；
- 十二路阻抗和五段解算；
- 技术质量、可信体重、水分/接触扰动和阻抗趋势。

依赖模型的肌肉、分段脂肪、ASMI 和身体重组细分会显示不可用。

## 隐私

默认本地保存：

- 个人配置；
- 原始蓝牙包；
- 十二路阻抗；
- 完整 SQLite 历史；
- 可选模型输出。

仓库忽略：

- `config.json`
- `notion-sync.json`
- `data/`
- `bodycomp/`
- SQLite、日志、构建产物和二进制。

发布或报告问题前仍应手动检查附件，避免上传数据库、日志、截图和真实测量
包。

## 科学边界

体重最接近直接测量。阻抗会受水合、盐和碳水、运动、皮温、脚手接触、
握力、站姿与测量时段影响。体脂、肌肉、水分、骨盐、内脏脂肪、腰臀比、
基础代谢、身体年龄和得分都是模型估算。

技术质量分只描述数据包和通道的一致性，不代表体成分达到医疗精度。
水分/接触扰动不是脱水诊断；骨盐不是骨密度；内脏脂肪不是 CT/MRI；
恢复信号不含 HRV、睡眠和训练负荷。

详细规则见 [BODY-COMPOSITION.md](BODY-COMPOSITION.md)。

## 开发与测试

```sh
/usr/bin/python3 -m unittest -v
./build.sh
./build-status-app.sh
```

测试样例全部为合成数据，不来自真实人员或设备记录。

## 卸载

```sh
./uninstall-agent.command
```

卸载脚本停止后台服务。除非脚本明确说明，否则不会删除本地数据库和配置。

## 许可证与商标

本项目代码使用 MIT License。Huawei、华为及相关产品名称和商标归其各自
权利人所有。本项目与华为无隶属、授权或背书关系，也不用于医疗诊断。
