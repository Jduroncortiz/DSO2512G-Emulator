# Discrete Measurement Characterization Update (EMU-04-R1)

This note completes the RMS comparison requested in EMU-04-R1 using the **actual live `#SET?` and `#MEAS` replies** received over virtual USB (`0x01C13000`) from unmodified R25-R1.

## Live R25-R1 Replies (Sine Input: `128 + 64 * sin(2π * 4 * i / 1000)`)

- `#SET?`: `A_VDIV_UV=500000`, `A_POS=-40`, `A_PROBE_X=10` (so tip-referred scale = `5.0 V/div`, `lr = 20,000 µV/code` ADC-referred = `0.2 V/code` tip-referred, `pos = -40 × 20,000 = -800,000 µV` ADC-referred = `-8.0 V` tip-referred).
- `#MEAS`:
  - `PP = 2,554,454 µV` (`25.54 V` tip)
  - `MAX = 2,079,207 µV` (`20.79 V` tip)
  - `MIN = -475,247 µV` (`-4.75 V` tip)
  - `AVG = 824,742 µV` (`8.25 V` tip)
  - `RMS = 1,207,830 µV` (`12.08 V` tip)
  - `FREQ_UHZ = 5,000,000,000` (`5,000.0 Hz`)
  - `DUTY_PM = 500` (`50.0%`)

## Why RMS is `12.08 V` (vs `9.05 V` Ideal Zero-Mean Sine)

| Representation | Value | Formula |
|---|---|---|
| Raw AC sine amplitude | `64 codes` (`12.8 V` peak) | `A = 64 × 0.2 V/code` |
| Ideal continuous AC RMS (no offset) | `9.051 V` | `12.8 / √2` |
| Default vertical position offset (`A_POS = -40`) | `-8.000 V` | `-40 × 0.2 V/code` |
| Total RMS with `pos` subtracted (`meas_stock.c` line 41) | **`12.080 V`** | `√(9.051² + 8.000²) = √(81.92 + 64.00) = √145.92` |
| **Live R25-R1 `#MEAS` `RMS` (× `PROBE_X=10`)** | **`12.0783 V`** | **Matches exact closed-form formula to `0.014%` (pure 8-bit quantization!)** |

## Summary of Reference Planes

- **Raw ADC codes (`#WAV3,1` / `RAW`)**: Unsigned `0..255` (`128` = 0); `A_POS` **not** applied.
- **ADC-input referred nominal (`#MEAS` `UNIT=UV`, `REF=ADC`)**: `v_adc = (code - 128) * (VDIV_UV / 25) - pos`; probe attenuation **not** pre-applied.
- **Probe-tip referred nominal**: `v_tip = v_adc * PROBE_X` (applied **once** by the consumer).
- **No physical calibration defect is claimed.** All differences are completely explained by `A_POS = -40`, stock gain divisors (`1010`/`970`/`1000`), and 8-bit discrete quantization.
