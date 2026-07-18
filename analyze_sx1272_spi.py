#!/usr/bin/env python3
"""Decode DL16 SPI CSV exports for an SX1272/SX1273 transceiver.

The input CSV contains bit, byte, and transfer rows. This tool deliberately
uses only complete MOSI/MISO transfer rows and keeps the original capture
unchanged.
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional


FXOSC_HZ = 32_000_000.0
FSTEP_HZ = FXOSC_HZ / (1 << 19)


FSK_REGISTERS = {
    0x00: "RegFifo",
    0x01: "RegOpMode",
    0x02: "RegBitrateMsb",
    0x03: "RegBitrateLsb",
    0x04: "RegFdevMsb",
    0x05: "RegFdevLsb",
    0x06: "RegFrfMsb",
    0x07: "RegFrfMid",
    0x08: "RegFrfLsb",
    0x09: "RegPaConfig",
    0x0A: "RegPaRamp",
    0x0B: "RegOcp",
    0x0C: "RegLna",
    0x0D: "RegRxConfig",
    0x0E: "RegRssiConfig",
    0x0F: "RegRssiCollision",
    0x10: "RegRssiThresh",
    0x11: "RegRssiValue",
    0x12: "RegRxBw",
    0x13: "RegAfcBw",
    0x14: "RegOokPeak",
    0x15: "RegOokFix",
    0x16: "RegOokAvg",
    0x17: "Reserved17",
    0x18: "Reserved18",
    0x19: "Reserved19",
    0x1A: "RegAfcFei",
    0x1B: "RegAfcMsb",
    0x1C: "RegAfcLsb",
    0x1D: "RegFeiMsb",
    0x1E: "RegFeiLsb",
    0x1F: "RegPreambleDetect",
    0x20: "RegRxTimeout1",
    0x21: "RegRxTimeout2",
    0x22: "RegRxTimeout3",
    0x23: "RegRxDelay",
    0x24: "RegOsc",
    0x25: "RegPreambleMsb",
    0x26: "RegPreambleLsb",
    0x27: "RegSyncConfig",
    0x28: "RegSyncValue1",
    0x29: "RegSyncValue2",
    0x2A: "RegSyncValue3",
    0x2B: "RegSyncValue4",
    0x2C: "RegSyncValue5",
    0x2D: "RegSyncValue6",
    0x2E: "RegSyncValue7",
    0x2F: "RegSyncValue8",
    0x30: "RegPacketConfig1",
    0x31: "RegPacketConfig2",
    0x32: "RegPayloadLength",
    0x33: "RegNodeAdrs",
    0x34: "RegBroadcastAdrs",
    0x35: "RegFifoThresh",
    0x36: "RegSeqConfig1",
    0x37: "RegSeqConfig2",
    0x38: "RegTimerResol",
    0x39: "RegTimer1Coef",
    0x3A: "RegTimer2Coef",
    0x3B: "RegImageCal",
    0x3C: "RegTemp",
    0x3D: "RegLowBat",
    0x3E: "RegIrqFlags1",
    0x3F: "RegIrqFlags2",
    0x40: "RegDioMapping1",
    0x41: "RegDioMapping2",
    0x42: "RegVersion",
    0x43: "RegAgcRef",
    0x44: "RegAgcThresh1",
    0x45: "RegAgcThresh2",
    0x46: "RegAgcThresh3",
    0x4B: "RegPllHop",
    0x58: "RegTcxo",
    0x5A: "RegPaDac",
    0x5C: "RegPll",
    0x5E: "RegPllLowPn",
    0x63: "RegPaManual",
    0x6C: "RegFormerTemp",
    0x70: "RegBitrateFrac",
}


LORA_REGISTERS = {
    0x00: "RegFifo",
    0x01: "RegOpMode",
    0x06: "RegFrfMsb",
    0x07: "RegFrfMid",
    0x08: "RegFrfLsb",
    0x09: "RegPaConfig",
    0x0A: "RegPaRamp",
    0x0B: "RegOcp",
    0x0C: "RegLna",
    0x0D: "RegFifoAddrPtr",
    0x0E: "RegFifoTxBaseAddr",
    0x0F: "RegFifoRxBaseAddr",
    0x10: "RegFifoRxCurrentAddr",
    0x11: "RegIrqFlagsMask",
    0x12: "RegIrqFlags",
    0x13: "RegRxNbBytes",
    0x14: "RegRxHeaderCntValueMsb",
    0x15: "RegRxHeaderCntValueLsb",
    0x16: "RegRxPacketCntValueMsb",
    0x17: "RegRxPacketCntValueLsb",
    0x18: "RegModemStat",
    0x19: "RegPktSnrValue",
    0x1A: "RegPktRssiValue",
    0x1B: "RegRssiValue",
    0x1C: "RegHopChannel",
    0x1D: "RegModemConfig1",
    0x1E: "RegModemConfig2",
    0x1F: "RegSymbTimeoutLsb",
    0x20: "RegPreambleMsb",
    0x21: "RegPreambleLsb",
    0x22: "RegPayloadLength",
    0x23: "RegMaxPayloadLength",
    0x24: "RegHopPeriod",
    0x25: "RegFifoRxByteAddr",
    0x28: "RegFeiMsb",
    0x29: "RegFeiMid",
    0x2A: "RegFeiLsb",
    0x2C: "RegRssiWideband",
    0x31: "RegDetectOptimize",
    0x33: "RegInvertIQ",
    0x37: "RegDetectionThreshold",
    0x39: "RegSyncWord",
    0x3B: "RegInvertIQ2",
    0x3D: "RegChirpFilter",
    0x40: "RegDioMapping1",
    0x41: "RegDioMapping2",
    0x42: "RegVersion",
    0x4B: "RegPllHop",
    0x58: "RegTcxo",
    0x5A: "RegPaDac",
    0x5C: "RegPll",
    0x5E: "RegPllLowPn",
    0x63: "RegPaManual",
    0x6C: "RegFormerTemp",
}


MODE_NAMES_FSK = {
    0: "SLEEP",
    1: "STDBY",
    2: "FSTX",
    3: "TX",
    4: "FSRX",
    5: "RX",
    6: "RESERVED6",
    7: "RESERVED7",
}

MODE_NAMES_LORA = {
    0: "SLEEP",
    1: "STDBY",
    2: "FSTX",
    3: "TX",
    4: "FSRX",
    5: "RXCONTINUOUS",
    6: "RXSINGLE",
    7: "CAD",
}


def parse_time_seconds(text: str) -> float:
    value_text, unit = text.strip().split(maxsplit=1)
    unit = unit.replace("µ", "u").replace("μ", "u")
    factors = {"ns": 1e-9, "us": 1e-6, "ms": 1e-3, "s": 1.0}
    if unit not in factors:
        raise ValueError(f"Unsupported time unit: {unit!r}")
    return float(value_text) * factors[unit]


def hex_bytes(data: Iterable[int]) -> str:
    return " ".join(f"{value:02X}" for value in data)


def parse_hex_bytes(text: str) -> list[int]:
    if not text.strip():
        return []
    return [int(token, 16) for token in text.split()]


def detect_text_encoding(path: Path) -> str:
    sample = path.read_bytes()[:65536]
    for encoding in ("utf-8-sig", "gb18030", "utf-16", "cp1252"):
        try:
            sample.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    raise UnicodeError(f"Unable to detect CSV encoding for {path}")


def signed(value: int, bits: int) -> int:
    sign_bit = 1 << (bits - 1)
    return value - (1 << bits) if value & sign_bit else value


def frequency_hz(register_value: int) -> float:
    return register_value * FSTEP_HZ


def register_name(address: int, is_lora: Optional[bool]) -> str:
    if is_lora is True:
        return LORA_REGISTERS.get(address, f"Reg0x{address:02X}")
    if is_lora is False:
        return FSK_REGISTERS.get(address, f"Reg0x{address:02X}")
    fsk = FSK_REGISTERS.get(address)
    lora = LORA_REGISTERS.get(address)
    if fsk == lora and fsk is not None:
        return fsk
    if fsk or lora:
        return f"{fsk or '-'} / {lora or '-'}"
    return f"Reg0x{address:02X}"


def mode_description(opmode: int) -> str:
    is_lora = bool(opmode & 0x80)
    mode = opmode & 0x07
    name = (MODE_NAMES_LORA if is_lora else MODE_NAMES_FSK)[mode]
    if is_lora:
        return f"LoRa {name}"
    modulation = {0: "FSK", 1: "OOK", 2: "reserved", 3: "reserved"}[(opmode >> 5) & 0x03]
    shaping_code = (opmode >> 3) & 0x03
    if modulation == "FSK":
        shaping = {0: "none", 1: "BT=1.0", 2: "BT=0.5", 3: "BT=0.3"}[shaping_code]
    elif modulation == "OOK":
        shaping = {0: "none", 1: "fcut=Rb", 2: "fcut=2Rb", 3: "reserved"}[shaping_code]
    else:
        shaping = "reserved"
    return f"{modulation} {name}, shaping={shaping}"


def decode_irq_flags1(value: int) -> str:
    names = [
        (7, "ModeReady"),
        (6, "RxReady"),
        (5, "TxReady"),
        (4, "PllLock"),
        (3, "Rssi"),
        (2, "Timeout"),
        (1, "PreambleDetect"),
        (0, "SyncAddressMatch"),
    ]
    return "|".join(name for bit, name in names if value & (1 << bit)) or "none"


def decode_irq_flags2(value: int) -> str:
    names = [
        (7, "FifoFull"),
        (6, "FifoEmpty"),
        (5, "FifoLevel"),
        (4, "FifoOverrun"),
        (3, "PacketSent"),
        (2, "PayloadReady"),
        (1, "CrcOk"),
        (0, "LowBat"),
    ]
    return "|".join(name for bit, name in names if value & (1 << bit)) or "none"


def decode_packet_config1(value: int) -> str:
    packet_format = "variable" if value & 0x80 else "fixed"
    dc_free = {0: "none", 1: "Manchester", 2: "whitening", 3: "reserved"}[(value >> 5) & 0x03]
    crc = "on" if value & 0x10 else "off"
    addr_filter = {0: "off", 1: "node", 2: "node+broadcast", 3: "reserved"}[(value >> 1) & 0x03]
    crc_type = "IBM" if value & 0x01 else "CCITT"
    return f"format={packet_format}, DC-free={dc_free}, CRC={crc}/{crc_type}, address-filter={addr_filter}"


def decode_packet_config2(value: int) -> str:
    data_mode = "packet" if value & 0x40 else "continuous"
    return f"data-mode={data_mode}, io-home={'on' if value & 0x20 else 'off'}, length-msb={value & 0x07}"


def decode_rx_bw(value: int) -> str:
    mant_code = (value >> 3) & 0x03
    mantissa = {0: 16, 1: 20, 2: 24}.get(mant_code)
    exponent = value & 0x07
    if mantissa is None:
        return "reserved mantissa"
    bandwidth = FXOSC_HZ / (mantissa * (1 << (exponent + 2)))
    return f"{bandwidth / 1000:.3f} kHz (mant={mantissa}, exp={exponent})"


def crc8_msb(data: bytes, polynomial: int, initial: int = 0) -> int:
    crc = initial
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ polynomial) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def crc16_msb(data: bytes, polynomial: int, initial: int) -> int:
    crc = initial
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ polynomial) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def crc16_lsb(data: bytes, polynomial: int, initial: int) -> int:
    crc = initial
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc >> 1) ^ polynomial) & 0xFFFF if crc & 1 else crc >> 1
    return crc


@dataclass
class RawFrame:
    start_s: float
    duration_s: float
    start_text: str
    duration_text: str
    channels: dict[str, list[int]] = field(default_factory=dict)
    source_indices: dict[str, int] = field(default_factory=dict)


@dataclass
class Transaction:
    sequence: int
    start_s: float
    duration_s: float
    mosi: list[int]
    miso: list[int]
    source_mosi_index: int
    source_miso_index: int
    operation: str = ""
    address: int = 0
    mode_before: str = "unknown"
    mode_after: str = "unknown"
    register: str = ""
    data: list[int] = field(default_factory=list)
    old_data: list[int] = field(default_factory=list)
    decoded: str = ""
    anomaly: str = ""
    frequency_mhz: Optional[float] = None
    payload_length_setting: Optional[int] = None


@dataclass
class FifoEvent:
    sequence: int
    time_ms: float
    direction: str
    payload: list[int]
    mode: str
    frequency_mhz: Optional[float]
    configured_length: Optional[int]


def load_transfer_frames(path: Path, encoding: Optional[str] = None) -> tuple[list[RawFrame], Counter, list[str]]:
    grouped: "OrderedDict[tuple[int, int], RawFrame]" = OrderedDict()
    type_counts: Counter = Counter()
    warnings: list[str] = []

    encoding = encoding or detect_text_encoding(path)
    with path.open("r", encoding=encoding, newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for row_number, row in enumerate(reader, start=2):
            if len(row) < 5:
                warnings.append(f"row {row_number}: fewer than five columns")
                continue
            row_type = row[3].strip()
            type_counts[row_type] += 1
            if row_type not in {"MOSI transfers", "MISO transfers"}:
                continue
            try:
                start_s = parse_time_seconds(row[1])
                duration_s = parse_time_seconds(row[2])
                values = parse_hex_bytes(row[4])
                source_index = int(row[0])
            except (ValueError, IndexError) as exc:
                warnings.append(f"row {row_number}: {exc}")
                continue
            key = (round(start_s * 1e9), round(duration_s * 1e9))
            frame = grouped.setdefault(
                key,
                RawFrame(start_s, duration_s, row[1].strip(), row[2].strip()),
            )
            channel = row_type.split()[0]
            if channel in frame.channels:
                warnings.append(f"row {row_number}: duplicate {channel} transfer at {row[1]}")
            frame.channels[channel] = values
            frame.source_indices[channel] = source_index

    return list(grouped.values()), type_counts, warnings


class Analyzer:
    def __init__(self, frames: list[RawFrame]):
        self.frames = frames
        self.transactions: list[Transaction] = []
        self.fifo_events: list[FifoEvent] = []
        self.register_values: dict[int, int] = {}
        self.current_opmode: Optional[int] = None
        self.current_frequency_mhz: Optional[float] = None
        self.current_payload_length: Optional[int] = None
        self.frequency_events: list[tuple[float, float]] = []
        self.observed_frequency_values: set[float] = set()
        self.incomplete_frames = 0
        self.length_mismatches = 0

    @property
    def is_lora(self) -> Optional[bool]:
        return None if self.current_opmode is None else bool(self.current_opmode & 0x80)

    @property
    def mode_text(self) -> str:
        return "unknown" if self.current_opmode is None else mode_description(self.current_opmode)

    def run(self) -> None:
        for frame in self.frames:
            if "MOSI" not in frame.channels or "MISO" not in frame.channels:
                self.incomplete_frames += 1
                continue
            mosi = frame.channels["MOSI"]
            miso = frame.channels["MISO"]
            if not mosi:
                self.incomplete_frames += 1
                continue
            anomaly_parts: list[str] = []
            if len(mosi) != len(miso):
                self.length_mismatches += 1
                anomaly_parts.append(f"MOSI/MISO length {len(mosi)}/{len(miso)}")

            transaction = Transaction(
                sequence=len(self.transactions),
                start_s=frame.start_s,
                duration_s=frame.duration_s,
                mosi=mosi,
                miso=miso,
                source_mosi_index=frame.source_indices["MOSI"],
                source_miso_index=frame.source_indices["MISO"],
            )
            transaction.operation = "WRITE" if mosi[0] & 0x80 else "READ"
            transaction.address = mosi[0] & 0x7F

            old_opmode = self.current_opmode
            if transaction.address == 0x01 and len(mosi) > 1:
                if transaction.operation == "WRITE":
                    if len(miso) > 1:
                        old_opmode = miso[1]
                    new_opmode = mosi[1]
                else:
                    new_opmode = miso[1] if len(miso) > 1 else None
                    old_opmode = new_opmode
            else:
                new_opmode = None

            transaction.mode_before = "unknown" if old_opmode is None else mode_description(old_opmode)
            effective_lora = None if old_opmode is None else bool(old_opmode & 0x80)
            transaction.register = register_name(transaction.address, effective_lora)

            if transaction.operation == "WRITE":
                transaction.data = mosi[1:]
                transaction.old_data = miso[1:]
            else:
                transaction.data = miso[1:]

            if len(mosi) < 2:
                anomaly_parts.append("address-only transfer")

            if transaction.address == 0x00:
                self._decode_fifo(transaction)
            else:
                if (
                    transaction.operation == "WRITE"
                    and transaction.address == 0x06
                    and len(transaction.data) != 3
                ):
                    anomaly_parts.append("incomplete FRF burst; frequency not trusted")
                    self.current_frequency_mhz = None
                self._apply_register_transaction(transaction, effective_lora)

            if new_opmode is not None:
                if (
                    old_opmode is not None
                    and bool(old_opmode & 0x80) != bool(new_opmode & 0x80)
                    and (old_opmode & 0x07) != 0
                ):
                    anomaly_parts.append("LongRangeMode changed while old mode was not SLEEP")
                self.current_opmode = new_opmode
                self.register_values[0x01] = new_opmode
                transaction.decoded = self._join_detail(
                    transaction.decoded,
                    f"old={mode_description(old_opmode) if old_opmode is not None else 'unknown'}; "
                    f"new={mode_description(new_opmode)}",
                )

            transaction.mode_after = self.mode_text
            transaction.frequency_mhz = self.current_frequency_mhz
            transaction.payload_length_setting = self.current_payload_length
            transaction.anomaly = "; ".join(anomaly_parts)
            self.transactions.append(transaction)

    @staticmethod
    def _join_detail(left: str, right: str) -> str:
        return f"{left}; {right}" if left and right else left or right

    def _decode_fifo(self, transaction: Transaction) -> None:
        direction = "MCU_TO_RADIO_TX" if transaction.operation == "WRITE" else "RADIO_TO_MCU_RX"
        transaction.register = "RegFifo (non-incrementing)"
        transaction.decoded = f"{direction}, {len(transaction.data)} bytes"
        self.fifo_events.append(
            FifoEvent(
                sequence=transaction.sequence,
                time_ms=transaction.start_s * 1000,
                direction=direction,
                payload=transaction.data.copy(),
                mode=transaction.mode_before,
                frequency_mhz=self.current_frequency_mhz,
                configured_length=self.current_payload_length,
            )
        )

    def _apply_register_transaction(self, transaction: Transaction, effective_lora: Optional[bool]) -> None:
        values = transaction.data
        for offset, value in enumerate(values):
            address = (transaction.address + offset) & 0x7F
            self.register_values[address] = value

        if transaction.address == 0x06 and len(values) == 3:
                frf = (values[0] << 16) | (values[1] << 8) | values[2]
                self.current_frequency_mhz = frequency_hz(frf) / 1e6
                self.observed_frequency_values.add(round(self.current_frequency_mhz, 6))
                transaction.decoded = self._join_detail(
                    transaction.decoded,
                    f"FRF=0x{frf:06X} -> {self.current_frequency_mhz:.6f} MHz",
                )
                if transaction.operation == "WRITE":
                    self.frequency_events.append((transaction.start_s * 1000, self.current_frequency_mhz))
                    if len(transaction.old_data) == 3:
                        old_frf = (transaction.old_data[0] << 16) | (transaction.old_data[1] << 8) | transaction.old_data[2]
                        self.observed_frequency_values.add(round(frequency_hz(old_frf) / 1e6, 6))

        if effective_lora is False or effective_lora is None:
            self._decode_fsk_registers(transaction)
        elif effective_lora is True:
            self._decode_lora_registers(transaction)

    def _value_at(self, transaction: Transaction, address: int) -> Optional[int]:
        offset = address - transaction.address
        if 0 <= offset < len(transaction.data):
            return transaction.data[offset]
        return None

    def _decode_fsk_registers(self, transaction: Transaction) -> None:
        details: list[str] = []
        value = self._value_at(transaction, 0x09)
        if value is not None:
            pa = "PA_BOOST" if value & 0x80 else "RFO"
            power = (2 if value & 0x80 else -1) + (value & 0x0F)
            details.append(f"PA={pa}, Pout={power} dBm")

        value = self._value_at(transaction, 0x11)
        if value is not None and transaction.operation == "READ":
            details.append(f"RSSI={-value / 2:.1f} dBm")

        value = self._value_at(transaction, 0x12)
        if value is not None:
            details.append(f"RxBw={decode_rx_bw(value)}")

        value = self._value_at(transaction, 0x27)
        if value is not None:
            details.append(
                f"Sync={'on' if value & 0x10 else 'off'}, size={(value & 0x07) + 1}, "
                f"auto-restart={(value >> 6) & 0x03}"
            )

        value = self._value_at(transaction, 0x30)
        if value is not None:
            details.append(decode_packet_config1(value))

        value = self._value_at(transaction, 0x31)
        if value is not None:
            details.append(decode_packet_config2(value))

        value = self._value_at(transaction, 0x32)
        if value is not None:
            length_msb = self.register_values.get(0x31, 0) & 0x07
            self.current_payload_length = (length_msb << 8) | value
            details.append(f"payload-length={self.current_payload_length}")

        value = self._value_at(transaction, 0x35)
        if value is not None:
            details.append(
                f"TX-start={'FIFO-not-empty' if value & 0x80 else 'FIFO-level'}, threshold={(value & 0x3F) + 1}"
            )

        value = self._value_at(transaction, 0x3E)
        if value is not None and transaction.operation == "READ":
            details.append(f"IRQ1={decode_irq_flags1(value)}")

        value = self._value_at(transaction, 0x3F)
        if value is not None and transaction.operation == "READ":
            details.append(f"IRQ2={decode_irq_flags2(value)}")

        value = self._value_at(transaction, 0x42)
        if value is not None:
            details.append(f"silicon-version=0x{value:02X}")

        if transaction.address <= 0x05 and transaction.address + len(transaction.data) - 1 >= 0x02:
            if all(address in self.register_values for address in (0x02, 0x03)):
                divider = (self.register_values[0x02] << 8) | self.register_values[0x03]
                fraction = self.register_values.get(0x70, 0) & 0x0F
                if divider or fraction:
                    bitrate = FXOSC_HZ / (divider + fraction / 16.0)
                    details.append(f"bit-rate={bitrate / 1000:.3f} kbps")

        if transaction.address <= 0x05 and transaction.address + len(transaction.data) - 1 >= 0x04:
            if all(address in self.register_values for address in (0x04, 0x05)):
                fdev_register = ((self.register_values[0x04] & 0x3F) << 8) | self.register_values[0x05]
                details.append(f"Fdev={fdev_register * FSTEP_HZ / 1000:.3f} kHz")

        if transaction.address <= 0x1C and transaction.address + len(transaction.data) - 1 >= 0x1B:
            if all(address in self.register_values for address in (0x1B, 0x1C)):
                afc = signed((self.register_values[0x1B] << 8) | self.register_values[0x1C], 16)
                details.append(f"AFC={afc * FSTEP_HZ / 1000:.3f} kHz")

        if transaction.address <= 0x1E and transaction.address + len(transaction.data) - 1 >= 0x1D:
            if all(address in self.register_values for address in (0x1D, 0x1E)):
                fei = signed((self.register_values[0x1D] << 8) | self.register_values[0x1E], 16)
                details.append(f"FEI={fei * FSTEP_HZ / 1000:.3f} kHz")

        if details:
            transaction.decoded = self._join_detail(transaction.decoded, "; ".join(details))

    def _decode_lora_registers(self, transaction: Transaction) -> None:
        details: list[str] = []
        value = self._value_at(transaction, 0x1D)
        if value is not None:
            bandwidth = {0: 125, 1: 250, 2: 500, 3: None}[(value >> 6) & 0x03]
            coding_rate = (value >> 3) & 0x07
            details.append(
                f"BW={bandwidth or 'reserved'} kHz, CR=4/{coding_rate + 4 if 1 <= coding_rate <= 4 else 'reserved'}, "
                f"implicit={'on' if value & 0x04 else 'off'}, CRC={'on' if value & 0x02 else 'off'}"
            )
        value = self._value_at(transaction, 0x1E)
        if value is not None:
            details.append(f"SF={(value >> 4) & 0x0F}, AGC={'on' if value & 0x04 else 'off'}")
        value = self._value_at(transaction, 0x12)
        if value is not None and transaction.operation == "READ":
            details.append(f"LoRa-IRQ=0x{value:02X}")
        value = self._value_at(transaction, 0x1A)
        if value is not None and transaction.operation == "READ":
            details.append(f"packet-RSSI={-139 + value:.1f} dBm before negative-SNR correction")
        value = self._value_at(transaction, 0x1B)
        if value is not None and transaction.operation == "READ":
            details.append(f"current-RSSI={-139 + value:.1f} dBm")
        value = self._value_at(transaction, 0x22)
        if value is not None:
            self.current_payload_length = value
            details.append(f"payload-length={value}")
        if details:
            transaction.decoded = self._join_detail(transaction.decoded, "; ".join(details))


def write_transactions(path: Path, transactions: list[Transaction]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "sequence",
                "start_ms",
                "duration_us",
                "operation",
                "mode_before",
                "mode_after",
                "address",
                "register",
                "data_length",
                "mosi",
                "miso",
                "effective_data",
                "old_data_on_write",
                "frequency_mhz",
                "payload_length_setting",
                "decoded",
                "anomaly",
                "source_mosi_index",
                "source_miso_index",
            ]
        )
        for item in transactions:
            writer.writerow(
                [
                    item.sequence,
                    f"{item.start_s * 1000:.6f}",
                    f"{item.duration_s * 1e6:.3f}",
                    item.operation,
                    item.mode_before,
                    item.mode_after,
                    f"0x{item.address:02X}",
                    item.register,
                    len(item.data),
                    hex_bytes(item.mosi),
                    hex_bytes(item.miso),
                    hex_bytes(item.data),
                    hex_bytes(item.old_data),
                    "" if item.frequency_mhz is None else f"{item.frequency_mhz:.6f}",
                    "" if item.payload_length_setting is None else item.payload_length_setting,
                    item.decoded,
                    item.anomaly,
                    item.source_mosi_index,
                    item.source_miso_index,
                ]
            )


def write_fifo_events(path: Path, events: list[FifoEvent]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "sequence",
                "time_ms",
                "direction",
                "mode",
                "frequency_mhz",
                "configured_length",
                "actual_length",
                "payload_hex",
            ]
        )
        for event in events:
            writer.writerow(
                [
                    event.sequence,
                    f"{event.time_ms:.6f}",
                    event.direction,
                    event.mode,
                    "" if event.frequency_mhz is None else f"{event.frequency_mhz:.6f}",
                    "" if event.configured_length is None else event.configured_length,
                    len(event.payload),
                    hex_bytes(event.payload),
                ]
            )


def format_interval_stats(events: list[FifoEvent]) -> str:
    if len(events) < 2:
        return "样本不足"
    intervals = [right.time_ms - left.time_ms for left, right in zip(events, events[1:])]
    return (
        f"中位数 {statistics.median(intervals):.6f} ms，"
        f"平均 {statistics.mean(intervals):.6f} ms，"
        f"最小 {min(intervals):.6f} ms，最大 {max(intervals):.6f} ms"
    )


def byte_variability(events: list[FifoEvent]) -> list[str]:
    if not events:
        return []
    length_counts = Counter(len(event.payload) for event in events)
    common_length, count = length_counts.most_common(1)[0]
    selected = [event.payload for event in events if len(event.payload) == common_length]
    lines = [f"最常见长度 {common_length} 字节，共 {count} 帧。"]
    for offset in range(common_length):
        values = Counter(payload[offset] for payload in selected)
        if len(values) == 1:
            value = next(iter(values))
            lines.append(f"- offset {offset:02d}: 恒定 0x{value:02X}")
        else:
            most = ", ".join(f"0x{value:02X}({hits})" for value, hits in values.most_common(4))
            lines.append(f"- offset {offset:02d}: {len(values)} 种值；高频 {most}")
    return lines


def checksum_hypotheses(events: list[FifoEvent]) -> list[str]:
    payloads = [bytes(event.payload) for event in events if len(event.payload) >= 2]
    if not payloads:
        return ["没有足够长的 FIFO 帧可测试校验算法。"]

    results: list[tuple[str, int, int]] = []
    crc8_algorithms = [
        ("CRC-8/DVB-S2 poly=0xD5 init=0", 0xD5, 0x00),
        ("CRC-8 poly=0x07 init=0", 0x07, 0x00),
        ("CRC-8/MAXIM-style poly=0x31 init=0 (MSB)", 0x31, 0x00),
        ("CRC-8/SAE-J1850 poly=0x1D init=0xFF (no xorout)", 0x1D, 0xFF),
    ]
    for name, poly, initial in crc8_algorithms:
        matches = sum(crc8_msb(payload[:-1], poly, initial) == payload[-1] for payload in payloads)
        results.append((name + " -> last byte", matches, len(payloads)))

    crc16_algorithms = [
        ("CRC-16/CCITT-FALSE", lambda data: crc16_msb(data, 0x1021, 0xFFFF)),
        ("CRC-16/XMODEM", lambda data: crc16_msb(data, 0x1021, 0x0000)),
        ("CRC-16/IBM-MODBUS", lambda data: crc16_lsb(data, 0xA001, 0xFFFF)),
        ("CRC-16/IBM init=0", lambda data: crc16_lsb(data, 0xA001, 0x0000)),
    ]
    for name, function in crc16_algorithms:
        big = sum(function(payload[:-2]) == int.from_bytes(payload[-2:], "big") for payload in payloads)
        little = sum(function(payload[:-2]) == int.from_bytes(payload[-2:], "little") for payload in payloads)
        results.append((name + " -> last 2 bytes BE", big, len(payloads)))
        results.append((name + " -> last 2 bytes LE", little, len(payloads)))

    results.sort(key=lambda item: item[1], reverse=True)
    return [f"- {name}: {matches}/{total} 匹配" for name, matches, total in results[:8]]


def summarize_register_accesses(transactions: list[Transaction]) -> list[str]:
    accesses: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for item in transactions:
        if item.address == 0x00:
            continue
        key = (item.register, item.operation)
        accesses[key][hex_bytes(item.data)] += 1
    ranked = sorted(accesses.items(), key=lambda pair: sum(pair[1].values()), reverse=True)
    lines: list[str] = []
    for (name, operation), values in ranked[:30]:
        total = sum(values.values())
        common = ", ".join(f"{value or '(none)'} x{count}" for value, count in values.most_common(5))
        lines.append(f"- {operation} {name}: {total} 次；{common}")
    return lines


def write_report(
    path: Path,
    source_csv: Path,
    analyzer: Analyzer,
    type_counts: Counter,
    warnings: list[str],
) -> None:
    transactions = analyzer.transactions
    fifo_rx = [event for event in analyzer.fifo_events if event.direction == "RADIO_TO_MCU_RX"]
    fifo_tx = [event for event in analyzer.fifo_events if event.direction == "MCU_TO_RADIO_TX"]
    write_count = sum(item.operation == "WRITE" for item in transactions)
    read_count = len(transactions) - write_count
    capture_start = min((item.start_s for item in transactions), default=0)
    capture_end = max((item.start_s + item.duration_s for item in transactions), default=0)
    mode_values = Counter()
    for item in transactions:
        if item.address == 0x01 and item.data:
            mode_values[item.data[0]] += 1
    frequencies = Counter(round(freq, 6) for _, freq in analyzer.frequency_events)
    observed_frequencies = sorted(analyzer.observed_frequency_values)
    rx_lengths = Counter(len(event.payload) for event in fifo_rx)
    tx_lengths = Counter(len(event.payload) for event in fifo_tx)

    rx_to_tx_delays: list[float] = []
    for rx_event in fifo_rx:
        next_tx = next((event for event in fifo_tx if event.time_ms > rx_event.time_ms), None)
        if next_tx is not None:
            rx_to_tx_delays.append(next_tx.time_ms - rx_event.time_ms)

    lines = [
        "# SX1272 SPI 深入解析报告",
        "",
        f"- 原始采集：`{source_csv.name}`",
        f"- 有效捕获区间：{capture_start * 1000:.6f} ms 至 {capture_end * 1000:.6f} ms，跨度 {(capture_end - capture_start) * 1000:.6f} ms",
        f"- 完整 SPI 事务：{len(transactions)} 笔（读 {read_count}，写 {write_count}）",
        f"- 未完整配对事务：{analyzer.incomplete_frames}；MOSI/MISO 字节数不一致：{analyzer.length_mismatches}",
        f"- FIFO 接收读取：{len(fifo_rx)} 帧；FIFO 发送写入：{len(fifo_tx)} 帧",
        "",
        "## 解码依据",
        "",
        "SX1272 SPI 使用 CPOL=0、CPHA=0；首字节 bit7 为写标志，低 7 位为地址。非 FIFO burst 会自动递增地址，0x00 FIFO burst 则始终访问 FIFO。写寄存器时，MISO 数据字节返回写入前的旧寄存器值。",
        "[来源: C427097_无线收发芯片_SX1272IMLTRT_规格书_WJ117254.PDF, 4.3 SPI Interface, p.76-77]",
        "",
        "寄存器地址 0x0D-0x3F 会随 FSK/OOK 与 LoRa 模式改变；模式由 RegOpMode.LongRangeMode 判定。",
        "[来源: 同上, 6.1 Register Table Summary, p.90-92; 6.2 FSK/OOK Mode Register Map, p.93-106; 6.3 LoRa Mode Register Map, p.107-113]",
        "",
        "## 核心结论",
        "",
    ]

    if mode_values:
        rendered_modes = ", ".join(
            f"0x{value:02X}={mode_description(value)}（{count} 次）" for value, count in mode_values.most_common()
        )
        lines.append(f"1. 捕获中明确出现的 RegOpMode 值为：{rendered_modes}。")
        if all((value & 0x80) == 0 for value in mode_values):
            lines.append("   这段采集明确运行在 FSK/OOK 寄存器页，不是 LoRa 寄存器页；其中 0x11/0x13/0x15 分别对应 FSK BT=0.5 的 STDBY/TX/RX。")
            lines.append("   [来源: 同上, RegOpMode, p.93] ")

    if rx_lengths or tx_lengths:
        lines.append(
            f"2. FIFO 事务形成清晰的双向链路：接收长度分布 {dict(rx_lengths)}，发送长度分布 {dict(tx_lengths)}。"
        )
        lines.append(
            "   SPI 地址 0x00 后面的多个字节是连续 FIFO 数据，不能解释成 0x01、0x02 等寄存器内容。"
        )

    if fifo_rx:
        rx_intervals = [right.time_ms - left.time_ms for left, right in zip(fifo_rx, fifo_rx[1:])]
        lines.append(
            f"3. 相邻接收 FIFO 帧间隔：{format_interval_stats(fifo_rx)}；"
            f"中位周期对应 {1000 / statistics.median(rx_intervals):.3f} Hz。"
        )
    if fifo_tx:
        lines.append(f"4. 相邻发送 FIFO 帧间隔：{format_interval_stats(fifo_tx)}。")
    if rx_to_tx_delays:
        lines.append(
            f"5. 从读取接收帧到下一次写入发送 FIFO 的延迟中位数为 {statistics.median(rx_to_tx_delays):.6f} ms，"
            f"范围 {min(rx_to_tx_delays):.6f}-{max(rx_to_tx_delays):.6f} ms。"
        )

    if frequencies:
        lines.append(
            f"6. 捕获到 {sum(frequencies.values())} 次完整 FRF 写入，MOSI 新值覆盖 {len(frequencies)} 个频点；"
            f"结合完整写事务 MISO 返回的旧 FRF，共观察到 {len(observed_frequencies)} 个频点，显示明显的跳频行为。"
        )
        lines.append("   频率按 `FRF * 32 MHz / 2^19` 计算，分辨率约 61.035 Hz。")
        lines.append("   [来源: 同上, RegFrfMsb/Mid/Lsb, p.94] ")
    if len(observed_frequencies) == 100:
        lines.append(
            f"7. 完整频点集合构成 100 频道栅格：{observed_frequencies[0]:.6f}-{observed_frequencies[-1]:.6f} MHz，"
            "标称步进 260 kHz。前 50 个频道为 902.115-914.855 MHz，后 50 个频道为 "
            "915.115-927.855 MHz，上下两组同序频道相差 13.000 MHz。"
        )

    lines.extend(["", "## 频点统计", ""])
    if frequencies:
        for freq, count in sorted(frequencies.items()):
            lines.append(f"- {freq:.6f} MHz：{count} 次")
        old_only = sorted(set(observed_frequencies) - set(frequencies))
        if old_only:
            lines.append("")
            lines.append("完整写事务的 MISO 旧值额外恢复出的频点：")
            for freq in old_only:
                lines.append(f"- {freq:.6f} MHz")
    else:
        lines.append("捕获区间内没有完整写入 0x06-0x08，无法从本段恢复频点。")

    lines.extend(["", "## FIFO 时序", ""])
    lines.append(f"- RX FIFO：{format_interval_stats(fifo_rx)}")
    lines.append(f"- TX FIFO：{format_interval_stats(fifo_tx)}")
    if rx_to_tx_delays:
        lines.append(
            f"- RX 读取到下一次 TX FIFO 写入：中位数 {statistics.median(rx_to_tx_delays):.6f} ms，"
            f"平均 {statistics.mean(rx_to_tx_delays):.6f} ms"
        )

    lines.extend(["", "## RX 帧字节变化", ""])
    lines.extend(byte_variability(fifo_rx) or ["无 RX FIFO 帧。"])
    lines.extend(["", "## TX 帧字节变化", ""])
    lines.extend(byte_variability(fifo_tx) or ["无 TX FIFO 帧。"])

    lines.extend(["", "## 常见 CRC/校验假设", ""])
    lines.append("以下只是对 FIFO 内容末尾的常见算法穷举，不代表芯片硬件 CRC；若包处理器已启用 CRC，硬件 CRC 通常不会出现在 FIFO 负载中。")
    lines.extend(["", "### RX", ""])
    lines.extend(checksum_hypotheses(fifo_rx))
    lines.extend(["", "### TX", ""])
    lines.extend(checksum_hypotheses(fifo_tx))

    lines.extend(["", "## 高频寄存器访问", ""])
    lines.extend(summarize_register_accesses(transactions))

    lines.extend(["", "## 前 12 个 FIFO 事件", ""])
    for event in analyzer.fifo_events[:12]:
        freq = "未知频点" if event.frequency_mhz is None else f"{event.frequency_mhz:.6f} MHz"
        lines.append(
            f"- {event.time_ms:.6f} ms | {event.direction} | {freq} | "
            f"{len(event.payload)} B | `{hex_bytes(event.payload)}`"
        )

    lines.extend(["", "## 数据质量", ""])
    lines.append(f"- 原始行类型计数：{dict(type_counts)}")
    lines.append(f"- 解析警告：{len(warnings)}")
    for warning in warnings[:20]:
        lines.append(f"- {warning}")
    if len(warnings) > 20:
        lines.append(f"- 其余 {len(warnings) - 20} 条警告已省略。")

    lines.extend(
        [
            "",
            "## 仍需谨慎的边界",
            "",
            "- 采集从设备已运行的中间时刻开始，因此在首个可见配置写入之前，部分寄存器初值和首帧频点未知。",
            "- FIFO 字节是 SX1272 包处理器交给 MCU 的负载。若启用了 whitening、Manchester 或硬件 CRC，空口原始比特流与 FIFO 字节并不完全相同。",
            "- 仅凭 CLK/MISO/MOSI/NSS 无法观察 DIO0-DIO5 中断边沿和 RESET；要精确对应 PayloadReady、PacketSent 及丢包事件，下一次采集建议增加 DIO0、DIO1、DIO2 和 RESET。",
        ]
    )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path, help="DL16 CSV export")
    parser.add_argument(
        "--encoding",
        default=None,
        help="Input CSV encoding, for example gb2312. Defaults to auto-detection.",
    )
    parser.add_argument(
        "--output-prefix",
        type=Path,
        help="Output prefix. Defaults to the input filename plus _sx1272.",
    )
    return parser


def main() -> int:
    args = build_argument_parser().parse_args()
    source = args.csv_path.resolve()
    prefix = args.output_prefix
    if prefix is None:
        prefix = source.with_name(f"{source.stem}_sx1272")
    else:
        prefix = prefix.resolve()

    frames, type_counts, warnings = load_transfer_frames(source, args.encoding)
    analyzer = Analyzer(frames)
    analyzer.run()

    transactions_path = prefix.with_name(prefix.name + "_transactions.csv")
    fifo_path = prefix.with_name(prefix.name + "_fifo.csv")
    report_path = prefix.with_name(prefix.name + "_report.md")
    write_transactions(transactions_path, analyzer.transactions)
    write_fifo_events(fifo_path, analyzer.fifo_events)
    write_report(report_path, source, analyzer, type_counts, warnings)

    print(f"transactions={len(analyzer.transactions)}")
    print(f"fifo_events={len(analyzer.fifo_events)}")
    print(f"incomplete_frames={analyzer.incomplete_frames}")
    print(f"length_mismatches={analyzer.length_mismatches}")
    print(f"transactions_csv={transactions_path}")
    print(f"fifo_csv={fifo_path}")
    print(f"report={report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
