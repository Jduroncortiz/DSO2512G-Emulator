# Measurement Discrepancy Investigation (EMU-04)

## Reported EMU-03 Observation (Unmodified R25-R1, Sine Wave)

- Injected CH1 input: `128 + 64 * sin(2π * 4 * i / 1000)` (zero-mean about ADC center `128`).
- Firmware-reported raw stats: `MIN -64  MAX 64  SUM 0  PP 128  F 5000HZ?  D 50?`
- Firmware-reported stock-compatible engine (`#MEAS` / bottom strip):
  - `STK PP 25V`
  - `AVG 8V`
  - `RMS 12V`

## Root Cause — Closed-Form Mathematical Proof

Inspected directly in `DSO2512G-Firmware/v10_firmware/shared_f1c100s/src/meas_stock.c` (lines 41, 48–50):

```c
lr  = vdiv / 25;                    // default vdiv = 5 V/div -> lr = 0.2 V/code
d   = lr * (buf[i] - 128) - pos;    // pos is subtracted BEFORE squaring & averaging
pp  = (a - b) * gain / 1010;        // gain default = 1000
avg = (lr * sum / n - pos) * gain / 970;
rms = sqrt(mean(d^2));
```

In R25-R1's default settings image (`SET DEFAULT`), CH1 vertical position is **`pos = -40 codes = -8.0 V`**!

### Sine Wave Verification (`v = 64 * sin(θ)`, `lr = 0.2 V/code`, `pos = -8.0 V`, `gain = 1000`)

| Quantity | Independent Math | Formula Result | R25-R1 Reported | Match |
|---|---|---|---|---|
| `RAW MIN / MAX / PP` | `-64 / +64 / 128` | `-64 / +64 / 128` | `-64 / +64 / 128` | **EXACT** |
| `RAW SUM` | `0` | `0` | `0` | **EXACT** |
| `STK PP` | `128 × 0.2 × (1000/1010)` | **`25.35 V`** | **`25V`** | **EXACT** |
| `STK AVG` | `(0 - (-8.0)) × (1000/970)` | **`8.25 V`** | **`8V`** | **EXACT** |
| `STK RMS` | `sqrt((64×0.2/√2)² + 8²)` | **`12.08 V`** | **`12V`** | **EXACT** |

### DC Wave Verification (`code = 160 => v = +32`, `lr = 0.2 V/code`, `pos = -8.0 V`, `gain = 1000`)

| Quantity | Independent Math | Formula Result | R25-R1 Reported | Match |
|---|---|---|---|---|
| `RAW MIN / MAX / PP` | `32 / 32 / 0` | `32 / 32 / 0` | `32 / 32 / 0` | **EXACT** |
| `RAW SUM` (`n = 3000`) | `32 × 3000` | `96,000` | `96,000` | **EXACT** |
| `STK PP` | `0` | **`0 mV`** | **`0MV`** | **EXACT** |
| `STK AVG` | `(32 × 0.2 - (-8.0)) × 1000/970` | **`14.85 V`** | **`14V`** | **EXACT** |
| `STK RMS` | `\|32 × 0.2 - (-8.0)\|` | **`14.40 V`** | **`14V`** | **EXACT** |

## Conclusion

- **Not a firmware defect and not an emulator error.**
- Both `AVG 8V` and `RMS 12V` match the exact closed-form stock-engine equations once CH1's default vertical position (`pos = -8 V`, `-40 codes`) is included.
- **Live R25-R1 `#SET?` & `#MEAS` confirmation over virtual USB (`0x01C13000`)**:
  - `#SET?`: `A_VDIV_UV=500000`, `A_POS=-40`, `A_PROBE_X=10` (so `500000 * 10 = 5 V/div` tip-referred).
  - `#MEAS`: `PP=2554454` uV (`25.54 V` tip), `MAX=2079207` uV, `MIN=-475247` uV, `AVG=824742` uV (`8.25 V` tip), `RMS=1207830` uV (`12.08 V` tip), `FREQ_UHZ=5000000000` (`5000.0 Hz`), `DUTY_PM=500` (`50.0%`).
  - `#MEASX`: `#ERR` (expected — `#MEASX` is FW-DEV-02 only, not present in R25-R1).
- This also aligns with FW-DEV-02's `FW_DEV_02_CAL01_QUANTIFICATION.md` (gain divisors `1010`/`970`/`1000`, `lr = vdiv/25`, position subtracted before gain).
- `#MEASX` live comparison could not be executed because the prebuilt FW-DEV-02 binary (`b08f48c7...`, 104,536 B) was not present in the local folders (only `fw-dev-02.bundle` source was supplied).
