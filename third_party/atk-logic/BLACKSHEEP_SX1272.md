# 黑羊 SX1272 解码模块

该能力直接集成在 ATK-Logic 中，不使用独立的采集程序或 USB 读取器。

## DL16 接线

| DL16 通道 | SX1272 信号 |
|---|---|
| D4 | CLK |
| D5 | MISO |
| D6 | MOSI |
| D7 | NSS/CS |

SPI 参数：CPOL=0、CPHA=0、MSB first、8 bit、CS 低电平有效。

在“协议解码”中把 `BlackSheep SX1272` 叠加在 SPI 后面。也可以直接打开
右侧天线图标的“黑羊解码”页，点击“配置 SX1272 解码”。

## 实时分析内容

- SPI 读写次数与寄存器地址
- 寄存器名称、旧值、新值和派生字段
- FSK/LoRa 模式、比特率、频偏、带宽、PA 和包配置
- TX/RX FIFO 数据、长度和异常告警
- FRF、实际频率、频道编号和模式切换
- 跳频顺序、相邻跳频间隔、唯一频道数和频率范围
- 最近寄存器、参数、FIFO、频点和告警活动

## 距离/RF 模式隔离

Crossfire 的 RF Profile 按链路质量在不同更新率之间切换。本模块使用同方向 FIFO
周期的滚动中位数识别当前模式，并同时校验 SX1272 射频配置指纹：

| 内部标识 | 界面名称 | 标称更新率 | 用途 |
|---|---|---:|---|
| `far` | 远距 | 4 Hz | 超远距离/低更新率 |
| `medium` | 中距 | 50 Hz | 正常远距离 |
| `near` | 近距 | 150 Hz | 低延迟/有限距离 |
| `unknown` | 未知 | 未确认 | 指纹已变化但时序样本不足 |

射频指纹包含调制与整形、BitRate、Fdev、RxBw、AfcBw、同步字和包配置。
指纹变化会立即结束旧模式段并清空该段的时序估计；未稳定识别前保持 `unknown`，
不会写入远距、中距或近距的数据集。

右侧模块可选择“当前/远距/中距/近距/全部”查看独立频道序列。JSON 和 CSV 的
每条事件均包含 `range_profile` 与 `profile_key`，跳频序号和相邻间隔也按模式分别计算。

频率计算遵循 SX1272 手册：

`frequency_hz = FRF * FXOSC / 2^19`

默认频道网格：902114990 Hz 起始、260000 Hz 间隔、CH000-CH099。

## 详细日志导出

黑羊解码页提供两种导出格式：

- JSON：适合后续接收机、跳频调度器和分析脚本直接读取。
- CSV：GB18030 编码，兼容 GB2312/GBK 环境，适合 Excel 和 pandas。

JSON 包含：

- `metadata`：格式版本、解码器和频率公式
- `summary`：寄存器、FIFO、模式、告警和跳频统计
- `final_radio_state`：采集结束时的射频配置
- `hopping_sequence`：完整频道/频率顺序及 `delta_us`、`delta_ms`
- `range_profiles`：各距离模式的独立频点统计、射频指纹和配置快照
- `events`：完整 SPI、REG、PARAM、FREQ、FIFO、WARN 时间线

CSV 每行是一个解码事件，包含时间戳、寄存器 JSON、派生参数、跳频序号、
跳频间隔、频率、FRF、模式、FIFO 方向/长度/载荷和原始文本。

这里的 TX/RX 表示 SX1272 与主控之间观测到的 FIFO 方向。它可以辅助判断 RC/TLM
时隙和包活动，但不能仅凭 SPI 方向直接等同为空中上行或下行方向。

## 构建

```powershell
Set-Location F:\黑羊逆向\third_party\atk-logic
conda run -n binwalk powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\build_windows.ps1
```

完整可运行目录：

`F:\黑羊逆向\third_party\atk-logic\dist\ATK-Logic-BlackSheep\ATK-Logic.exe`
