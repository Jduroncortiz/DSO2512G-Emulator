# V10 FPGA Behavioural Acquisition State Machine (EMU-03)

Model implementation: [`src/dso_emu/fpga/v10_fpga.py`](../src/dso_emu/fpga/v10_fpga.py).
Evidence tags: **S** stock-binary fact · **R** reconstructed from R25-R1/stock · **I** inferred · **SIMPLIFIED** deliberate simplification.

## States

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> IDLE : CMD 0x01 (INIT) / CMD 0x08 (select 0x12 ch)
    IDLE --> ARMED : CMD 0x40 (START)
    ARMED --> TRIGGERED : Crossing found matching REG 0x05
    ARMED --> TRIGGERED : CMD 0x80 (FORCE trigger)
    IDLE --> TRIGGERED : CMD 0x80 (FORCE trigger, roll/auto)
    TRIGGERED --> DONE : CMD 0x10 (LATCH readout prep -> STATUS.b1=1)
    ARMED --> IDLE : CMD 0x02 (STOP)
    TRIGGERED --> IDLE : CMD 0x02 (STOP)
    DONE --> IDLE : CMD 0x01 / next capture cycle
```

## Key Registers

| Reg | Name | Tag | Role in EMU-03 |
|---|---|---|---|
| `0x01` | `CMD_STROBE` | S | `0x01` INIT · `0x02` STOP/REG2_A · `0x08` SEL_CH_MINMAX · `0x10` LATCH (sets `STATUS.b1`) · `0x40` START · `0x80` FORCE |
| `0x02` | `CTRL_CMD` | S | bit 4 `ch_sel` (selects CH1/CH2 for `0x12`), bit 3 `single`, bit 5 `burst`, bit 7 `toggle` |
| `0x03` | `CAP_START_ADDR` | S | Ring-buffer read start cursor for `0x8A` |
| `0x05` | `TRIGGER_CFG` | S/I | bit 17 `slope` (1=rising, 0=falling), bit 16 `src` (0=CH1, 1=CH2), `[15:8]` hi, `[7:0]` lo |
| `0x09` | `TRIGPOS` | S | Actual detected crossing index in the 16 KiB virtual ADC ring (`1024` on force trigger) |
| `0x0A` | `BURST_DATA` | S | `0x8A` burst readout streaming coherent samples from the captured ring buffer |
| `0x0F` | `STATUS` | S/I | **bit 0**: triggered (`acq_trig_tick`), **bit 1**: readout done (`acq_session.c:wait_done`) |
| `0x11` | `WAVE_DUTY_CTRL_TEST` | S | Link self-test word (`0x00123456`) |
| `0x12` | `SIG_MINMAX` | S/R | `(max_sample << 8) \| min_sample` computed from the selected channel's captured ring |

## Honest Scope & Simplifications

- **Coherent buffer capture**: When `CMD 0x40` or `CMD 0x80` fires, both 16 KiB channel rings are sampled deterministically from `DualChannelSignalLab` (or any attached `SignalSource`). Subsequent `0x8A` burst reads stream directly from those captured rings — no mid-burst regeneration.
- **No firmware decisions duplicated**: Firmware still executes `acq_trig_tick`, `acq_session_capture`, `acq_plan_make`, measurements (`RAW MIN/MAX/SUM/PP/F/D`, `STK PP/AVG/RMS`), and pixel-by-pixel LCD rendering itself.
- **Simplified timing**: Acquisition fill/trigger search executes instantaneously inside the SPI1 command strobe handler rather than simulating cycle-accurate ADC clocks.
