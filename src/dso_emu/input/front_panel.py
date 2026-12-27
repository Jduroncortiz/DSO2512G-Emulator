"""Virtual V10 front-panel 24-bit shift-chain & key matrix model.

Hardware contract from `DSO2512G-Firmware/v10_firmware/shared_f1c100s/src/keypad.c` & `keypad.h` (S):
- Shift chain: PD17 (`0x20000`) = DATA, PD18 (`0x40000`) = LATCH, PD19 (`0x80000`) = CLK.
- Low byte (`shift_word & 0xFF`) is the walking-zero column drive during key scan.
- Matrix rows: PD11 (`0x800`) = row 1, PD12 (`0x1000`) = row 2.
- Key code = 8*(row - 1) + (step + 2) => codes 2..17 (step 0..7 corresponds to bit `1 << step` driven LOW).
- PE11 (`0x800` on PE_DAT) is the modifier / probable power key (adds 0x40 to key events).

NOTE: Physical button labels for codes 2..17 are NOT finalized in public evidence;
all virtual keys expose raw identifiers (`K02`..`K17`, `PE11`) and are marked provisional.
"""

from __future__ import annotations

DATA_BIT = 0x20000   # PD17
LATCH_BIT = 0x40000  # PD18
CLK_BIT = 0x80000    # PD19
ROW1_BIT = 0x00800   # PD11
ROW2_BIT = 0x01000   # PD12
PE11_BIT = 0x00800   # PE11


class VirtualFrontPanel:
    """Connects virtual physical button presses to real emulated PD/PE GPIO lines."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.pressed_codes: set[int] = set()
        self.pe11_pressed: bool = False
        self._shift_reg: int = 0
        self.latched_word: int = 0
        self._prev_pd: int = 0
        self.latch_count: int = 0

    def set_key(self, code: int, pressed: bool) -> None:
        if not (2 <= code <= 17):
            raise ValueError(f"Key code must be in 2..17, got {code}")
        if pressed:
            self.pressed_codes.add(code)
        else:
            self.pressed_codes.discard(code)

    def set_pe11(self, pressed: bool) -> None:
        self.pe11_pressed = pressed

    def on_pd_write(self, val: int) -> None:
        prev = self._prev_pd
        self._prev_pd = val

        # Rising edge of PD19 (CLK): shift in PD17 (DATA), MSB first (per power/button doc)
        if (val & CLK_BIT) and not (prev & CLK_BIT):
            bit = 1 if (val & DATA_BIT) else 0
            self._shift_reg = ((self._shift_reg << 1) | bit) & 0xFFFFFF

        # Rising edge of PD18 (LATCH): commit 24-bit shift word
        if (val & LATCH_BIT) and not (prev & LATCH_BIT):
            self.latched_word = self._shift_reg
            self.latch_count += 1

    def pd_row_bits(self) -> int:
        """Compute active PD11/PD12 row bits based on pressed keys and walking-zero columns.

        `fe_shift_out()` shifts LOW BYTE FIRST (MSB first within each byte), then byte 1, then byte 2.
        After 24 shifts, the column-drive byte sits in bits `[23:16]` of `latched_word`.
        """
        if not self.pressed_codes:
            return 0
        col_byte = (self.latched_word >> 16) & 0xFF
        rows = 0
        for code in self.pressed_codes:
            row = 1 if code <= 9 else 2
            step = code - 2 if row == 1 else code - 10  # 0..7
            # Idle scan checks `kp_any()` when col_byte == 0; walking-zero checks bit `step` == 0
            if col_byte == 0 or ((col_byte & (1 << step)) == 0):
                rows |= ROW1_BIT if row == 1 else ROW2_BIT
        return rows

    def pe_bits(self) -> int:
        return PE11_BIT if self.pe11_pressed else 0
