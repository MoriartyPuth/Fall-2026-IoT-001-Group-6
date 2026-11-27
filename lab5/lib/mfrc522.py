# mfrc522.py - Minimal MicroPython driver for the RFID-RC522 (MFRC522) reader
# Only what Lab 5 needs: detect a card and read its UID.
# Usage (same API as the classroom driver):
#   rdr = MFRC522(spi=spi, gpioRst=Pin(22), gpioCs=Pin(16))
#   stat, _ = rdr.request(rdr.REQIDL)
#   stat, raw_uid = rdr.anticoll()   # 4 UID bytes + 1 check byte

import time
from machine import Pin

# MFRC522 registers
_CommandReg = 0x01
_ComIEnReg = 0x02
_ComIrqReg = 0x04
_ErrorReg = 0x06
_FIFODataReg = 0x09
_FIFOLevelReg = 0x0A
_ControlReg = 0x0C
_BitFramingReg = 0x0D
_ModeReg = 0x11
_TxControlReg = 0x14
_TxASKReg = 0x15
_TModeReg = 0x2A
_TPrescalerReg = 0x2B
_TReloadRegH = 0x2C
_TReloadRegL = 0x2D

# MFRC522 commands
_CMD_IDLE = 0x00
_CMD_TRANSCEIVE = 0x0C
_CMD_SOFTRESET = 0x0F

# PICC commands
REQIDL = 0x26   # wake cards in IDLE state
REQALL = 0x52   # wake all cards
_ANTICOLL = 0x93


class MFRC522:
    OK = 0
    NOTAGERR = 1
    ERR = 2
    REQIDL = 0x26
    REQALL = 0x52

    def __init__(self, spi, gpioRst, gpioCs):
        self.spi = spi
        self.cs = gpioCs
        self.rst = gpioRst
        self.cs.init(Pin.OUT, value=1)
        self.rst.init(Pin.OUT, value=0)
        time.sleep_ms(50)
        self.rst.value(1)
        time.sleep_ms(50)
        self.init()

    # ---------- low-level register access ----------
    def _wreg(self, reg, val):
        self.cs.value(0)
        self.spi.write(bytes(((reg << 1) & 0x7E, val & 0xFF)))
        self.cs.value(1)

    def _rreg(self, reg):
        self.cs.value(0)
        self.spi.write(bytes((((reg << 1) & 0x7E) | 0x80,)))
        val = self.spi.read(1)
        self.cs.value(1)
        return val[0]

    def _sflags(self, reg, mask):
        self._wreg(reg, self._rreg(reg) | mask)

    def _cflags(self, reg, mask):
        self._wreg(reg, self._rreg(reg) & (~mask & 0xFF))

    # ---------- setup ----------
    def init(self):
        self._wreg(_CommandReg, _CMD_SOFTRESET)
        time.sleep_ms(50)
        self._wreg(_TModeReg, 0x8D)
        self._wreg(_TPrescalerReg, 0x3E)
        self._wreg(_TReloadRegL, 30)
        self._wreg(_TReloadRegH, 0)
        self._wreg(_TxASKReg, 0x40)
        self._wreg(_ModeReg, 0x3D)
        self._sflags(_TxControlReg, 0x03)   # antenna on

    def version(self):
        """0x91 or 0x92 = genuine chip, 0x88/0x12 = common clones. 0x00/0xFF = wiring problem."""
        return self._rreg(0x37)

    # ---------- talk to the card ----------
    def _tocard(self, cmd, send):
        recv = []
        bits = 0
        stat = self.ERR
        irq_en = 0x77
        wait_irq = 0x30

        self._wreg(_ComIEnReg, irq_en | 0x80)
        self._cflags(_ComIrqReg, 0x80)
        self._sflags(_FIFOLevelReg, 0x80)       # flush FIFO
        self._wreg(_CommandReg, _CMD_IDLE)
        for b in send:
            self._wreg(_FIFODataReg, b)
        self._wreg(_CommandReg, cmd)
        if cmd == _CMD_TRANSCEIVE:
            self._sflags(_BitFramingReg, 0x80)  # StartSend

        i = 2000
        while True:
            n = self._rreg(_ComIrqReg)
            i -= 1
            if i == 0 or (n & 0x01) or (n & wait_irq):
                break
        self._cflags(_BitFramingReg, 0x80)

        if i != 0:
            if (self._rreg(_ErrorReg) & 0x1B) == 0x00:
                stat = self.OK
                if n & irq_en & 0x01:
                    stat = self.NOTAGERR
                elif cmd == _CMD_TRANSCEIVE:
                    n = self._rreg(_FIFOLevelReg)
                    last_bits = self._rreg(_ControlReg) & 0x07
                    bits = (n - 1) * 8 + last_bits if last_bits else n * 8
                    n = max(1, min(n, 16))
                    for _ in range(n):
                        recv.append(self._rreg(_FIFODataReg))
        return stat, recv, bits

    def request(self, mode=REQIDL):
        self._wreg(_BitFramingReg, 0x07)
        stat, _, bits = self._tocard(_CMD_TRANSCEIVE, [mode])
        if stat != self.OK or bits != 0x10:
            stat = self.ERR
        return stat, bits

    def anticoll(self):
        self._wreg(_BitFramingReg, 0x00)
        stat, recv, _ = self._tocard(_CMD_TRANSCEIVE, [_ANTICOLL, 0x20])
        if stat == self.OK:
            if len(recv) == 5:
                chk = 0
                for i in range(4):
                    chk ^= recv[i]
                if chk != recv[4]:
                    stat = self.ERR
            else:
                stat = self.ERR
        return stat, recv

    def read_uid(self):
        """Return the card UID as an uppercase hex string like 'A1B2C3D4', or None."""
        stat, _ = self.request(REQIDL)
        if stat != self.OK:
            return None
        stat, raw = self.anticoll()
        if stat != self.OK:
            return None
        return "".join("{:02X}".format(b) for b in raw[:4])
