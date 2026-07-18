# SX1272 SPI 深入解析报告

- 原始采集：`第一次spi解析.csv`
- 有效捕获区间：1.652650 ms 至 499.493150 ms，跨度 497.840500 ms
- 完整 SPI 事务：2025 笔（读 749，写 1276）
- 未完整配对事务：0；MOSI/MISO 字节数不一致：0
- FIFO 接收读取：75 帧；FIFO 发送写入：75 帧

## 解码依据

SX1272 SPI 使用 CPOL=0、CPHA=0；首字节 bit7 为写标志，低 7 位为地址。非 FIFO burst 会自动递增地址，0x00 FIFO burst 则始终访问 FIFO。写寄存器时，MISO 数据字节返回写入前的旧寄存器值。
[来源: C427097_无线收发芯片_SX1272IMLTRT_规格书_WJ117254.PDF, 4.3 SPI Interface, p.76-77]

寄存器地址 0x0D-0x3F 会随 FSK/OOK 与 LoRa 模式改变；模式由 RegOpMode.LongRangeMode 判定。
[来源: 同上, 6.1 Register Table Summary, p.90-92; 6.2 FSK/OOK Mode Register Map, p.93-106; 6.3 LoRa Mode Register Map, p.107-113]

## 核心结论

1. 捕获中明确出现的 RegOpMode 值为：0x11=FSK STDBY, shaping=BT=0.5（144 次）, 0x15=FSK RX, shaping=BT=0.5（73 次）, 0x13=FSK TX, shaping=BT=0.5（71 次）。
   这段采集明确运行在 FSK/OOK 寄存器页，不是 LoRa 寄存器页；其中 0x11/0x13/0x15 分别对应 FSK BT=0.5 的 STDBY/TX/RX。
   [来源: 同上, RegOpMode, p.93] 
2. FIFO 事务形成清晰的双向链路：接收长度分布 {23: 72, 22: 3}，发送长度分布 {13: 72, 10: 1, 12: 1, 11: 1}。
   SPI 地址 0x00 后面的多个字节是连续 FIFO 数据，不能解释成 0x01、0x02 等寄存器内容。
3. 相邻接收 FIFO 帧间隔：中位数 6.663050 ms，平均 6.666268 ms，最小 6.604650 ms，最大 6.739000 ms；中位周期对应 150.081 Hz。
4. 相邻发送 FIFO 帧间隔：中位数 6.667000 ms，平均 6.666391 ms，最小 6.536100 ms，最大 6.810950 ms。
5. 从读取接收帧到下一次写入发送 FIFO 的延迟中位数为 0.515750 ms，范围 0.485850-0.602900 ms。
6. 捕获到 143 次完整 FRF 写入，MOSI 新值覆盖 98 个频点；结合完整写事务 MISO 返回的旧 FRF，共观察到 100 个频点，显示明显的跳频行为。
   频率按 `FRF * 32 MHz / 2^19` 计算，分辨率约 61.035 Hz。
   [来源: 同上, RegFrfMsb/Mid/Lsb, p.94] 
7. 完整频点集合构成 100 频道栅格：902.114990-927.854980 MHz，标称步进 260 kHz。前 50 个频道为 902.115-914.855 MHz，后 50 个频道为 915.115-927.855 MHz，上下两组同序频道相差 13.000 MHz。

## 频点统计

- 902.114990 MHz：2 次
- 902.375000 MHz：1 次
- 902.634949 MHz：1 次
- 902.894958 MHz：1 次
- 903.154968 MHz：1 次
- 903.414978 MHz：1 次
- 903.674988 MHz：1 次
- 903.934998 MHz：2 次
- 904.194946 MHz：2 次
- 904.454956 MHz：2 次
- 904.714966 MHz：2 次
- 904.974976 MHz：1 次
- 905.234985 MHz：1 次
- 905.494995 MHz：1 次
- 905.754944 MHz：2 次
- 906.014954 MHz：2 次
- 906.534973 MHz：2 次
- 906.794983 MHz：2 次
- 907.054993 MHz：2 次
- 907.314941 MHz：1 次
- 907.574951 MHz：1 次
- 907.834961 MHz：1 次
- 908.094971 MHz：2 次
- 908.354980 MHz：2 次
- 908.614990 MHz：2 次
- 908.875000 MHz：1 次
- 909.134949 MHz：2 次
- 909.394958 MHz：2 次
- 909.654968 MHz：1 次
- 909.914978 MHz：1 次
- 910.174988 MHz：1 次
- 910.434998 MHz：2 次
- 910.694946 MHz：1 次
- 910.954956 MHz：1 次
- 911.214966 MHz：1 次
- 911.474976 MHz：2 次
- 911.734985 MHz：1 次
- 911.994995 MHz：1 次
- 912.254944 MHz：1 次
- 912.514954 MHz：2 次
- 912.774963 MHz：2 次
- 913.034973 MHz：1 次
- 913.294983 MHz：1 次
- 913.554993 MHz：2 次
- 913.814941 MHz：1 次
- 914.074951 MHz：2 次
- 914.334961 MHz：1 次
- 914.594971 MHz：1 次
- 914.854980 MHz：2 次
- 915.114990 MHz：2 次
- 915.634949 MHz：1 次
- 915.894958 MHz：1 次
- 916.154968 MHz：1 次
- 916.414978 MHz：1 次
- 916.674988 MHz：1 次
- 916.934998 MHz：2 次
- 917.194946 MHz：2 次
- 917.454956 MHz：2 次
- 917.714966 MHz：1 次
- 917.974976 MHz：1 次
- 918.234985 MHz：1 次
- 918.494995 MHz：1 次
- 918.754944 MHz：2 次
- 919.014954 MHz：2 次
- 919.274963 MHz：1 次
- 919.534973 MHz：2 次
- 919.794983 MHz：2 次
- 920.054993 MHz：2 次
- 920.314941 MHz：1 次
- 920.574951 MHz：1 次
- 920.834961 MHz：1 次
- 921.094971 MHz：2 次
- 921.354980 MHz：2 次
- 921.614990 MHz：2 次
- 921.875000 MHz：2 次
- 922.134949 MHz：2 次
- 922.394958 MHz：2 次
- 922.654968 MHz：1 次
- 922.914978 MHz：1 次
- 923.174988 MHz：1 次
- 923.434998 MHz：2 次
- 923.694946 MHz：1 次
- 923.954956 MHz：1 次
- 924.214966 MHz：1 次
- 924.474976 MHz：2 次
- 924.734985 MHz：1 次
- 924.994995 MHz：1 次
- 925.254944 MHz：2 次
- 925.514954 MHz：2 次
- 925.774963 MHz：2 次
- 926.034973 MHz：1 次
- 926.294983 MHz：1 次
- 926.554993 MHz：2 次
- 926.814941 MHz：1 次
- 927.074951 MHz：2 次
- 927.334961 MHz：1 次
- 927.594971 MHz：1 次
- 927.854980 MHz：2 次

完整写事务的 MISO 旧值额外恢复出的频点：
- 906.274963 MHz
- 915.375000 MHz

## FIFO 时序

- RX FIFO：中位数 6.663050 ms，平均 6.666268 ms，最小 6.604650 ms，最大 6.739000 ms
- TX FIFO：中位数 6.667000 ms，平均 6.666391 ms，最小 6.536100 ms，最大 6.810950 ms
- RX 读取到下一次 TX FIFO 写入：中位数 0.515750 ms，平均 0.529310 ms

## RX 帧字节变化

最常见长度 23 字节，共 72 帧。
- offset 00: 恒定 0x03
- offset 01: 恒定 0x14
- offset 02: 2 种值；高频 0x1A(69), 0x26(3)
- offset 03: 恒定 0xE8
- offset 04: 恒定 0x8A
- offset 05: 恒定 0x81
- offset 06: 恒定 0x01
- offset 07: 恒定 0x05
- offset 08: 恒定 0x14
- offset 09: 恒定 0x50
- offset 10: 恒定 0x40
- offset 11: 恒定 0x00
- offset 12: 恒定 0x00
- offset 13: 恒定 0x00
- offset 14: 恒定 0x00
- offset 15: 恒定 0x00
- offset 16: 恒定 0x00
- offset 17: 恒定 0x00
- offset 18: 恒定 0x00
- offset 19: 恒定 0x00
- offset 20: 恒定 0x00
- offset 21: 71 种值；高频 0x8F(2), 0x04(1), 0xD5(1), 0x06(1)
- offset 22: 65 种值；高频 0xF3(2), 0x71(2), 0xAE(2), 0x2C(2)

## TX 帧字节变化

最常见长度 13 字节，共 72 帧。
- offset 00: 4 种值；高频 0x03(45), 0x0B(14), 0x83(11), 0x8B(2)
- offset 01: 17 种值；高频 0x00(41), 0x64(7), 0x01(6), 0xBA(5)
- offset 02: 17 种值；高频 0x00(33), 0x90(8), 0x20(6), 0xA5(5)
- offset 03: 3 种值；高频 0x00(63), 0xDA(7), 0x8B(2)
- offset 04: 5 种值；高频 0x00(59), 0x09(7), 0x07(2), 0x65(2)
- offset 05: 4 种值；高频 0x00(65), 0x08(4), 0x11(2), 0x0A(1)
- offset 06: 6 种值；高频 0x00(63), 0x02(2), 0x1E(2), 0x6D(2)
- offset 07: 2 种值；高频 0x00(70), 0x57(2)
- offset 08: 3 种值；高频 0x00(68), 0x8B(2), 0x41(2)
- offset 09: 2 种值；高频 0x00(70), 0x49(2)
- offset 10: 4 种值；高频 0x00(67), 0x22(2), 0x54(2), 0x03(1)
- offset 11: 3 种值；高频 0x00(69), 0x2A(2), 0xE8(1)
- offset 12: 64 种值；高频 0xD4(3), 0xEC(2), 0x12(2), 0x8A(2)

## 常见 CRC/校验假设

以下只是对 FIFO 内容末尾的常见算法穷举，不代表芯片硬件 CRC；若包处理器已启用 CRC，硬件 CRC 通常不会出现在 FIFO 负载中。

### RX

- CRC-8/MAXIM-style poly=0x31 init=0 (MSB) -> last byte: 1/75 匹配
- CRC-8/SAE-J1850 poly=0x1D init=0xFF (no xorout) -> last byte: 1/75 匹配
- CRC-8/DVB-S2 poly=0xD5 init=0 -> last byte: 0/75 匹配
- CRC-8 poly=0x07 init=0 -> last byte: 0/75 匹配
- CRC-16/CCITT-FALSE -> last 2 bytes BE: 0/75 匹配
- CRC-16/CCITT-FALSE -> last 2 bytes LE: 0/75 匹配
- CRC-16/XMODEM -> last 2 bytes BE: 0/75 匹配
- CRC-16/XMODEM -> last 2 bytes LE: 0/75 匹配

### TX

- CRC-8/DVB-S2 poly=0xD5 init=0 -> last byte: 2/75 匹配
- CRC-8 poly=0x07 init=0 -> last byte: 2/75 匹配
- CRC-8/MAXIM-style poly=0x31 init=0 (MSB) -> last byte: 0/75 匹配
- CRC-8/SAE-J1850 poly=0x1D init=0xFF (no xorout) -> last byte: 0/75 匹配
- CRC-16/CCITT-FALSE -> last 2 bytes BE: 0/75 匹配
- CRC-16/CCITT-FALSE -> last 2 bytes LE: 0/75 匹配
- CRC-16/XMODEM -> last 2 bytes BE: 0/75 匹配
- CRC-16/XMODEM -> last 2 bytes LE: 0/75 匹配

## 高频寄存器访问

- WRITE RegOpMode: 292 次；11 x144, 15 x73, 13 x71, (none) x4
- WRITE RegDioMapping1: 150 次；0C D1 x75, 00 70 x72, 00 x2, 01 x1
- WRITE RegFrfMsb: 147 次；E7 50 51 x2, E3 48 A3 x2, E6 88 A3 x2, E3 16 B8 x2, E6 56 B8 x2
- WRITE RegPacketConfig2: 147 次；40 x146, (none) x1
- WRITE RegPayloadLength: 147 次；0D x72, 17 x71, (none) x4
- READ RegRssiValue: 146 次；06 x19, 04 x18, 05 x12, 07 x12, C4 x9
- WRITE RegFifoThresh: 142 次；A0 x71, 9A x69, (none) x2
- READ RegLna: 77 次；C3 x73, (none) x4
- READ RegPaDac: 74 次；87 x72, (none) x2
- WRITE RegLna: 74 次；23 x71, (none) x3
- READ RegPayloadLength: 74 次；17 x72, (none) x2
- READ RegAfcMsb: 73 次；00 48 x13, 00 4C x12, 00 46 x9, 00 50 x7, 00 4A x5
- READ RegFeiMsb: 73 次；01 51 x7, 01 x4, 01 54 x4, 02 02 x3, 01 53 x3
- READ RegPacketConfig2: 72 次；40 x72
- READ RegPaConfig: 71 次；8B x71
- WRITE RegPaConfig: 70 次；8B x69, (none) x1
- WRITE Reg0x7C: 4 次；(none) x4
- WRITE RegFdevMsb: 3 次；(none) x3
- WRITE RegOokAvg: 3 次；(none) x3
- WRITE RegBitrateMsb: 3 次；(none) x3
- WRITE Reg0x65: 2 次；(none) x2
- READ RegTemp: 2 次；05 x1, 07 x1
- WRITE RegRxConfig: 2 次；C7 7A x1, C8 E8 x1
- READ RegPayloadLength / -: 1 次；17 x1
- READ RegPacketConfig2 / RegDetectOptimize: 1 次；40 x1
- READ Reserved18: 1 次；(none) x1
- READ RegTimerResol: 1 次；02 x1
- READ RegPaRamp: 1 次；(none) x1
- WRITE RegSyncValue5: 1 次；(none) x1
- WRITE Reg0x79: 1 次；(none) x1

## 前 12 个 FIFO 事件

- 1.660800 ms | RADIO_TO_MCU_RX | 未知频点 | 23 B | `03 14 1A E8 8A 81 01 05 14 50 40 00 00 00 00 00 00 00 00 00 00 04 61`
- 2.166850 ms | MCU_TO_RADIO_TX | 925.254944 MHz | 13 B | `83 00 97 00 00 00 00 00 00 00 00 00 9F`
- 8.331600 ms | RADIO_TO_MCU_RX | 909.134949 MHz | 23 B | `03 14 1A E8 8A 81 01 05 14 50 40 00 00 00 00 00 00 00 00 00 00 D5 F3`
- 8.897850 ms | MCU_TO_RADIO_TX | 922.134949 MHz | 13 B | `03 73 63 00 00 00 00 00 00 00 00 00 0F`
- 14.954450 ms | RADIO_TO_MCU_RX | 908.354980 MHz | 23 B | `03 14 1A E8 8A 81 01 05 14 50 40 00 00 00 00 00 00 00 00 00 00 06 F6`
- 15.469900 ms | MCU_TO_RADIO_TX | 921.354980 MHz | 13 B | `03 64 00 00 00 00 00 00 00 00 00 00 07`
- 21.634850 ms | RADIO_TO_MCU_RX | 908.094971 MHz | 23 B | `03 14 1A E8 8A 81 01 05 14 50 40 00 00 00 00 00 00 00 00 00 00 43 FE`
- 22.140600 ms | MCU_TO_RADIO_TX | 921.094971 MHz | 13 B | `03 91 2D 00 00 00 00 00 00 00 00 00 B5`
- 28.311350 ms | RADIO_TO_MCU_RX | 904.454956 MHz | 23 B | `03 14 1A E8 8A 81 01 05 14 50 40 00 00 00 00 00 00 00 00 00 00 4A 22`
- 28.837800 ms | MCU_TO_RADIO_TX | 917.454956 MHz | 13 B | `83 01 00 00 00 00 00 00 00 00 00 00 3D`
- 34.974950 ms | RADIO_TO_MCU_RX | 905.754944 MHz | 23 B | `03 14 1A E8 8A 81 01 05 14 50 40 00 00 00 00 00 00 00 00 00 00 2C 71`
- 35.546150 ms | MCU_TO_RADIO_TX | 918.754944 MHz | 13 B | `03 00 00 00 00 00 00 00 00 00 00 00 49`

## 数据质量

- 原始行类型计数：{'MISO bits': 56888, 'MISO data': 7111, 'MOSI bits': 56888, 'MOSI data': 7111, 'MISO transfers': 2025, 'MOSI transfers': 2025}
- 解析警告：0

## 仍需谨慎的边界

- 采集从设备已运行的中间时刻开始，因此在首个可见配置写入之前，部分寄存器初值和首帧频点未知。
- FIFO 字节是 SX1272 包处理器交给 MCU 的负载。若启用了 whitening、Manchester 或硬件 CRC，空口原始比特流与 FIFO 字节并不完全相同。
- 仅凭 CLK/MISO/MOSI/NSS 无法观察 DIO0-DIO5 中断边沿和 RESET；要精确对应 PayloadReady、PacketSent 及丢包事件，下一次采集建议增加 DIO0、DIO1、DIO2 和 RESET。
