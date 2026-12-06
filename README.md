# hackintosh-opencore-builder

Universal OpenCore Hackintosh EFI builder, hardware auditor, and troubleshooting guide for any x86_64 PC, laptop, or notebook — Intel 4th–14th Gen (desktop/laptop) and AMD Ryzen/Threadripper — targeting macOS Monterey, Ventura, Sonoma, Sequoia, or Tahoe.

This is an agent skill: it designs, builds, validates, and troubleshoots custom OpenCore 1.0.8+ EFIs. It is **not** a one-click EFI pack — every build starts from a hardware audit and an ACPI inspection of the target machine, because a borrowed EFI with the wrong ACPI paths (`PC00` vs `PCI0`, `EC` vs `EC0`, the exact `_OFF` path) will not boot reliably.

## Workflow

1. **Audit hardware first** — CPU/chipset (Intel gen, or AMD with Vanilla patches + `AppleMCEReporterDisabler`), GPU path, storage (watch out for incompatible NVMe controllers like Samsung PM981/PM991), Ethernet/Wi-Fi/BT chips, Realtek audio codec, and whether the trackpad is I2C, PS/2, or SMBus. Sources: OpCore-Simplify `Report.json` + ACPI dumps, Device Manager, or `lspci`.
2. **Inspect ACPI tables** — decompile with `iasl -d` and verify exact paths before writing SSDTs. If the OEM tables already define an EC device, use `SSDT-USBX` only (a fake EC causes `AE_ALREADY_EXISTS`). Pick `SSDT-PLUG` vs `SSDT-PLUG-ALT` by whether `PR00`/`CPU0` is a `ProcessorObj` or a `DeviceObj`.
3. **Build a two-stage EFI** with `scripts/build_universal_efi.py`, then validate with `ocvalidate`:
   - `--phase install` — boot Recovery with minimal stable kexts and VESA graphics (`-igfxvesa`, `-wegnoegpu` for unsupported dGPU); experimental kexts stay disabled to avoid `AppleCredentialManager` stalls.
   - `--phase post-install` — full graphics acceleration, `AppleALC`, Bluetooth, `ECEnabler`, `VoodooI2C`.
4. **User prerequisites** — unique SMBIOS serials via GenSMBIOS, USB mapping under the 15-port limit (`UTBMap.kext`), BIOS settings (no Secure Boot/Fast Boot/VMD, Above 4G + XHCI Hand-off on).
5. **Install & tune** — offline install shortcut with `InstallAssistant.pkg` on an ExFAT drive + `startosinstall`, then post-install graphics/peripherals per the architecture matrix.

## GPU Paths

| Path | For | Notes |
|---|---|---|
| `WhateverGreen.kext` | AMD RX 400/500/5000/6000, Intel iGPU 4th–10th Gen | Native Metal; `agdpmod=pikera` for AMD |
| `WhateverXe.kext` (+ `AMFIAnchor`, `WhateverXe-Graphics.pkg`) | Intel iGPU 11th–14th Gen (Xe-LP) | `-allow3d -disablegfxfirmware`; special handling for DVMT and `0x46A3` |
| NullMoth + nmx-intel | NVIDIA GTX 16xx / RTX 20–50 | Sequoia 15.5+ / Tahoe 26+; needs specific boot-args |

Never enable `WhateverGreen` and `WhateverXe` together.

## Quick Start

```bash
python3 scripts/build_universal_efi.py \
  --arch intel-laptop --cpu-gen alder-lake \
  --gpu whateverxe --os sonoma --phase install \
  --eth rtl8111 --wifi intel --bt intel --touchpad i2c \
  --out ./EFI_Out
```

Flags: `--arch` (intel-laptop / intel-desktop / amd-desktop), `--cpu-gen` (legacy / modern / alder-lake / ryzen), `--gpu` (whatevergreen / whateverxe / nullmoth-rtx), `--os` (monterey / ventura / sonoma / sequoia), `--phase` (install / post-install), `--eth` (rtl8111 / rtl8125 / intelmausi / none), `--wifi`, `--bt`, `--touchpad` (i2c / ps2 / none), `--native-ec`, `--disable-dgpu`, `--alcid`, `--smbios` / `--serial` / `--mlb` / `--uuid`, `--out` (required), `--cache`.

The builder downloads the latest OpenCorePkg and kext releases, compiles the bundled SSDTs (AWAC, EC-USBX/USBX, PLUG/PLUG-ALT, PNLF, XOSI, dGPU-Off) with `iasl`, assembles `config.plist`, and runs `ocvalidate` automatically.

## Contents

- `SKILL.md` — the full skill: when to use it, the 5-step workflow, gotchas.
- `references/architecture-matrix.md` — CPU/GPU/peripheral compatibility matrix and common failure fixes (boot hangs, missing NVMe, WhateverXe video freezes).
- `assets/acpi/` — 8 reference SSDTs in `.dsl` source form.
- `scripts/build_universal_efi.py` — the two-stage EFI generator (416 lines, stdlib only).

## Gotchas

- Never reuse someone else's EFI blindly — match ACPI paths, `UTBMap.kext`, and the `AirportItlwm` kernel range to the target machine and macOS version.
- On macOS, Finder folder Replace can wipe `.aml` files — drag files individually or merge folders.
- Never deliver a `config.plist` without `ocvalidate` reporting zero errors against the matching OpenCorePkg version.

## Credits

Built on top of the OpenCore and kext ecosystems: Acidanthera (OpenCorePkg, Lilu, WhateverGreen, VirtualSMC, AppleALC, NVMeFix, IntelMausi, RestrictEvents), OpenIntelWireless (itlwm/AirportItlwm, IntelBluetoothFirmware), USBToolBox, VoodooI2C/VoodooPS2, ECEnabler, CpuTopologyRebuild, AMFIAnchor/WhateverXe, and the NullMoth NVIDIA driver project. SSDT-PLUG-ALT follows the official Acidanthera reference.

Author: Muhammad Al-Fajri Silmi — [@mhfajri_silmi](https://instagram.com/mhfajri_silmi) · [mhfajrisilmi.my.id](https://mhfajrisilmi.my.id)
