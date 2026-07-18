##
## BlackSheep SX1272/SX1273 protocol decoder for ATK-Logic.
##
## This file is part of the libsigrokdecode decoder collection and is
## distributed under the GNU General Public License version 3 or later.
##

import sigrokdecode as srd
from collections import deque
from statistics import median


FSK_NAMES = {
    0x00: 'RegFifo', 0x01: 'RegOpMode', 0x02: 'RegBitrateMsb',
    0x03: 'RegBitrateLsb', 0x04: 'RegFdevMsb', 0x05: 'RegFdevLsb',
    0x06: 'RegFrfMsb', 0x07: 'RegFrfMid', 0x08: 'RegFrfLsb',
    0x09: 'RegPaConfig', 0x0A: 'RegPaRamp', 0x0B: 'RegOcp',
    0x0C: 'RegLna', 0x0D: 'RegRxConfig', 0x0E: 'RegRssiConfig',
    0x0F: 'RegRssiCollision', 0x10: 'RegRssiThresh', 0x11: 'RegRssiValue',
    0x12: 'RegRxBw', 0x13: 'RegAfcBw', 0x14: 'RegOokPeak',
    0x15: 'RegOokFix', 0x16: 'RegOokAvg', 0x1A: 'RegAfcFei',
    0x1B: 'RegAfcMsb', 0x1C: 'RegAfcLsb', 0x1D: 'RegFeiMsb',
    0x1E: 'RegFeiLsb', 0x1F: 'RegPreambleDetect', 0x20: 'RegRxTimeout1',
    0x21: 'RegRxTimeout2', 0x22: 'RegRxTimeout3', 0x23: 'RegRxDelay',
    0x24: 'RegOsc', 0x25: 'RegPreambleMsb', 0x26: 'RegPreambleLsb',
    0x27: 'RegSyncConfig', 0x28: 'RegSyncValue1', 0x29: 'RegSyncValue2',
    0x2A: 'RegSyncValue3', 0x2B: 'RegSyncValue4', 0x2C: 'RegSyncValue5',
    0x2D: 'RegSyncValue6', 0x2E: 'RegSyncValue7', 0x2F: 'RegSyncValue8',
    0x30: 'RegPacketConfig1', 0x31: 'RegPacketConfig2',
    0x32: 'RegPayloadLength', 0x33: 'RegNodeAdrs',
    0x34: 'RegBroadcastAdrs', 0x35: 'RegFifoThresh',
    0x36: 'RegSeqConfig1', 0x37: 'RegSeqConfig2', 0x38: 'RegTimerResol',
    0x39: 'RegTimer1Coef', 0x3A: 'RegTimer2Coef', 0x3B: 'RegImageCal',
    0x3C: 'RegTemp', 0x3D: 'RegLowBat', 0x3E: 'RegIrqFlags1',
    0x3F: 'RegIrqFlags2', 0x40: 'RegDioMapping1',
    0x41: 'RegDioMapping2', 0x42: 'RegVersion', 0x4B: 'RegPllHop',
    0x58: 'RegTcxo', 0x5A: 'RegPaDac', 0x5C: 'RegPll',
    0x5E: 'RegPllLowPn', 0x63: 'RegPaManual',
    0x6C: 'RegFormerTemp', 0x70: 'RegBitrateFrac',
}

LORA_NAMES = {
    0x00: 'RegFifo', 0x01: 'RegOpMode', 0x06: 'RegFrfMsb',
    0x07: 'RegFrfMid', 0x08: 'RegFrfLsb', 0x09: 'RegPaConfig',
    0x0A: 'RegPaRamp', 0x0B: 'RegOcp', 0x0C: 'RegLna',
    0x0D: 'RegFifoAddrPtr', 0x0E: 'RegFifoTxBaseAddr',
    0x0F: 'RegFifoRxBaseAddr', 0x10: 'RegFifoRxCurrentAddr',
    0x11: 'RegIrqFlagsMask', 0x12: 'RegIrqFlags', 0x13: 'RegRxNbBytes',
    0x18: 'RegModemStat', 0x19: 'RegPktSnrValue',
    0x1A: 'RegPktRssiValue', 0x1B: 'RegRssiValue',
    0x1C: 'RegHopChannel', 0x1D: 'RegModemConfig1',
    0x1E: 'RegModemConfig2', 0x1F: 'RegSymbTimeoutLsb',
    0x20: 'RegPreambleMsb', 0x21: 'RegPreambleLsb',
    0x22: 'RegPayloadLength', 0x23: 'RegMaxPayloadLength',
    0x24: 'RegHopPeriod', 0x25: 'RegFifoRxByteAddr',
    0x28: 'RegFeiMsb', 0x29: 'RegFeiMid', 0x2A: 'RegFeiLsb',
    0x2C: 'RegRssiWideband', 0x31: 'RegDetectOptimize',
    0x33: 'RegInvertIQ', 0x37: 'RegDetectionThreshold',
    0x39: 'RegSyncWord', 0x3B: 'RegInvertIQ2',
    0x3D: 'RegChirpFilter', 0x40: 'RegDioMapping1',
    0x41: 'RegDioMapping2', 0x42: 'RegVersion', 0x5A: 'RegPaDac',
}

FSK_MODES = ('SLEEP', 'STDBY', 'FSTX', 'TX', 'FSRX', 'RX', 'RES6', 'RES7')
LORA_MODES = ('SLEEP', 'STDBY', 'FSTX', 'TX', 'FSRX', 'RXCONT', 'RXSINGLE', 'CAD')

# Register banks follow the SX1272 map used by CRSF_RevEng/SPIlog. These
# addresses remain common while the other addresses are banked by LongRangeMode.
SHARED_REGISTERS = {
    0x00, 0x01, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C,
    0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x4B, 0x58,
    0x5A, 0x5C, 0x5E, 0x63, 0x6C, 0x70,
}

RANGE_PROFILES = (
    ('far', 4.0),
    ('medium', 50.0),
    ('near', 150.0),
)


def hbytes(values):
    return ' '.join('%02X' % value for value in values)


def mode_text(value):
    if value is None:
        return 'unknown'
    if value & 0x80:
        return 'LoRa ' + LORA_MODES[value & 7]
    modulation = ('FSK', 'OOK', 'reserved', 'reserved')[(value >> 5) & 3]
    shaping = ('none', 'BT=1.0', 'BT=0.5', 'BT=0.3')[(value >> 3) & 3]
    return '%s %s %s' % (modulation, FSK_MODES[value & 7], shaping)


def touches(start, length, register):
    return start <= register < start + length


def fsk_bandwidth(fxosc, value):
    mantissa = (16, 20, 24, 0)[(value >> 3) & 3]
    exponent = value & 7
    if not mantissa:
        return None
    return float(fxosc) / (mantissa * (1 << (exponent + 2)))


class Decoder(srd.Decoder):
    api_version = 3
    id = 'sx1272'
    name = 'BlackSheep SX1272'
    longname = 'BlackSheep SX1272/SX1273 register and hopping analysis'
    desc = 'Decodes register accesses, FIFO traffic, radio modes, and channel hopping.'
    license = 'gplv3+'
    inputs = ['spi']
    outputs = ['sx1272']
    tags = ['IC', 'Wireless/RF']
    options = (
        {'id': 'fxosc', 'desc': 'Crystal frequency (Hz)', 'default': 32000000},
        {'id': 'channel_base_hz', 'desc': 'Channel 0 frequency (Hz)', 'default': 902114990},
        {'id': 'channel_spacing_hz', 'desc': 'Channel spacing (Hz)', 'default': 260000},
        {'id': 'channel_count', 'desc': 'Channel count', 'default': 100},
    )
    annotations = (
        ('operation', 'SPI operation'),
        ('register', 'Register access'),
        ('detail', 'Decoded fields'),
        ('frequency', 'RF frequency/channel'),
        ('fifo', 'FIFO payload'),
        ('warning', 'Warning'),
        ('profile', 'BlackSheep range/RF profile'),
    )
    annotation_rows = (
        ('operations', 'Operations', (0,)),
        ('registers', 'Registers', (1,)),
        ('details', 'Decoded fields', (2,)),
        ('frequencies', 'Frequency/channel', (3,)),
        ('fifo-data', 'FIFO', (4,)),
        ('warnings', 'Warnings', (5,)),
        ('profiles', 'Range/RF profile', (6,)),
    )

    def __init__(self):
        self.reset()

    def reset(self):
        self.opmode = None
        self.regs_fsk = {}
        self.regs_lora = {}
        self.regs = self.regs_fsk
        self.payload_lengths = {False: None, True: None}
        self.samplerate = None
        self.range_profile = 'unknown'
        self.profile_rate_hz = None
        self.profile_period_ms = None
        self.profile_key = ''
        self.last_profile_announcement = None
        self.last_fifo_sample = {'TX': None, 'RX': None}
        self.fifo_periods = {
            'TX': deque(maxlen=7),
            'RX': deque(maxlen=7),
        }

    def start(self):
        self.out_ann = self.register(srd.OUTPUT_ANN)
        self.out_python = self.register(srd.OUTPUT_PYTHON)

    def metadata(self, key, value):
        if key == srd.SRD_CONF_SAMPLERATE:
            self.samplerate = value

    def put_ann(self, ss, es, ann, text, short=None):
        texts = [text]
        if short and short != text:
            texts.append(short)
        self.put(ss, es, self.out_ann, [ann, texts])

    def reg_name(self, address, is_lora):
        names = LORA_NAMES if is_lora else FSK_NAMES
        return names.get(address, 'Reg0x%02X' % address)

    def channel_for_frequency(self, frequency):
        spacing = int(self.options['channel_spacing_hz'])
        if spacing <= 0:
            return None
        channel = int(round((frequency - int(self.options['channel_base_hz'])) / float(spacing)))
        count = int(self.options['channel_count'])
        expected = int(self.options['channel_base_hz']) + channel * spacing
        if channel < 0 or channel >= count or abs(frequency - expected) > spacing / 4.0:
            return None
        return channel

    def regs_for(self, is_lora):
        return self.regs_lora if is_lora else self.regs_fsk

    @staticmethod
    def register_hex(regs, address, width=2):
        value = regs.get(address)
        return '--' if value is None else ('%0*X' % (width, value))

    def profile_fingerprint(self):
        is_lora = bool(self.opmode & 0x80) if self.opmode is not None else False
        regs = self.regs_for(is_lora)
        opbase = (self.opmode & 0xF8) if self.opmode is not None else 0
        if is_lora:
            if not all(register in regs for register in (0x1D, 0x1E)):
                return ''
            return 'LORA-op%02X-mc1%s-mc2%s-sync%s' % (
                opbase,
                self.register_hex(regs, 0x1D),
                self.register_hex(regs, 0x1E),
                self.register_hex(regs, 0x39),
            )

        required = (0x02, 0x03, 0x04, 0x05, 0x12)
        if not all(register in regs for register in required):
            return ''
        sync = ''.join(self.register_hex(regs, address) for address in range(0x28, 0x30))
        return 'FSK-op%02X-br%s%s.%X-fd%s%s-rb%s-ab%s-sc%s-sv%s-pc%s%s' % (
            opbase,
            self.register_hex(regs, 0x02),
            self.register_hex(regs, 0x03),
            regs.get(0x70, 0) & 0x0F,
            self.register_hex(regs, 0x04),
            self.register_hex(regs, 0x05),
            self.register_hex(regs, 0x12),
            self.register_hex(regs, 0x13),
            self.register_hex(regs, 0x27),
            sync,
            self.register_hex(regs, 0x30),
            self.register_hex(regs, 0x31),
        )

    def profile_config_text(self):
        is_lora = bool(self.opmode & 0x80) if self.opmode is not None else False
        regs = self.regs_for(is_lora)
        if is_lora:
            return 'bank=lora,op=0x%02X,modem1=0x%s,modem2=0x%s,sync=0x%s' % (
                self.opmode or 0,
                self.register_hex(regs, 0x1D),
                self.register_hex(regs, 0x1E),
                self.register_hex(regs, 0x39),
            )

        bitrate = None
        if 0x02 in regs and 0x03 in regs:
            divisor = (regs[0x02] << 8) | regs[0x03]
            divisor += (regs.get(0x70, 0) & 0x0F) / 16.0
            if divisor:
                bitrate = int(self.options['fxosc']) / divisor / 1000.0
        fdev = None
        if 0x04 in regs and 0x05 in regs:
            fdev_raw = ((regs[0x04] & 0x3F) << 8) | regs[0x05]
            fdev = fdev_raw * float(int(self.options['fxosc'])) / (1 << 19) / 1000.0
        bandwidth = fsk_bandwidth(int(self.options['fxosc']), regs[0x12]) if 0x12 in regs else None
        return ('bank=fsk,op=0x%02X,bitrate=%s,Fdev=%s,RxBw=%s,raw-br=0x%s%s.%X,'
                'raw-fdev=0x%s%s,raw-rxbw=0x%s,raw-afcbw=0x%s') % (
            self.opmode or 0,
            '?' if bitrate is None else '%.3fkbps' % bitrate,
            '?' if fdev is None else '%.3fkHz' % fdev,
            '?' if bandwidth is None else '%.3fkHz' % (bandwidth / 1000.0),
            self.register_hex(regs, 0x02),
            self.register_hex(regs, 0x03),
            regs.get(0x70, 0) & 0x0F,
            self.register_hex(regs, 0x04),
            self.register_hex(regs, 0x05),
            self.register_hex(regs, 0x12),
            self.register_hex(regs, 0x13),
        )

    def profile_annotation(self):
        rate = '?' if self.profile_rate_hz is None else '%.3f Hz' % self.profile_rate_hz
        period = '?' if self.profile_period_ms is None else '%.3f ms' % self.profile_period_ms
        key = self.profile_key or 'unclassified'
        return 'PROFILE %s | rate=%s | period=%s | key=%s | config=%s' % (
            self.range_profile, rate, period, key, self.profile_config_text())

    def reset_profile_timing(self):
        self.profile_rate_hz = None
        self.profile_period_ms = None
        self.last_fifo_sample = {'TX': None, 'RX': None}
        self.fifo_periods['TX'].clear()
        self.fifo_periods['RX'].clear()

    def update_profile_fingerprint(self):
        fingerprint = self.profile_fingerprint()
        if not fingerprint or fingerprint == self.profile_key:
            return None
        self.profile_key = fingerprint
        self.range_profile = 'unknown'
        self.reset_profile_timing()
        signature = ('unknown', self.profile_key)
        if signature == self.last_profile_announcement:
            return None
        self.last_profile_announcement = signature
        return self.profile_annotation()

    @staticmethod
    def classify_profile(rate_hz):
        profile, expected_rate = min(
            RANGE_PROFILES, key=lambda item: abs(rate_hz - item[1]) / item[1])
        if abs(rate_hz - expected_rate) / expected_rate <= 0.40:
            return profile
        return 'unknown'

    def observe_fifo_period(self, direction, sample):
        if not self.samplerate:
            return None
        previous = self.last_fifo_sample[direction]
        self.last_fifo_sample[direction] = sample
        if previous is None or sample <= previous:
            return None
        period_s = (sample - previous) / float(self.samplerate)
        if period_s < 0.002 or period_s > 0.5:
            self.fifo_periods[direction].clear()
            return None
        periods = self.fifo_periods[direction]
        periods.append(period_s)
        if len(periods) < 3:
            return None
        period_median = median(periods)
        if (max(periods) - min(periods)) / period_median > 0.35:
            return None
        rate_hz = 1.0 / period_median
        profile = self.classify_profile(rate_hz)
        if profile == 'unknown':
            return None
        signature = (profile, self.profile_key)
        self.range_profile = profile
        self.profile_rate_hz = rate_hz
        self.profile_period_ms = period_median * 1000.0
        if signature == self.last_profile_announcement:
            return None
        self.last_profile_announcement = signature
        return self.profile_annotation()

    def update_registers(self, address, values, is_lora):
        if address == 0x00:
            return
        bank_is_lora = is_lora
        for offset, value in enumerate(values):
            register = (address + offset) & 0x7f
            if register in SHARED_REGISTERS:
                self.regs_fsk[register] = value
                self.regs_lora[register] = value
            else:
                self.regs_for(bank_is_lora)[register] = value
            if register == 0x01:
                bank_is_lora = bool(value & 0x80)

    def register_annotation(self, address, values, old_values, write, is_lora):
        entries = []
        for offset, value in enumerate(values):
            register = (address + offset) & 0x7f
            name = self.reg_name(register, is_lora)
            if write and offset < len(old_values):
                entries.append('0x%02X %s: %02X -> %02X' %
                               (register, name, old_values[offset], value))
            else:
                entries.append('0x%02X %s: %02X' % (register, name, value))
        return '; '.join(entries)

    def decode_common(self, address, values, write, details):
        length = len(values)
        fxosc = int(self.options['fxosc'])

        if touches(address, length, 0x09):
            value = self.regs[0x09]
            high_power = self.regs.get(0x5A) == 0x87 and bool(value & 0x80)
            base = 5 if high_power else (2 if value & 0x80 else -1)
            details.append('PA=%s, Pout~%d dBm' %
                           ('PA_BOOST' if value & 0x80 else 'RFO', base + (value & 15)))
        if touches(address, length, 0x0A):
            ramp_us = (3400, 2000, 1000, 500, 250, 125, 100, 62,
                       50, 40, 31, 25, 20, 15, 12, 10)[self.regs[0x0A] & 15]
            details.append('PA ramp=%s us' % ramp_us)
        if touches(address, length, 0x0B):
            value = self.regs[0x0B]
            if value & 0x20:
                trim = value & 0x1f
                current = 45 + 5 * trim if trim <= 15 else -30 + 10 * trim
                details.append('OCP=on, limit=%d mA' % current)
            else:
                details.append('OCP=off')
        if touches(address, length, 0x0C):
            gain = self.regs[0x0C] >> 5
            details.append('LNA gain=%s' % ('AGC' if gain == 0 else 'G%d' % gain))
        if write and touches(address, length, 0x08) and all(reg in self.regs for reg in (6, 7, 8)):
            frf = (self.regs[6] << 16) | (self.regs[7] << 8) | self.regs[8]
            frequency = frf * float(fxosc) / (1 << 19)
            channel = self.channel_for_frequency(frequency)
            channel_text = 'CH%03d' % channel if channel is not None else 'CH?'
            text = '%s | %.6f MHz | FRF=0x%06X | %s | PROFILE=%s | KEY=%s' % (
                channel_text, frequency / 1e6, frf, mode_text(self.opmode),
                self.range_profile, self.profile_key or 'unclassified')
            self.put_ann(self.ss, self.es, 3, text, channel_text)
            details.append('frequency %.6f MHz (%s)' % (frequency / 1e6, channel_text))
            return {
                'frf': frf,
                'frequency_hz': frequency,
                'channel': channel,
            }
        return None

    def decode_fsk(self, address, values, write, details):
        length = len(values)
        fxosc = int(self.options['fxosc'])
        if any(touches(address, length, register) for register in (0x02, 0x03, 0x70)):
            if 0x02 in self.regs and 0x03 in self.regs:
                divisor = (self.regs[0x02] << 8) | self.regs[0x03]
                divisor += (self.regs.get(0x70, 0) & 0x0f) / 16.0
                if divisor:
                    details.append('bitrate=%.3f kbps' % (fxosc / divisor / 1000.0))
        if touches(address, length, 0x05) and 0x04 in self.regs:
            fdev = ((self.regs[0x04] << 8) | self.regs[0x05]) * float(fxosc) / (1 << 19)
            details.append('Fdev=%.3f kHz' % (fdev / 1000.0))
        if touches(address, length, 0x11) and not write:
            details.append('RSSI=%.1f dBm' % (-self.regs[0x11] / 2.0))
        for register, label in ((0x12, 'RX BW'), (0x13, 'AFC BW')):
            if touches(address, length, register):
                bandwidth = fsk_bandwidth(fxosc, self.regs[register])
                details.append('%s=%s' %
                               (label, 'reserved' if bandwidth is None else '%.3f kHz' % (bandwidth / 1000.0)))
        if touches(address, length, 0x25) or touches(address, length, 0x26):
            if 0x25 in self.regs and 0x26 in self.regs:
                details.append('preamble=%d bytes' % ((self.regs[0x25] << 8) | self.regs[0x26]))
        if touches(address, length, 0x27):
            value = self.regs[0x27]
            details.append('sync=%s, size=%d, tolerance=%d' %
                           ('on' if value & 0x10 else 'off', ((value >> 3) & 7) + 1, value & 7))
        if touches(address, length, 0x30):
            value = self.regs[0x30]
            details.append('packet=%s, DC-free=%s, CRC=%s, address-filter=%d' % (
                'variable' if value & 0x80 else 'fixed',
                ('none', 'Manchester', 'whitening', 'reserved')[(value >> 5) & 3],
                'on' if value & 0x10 else 'off', (value >> 1) & 3))
        if touches(address, length, 0x31):
            details.append('data-mode=%s' % ('packet' if self.regs[0x31] & 0x40 else 'continuous'))
        if touches(address, length, 0x32):
            self.payload_lengths[False] = ((self.regs.get(0x31, 0) & 7) << 8) | self.regs[0x32]
            details.append('payload-length=%d' % self.payload_lengths[False])
        if touches(address, length, 0x35):
            value = self.regs[0x35]
            details.append('FIFO threshold=%d, TX start=%s' %
                           (value & 0x3f, 'not-empty' if value & 0x80 else 'threshold'))
        if not write and (touches(address, length, 0x3E) or touches(address, length, 0x3F)):
            flags = []
            if self.regs.get(0x3E, 0) & 0x80: flags.append('ModeReady')
            if self.regs.get(0x3E, 0) & 0x40: flags.append('RxReady')
            if self.regs.get(0x3E, 0) & 0x20: flags.append('TxReady')
            if self.regs.get(0x3E, 0) & 0x10: flags.append('PllLock')
            if self.regs.get(0x3E, 0) & 0x08: flags.append('Rssi')
            if self.regs.get(0x3E, 0) & 0x04: flags.append('Timeout')
            if self.regs.get(0x3E, 0) & 0x02: flags.append('PreambleDetect')
            if self.regs.get(0x3E, 0) & 0x01: flags.append('SyncAddressMatch')
            if self.regs.get(0x3F, 0) & 0x40: flags.append('FifoLevel')
            if self.regs.get(0x3F, 0) & 0x20: flags.append('FifoOverrun')
            if self.regs.get(0x3F, 0) & 0x10: flags.append('PacketSent')
            if self.regs.get(0x3F, 0) & 0x08: flags.append('PayloadReady')
            if self.regs.get(0x3F, 0) & 0x04: flags.append('CrcOk')
            if self.regs.get(0x3F, 0) & 0x02: flags.append('LowBat')
            details.append('IRQ=%s' % (','.join(flags) if flags else 'none'))
        if touches(address, length, 0x42):
            details.append('silicon-version=0x%02X' % self.regs[0x42])

    def decode_lora(self, address, values, write, details):
        length = len(values)
        if touches(address, length, 0x12) and not write:
            value = self.regs[0x12]
            flags = ('RxTimeout', 'RxDone', 'PayloadCrcError', 'ValidHeader',
                     'TxDone', 'CadDone', 'FhssChangeChannel', 'CadDetected')
            active = [flags[bit] for bit in range(8) if value & (1 << (7 - bit))]
            details.append('LoRa IRQ=%s' % (','.join(active) if active else 'none'))
        if touches(address, length, 0x19) and not write:
            value = self.regs[0x19]
            if value & 0x80:
                value -= 256
            details.append('packet SNR=%.2f dB' % (value / 4.0))
        if touches(address, length, 0x1A) and not write:
            details.append('packet RSSI~%d dBm' % (-139 + self.regs[0x1A]))
        if touches(address, length, 0x1D):
            value = self.regs[0x1D]
            bw = (125, 250, 500, 0)[(value >> 6) & 3]
            details.append('LoRa BW=%s kHz, CR=4/%d, header=%s' %
                           (bw or 'reserved', ((value >> 3) & 7) + 4,
                            'implicit' if value & 0x04 else 'explicit'))
        if touches(address, length, 0x1E):
            value = self.regs[0x1E]
            details.append('LoRa SF=%d, CRC=%s' %
                           ((value >> 4) & 15, 'on' if value & 0x04 else 'off'))
        if touches(address, length, 0x20) or touches(address, length, 0x21):
            if 0x20 in self.regs and 0x21 in self.regs:
                details.append('preamble=%d symbols' % ((self.regs[0x20] << 8) | self.regs[0x21]))
        if touches(address, length, 0x22):
            self.payload_lengths[True] = self.regs[0x22]
            details.append('payload-length=%d' % self.payload_lengths[True])
        if touches(address, length, 0x24):
            details.append('hop-period=%d symbols' % self.regs[0x24])
        if touches(address, length, 0x39):
            details.append('sync-word=0x%02X' % self.regs[0x39])

    def decode(self, ss, es, data):
        if not data or data[0] != 'TRANSFER':
            return
        mosi_items, miso_items = data[1], data[2]
        mosi = [item.val for item in mosi_items] if mosi_items else []
        miso = [item.val for item in miso_items] if miso_items else []
        if not mosi:
            return

        self.ss, self.es = ss, es
        write = bool(mosi[0] & 0x80)
        address = mosi[0] & 0x7f
        operation = 'WRITE' if write else 'READ'
        values = mosi[1:] if write else miso[1:]
        old_values = miso[1:] if write else []
        warning = None
        if not values:
            warning = 'Address phase without data'

        before = self.opmode
        is_lora = bool(before & 0x80) if before is not None else False
        self.regs = self.regs_for(is_lora)
        self.put_ann(ss, es, 0, '%s 0x%02X, %d byte(s)' %
                     (operation, address, len(values)), '%s %02X' % (operation[0], address))

        if address == 0x00:
            direction = 'TX FIFO' if write else 'RX FIFO'
            fifo_text = '%s %d B: %s' % (direction, len(values), hbytes(values))
            self.put_ann(ss, es, 4, fifo_text, '%s %d B' % (direction, len(values)))
            payload_length = self.payload_lengths[is_lora]
            if payload_length is not None and len(values) != payload_length:
                warning = ('FIFO length %d, configured payload length %d' %
                           (len(values), payload_length))
            register_text = '%s: %s' % (self.reg_name(address, is_lora), hbytes(values))
            profile_text = self.observe_fifo_period('TX' if write else 'RX', ss)
        else:
            register_text = self.register_annotation(address, values, old_values, write, is_lora)
            self.update_registers(address, values, is_lora)
            profile_text = None
        if register_text:
            self.put_ann(ss, es, 1, register_text, self.reg_name(address, is_lora))

        details = []
        if address != 0x00 and touches(address, len(values), 0x01):
            after = self.regs_fsk[0x01]
            if before != after:
                details.append('mode %s -> %s' % (mode_text(before), mode_text(after)))
            else:
                details.append('mode=%s' % mode_text(after))
            self.opmode = after
            is_lora = bool(after & 0x80)
            self.regs = self.regs_for(is_lora)

        fingerprint_text = self.update_profile_fingerprint()
        if fingerprint_text:
            self.put_ann(ss, es, 6, fingerprint_text, 'PROFILE ' + self.range_profile)
        if profile_text:
            self.put_ann(ss, es, 6, profile_text, 'PROFILE ' + self.range_profile)

        frequency_event = None
        if address != 0x00 and values:
            frequency_event = self.decode_common(address, values, write, details)
            if is_lora:
                self.decode_lora(address, values, write, details)
            else:
                self.decode_fsk(address, values, write, details)

        if details:
            self.put_ann(ss, es, 2, '; '.join(details), details[0])
        if warning:
            self.put_ann(ss, es, 5, warning)
        self.put(ss, es, self.out_python, {
            'operation': operation,
            'address': address,
            'register': self.reg_name(address, is_lora),
            'values': values,
            'old_values': old_values,
            'mode': mode_text(self.opmode),
            'register_bank': 'lora' if is_lora else 'fsk',
            'range_profile': self.range_profile,
            'profile_rate_hz': self.profile_rate_hz,
            'profile_key': self.profile_key,
            'details': details,
            'frequency': frequency_event,
            'warning': warning,
        })
