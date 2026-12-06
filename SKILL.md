---
name: hackintosh-opencore-builder
description: Universal OpenCore Hackintosh EFI builder, hardware auditor, and troubleshooting guide for any x86_64 PC, laptop, or notebook (Intel 4th-14th Gen desktop/laptop and AMD Ryzen/Threadripper) targeting macOS Monterey, Ventura, Sonoma, Sequoia, or Tahoe. Use whenever a user asks to build an OpenCore EFI, configure config.plist, audit hardware or ACPI tables, set up WhateverGreen, WhateverXe (11th-14th Gen iGPU), or NullMoth + nmx-intel (NVIDIA GTX 16/RTX 20-50), map USB ports, install macOS offline via external SSD, or fix boot hangs, audio, Wi-Fi, Bluetooth, or I2C trackpads.
---
# hackintosh-opencore-builder

Design, build, validate, and troubleshoot custom OpenCore 1.0.8+ EFIs for any x86_64 desktop PC, laptop, or notebook.

## When to Use

- Creating a new OpenCore EFI from scratch or from a hardware report (`OpCore-Simplify` `Report.json`, `dxdiag`, `lspci`, or Device Manager list).
- Choosing the best macOS version and GPU driver path (`WhateverGreen`, `WhateverXe` for 11th-14th Gen Intel iGPU, or `NullMoth` + `nmx-intel` for NVIDIA Turing/Ampere/Ada/Blackwell).
- Authoring conflict-free ACPI SSDTs from the target machine's dumped `.aml`/`.dsl` tables.
- Resolving Recovery boot stalls, missing network/NVMe in Recovery, offline `InstallAssistant.pkg` installation, 7 MB VRAM, silent Realtek audio, AX211 Bluetooth, or I2C trackpads.

## Workflow

### 1. Audit Hardware Before Generating Any EFI

Gather the target machine's specs (prefer `Report.json` + ACPI `.aml` dumps from `OpCore-Simplify` on Windows, or Device Manager / `lspci` output):

1. **CPU & Chipset:** Identify Intel generation (4th-10th Gen native/spoofed vs 11th-14th Gen Comet Lake CPUID spoof + `CpuTopologyRebuild.kext`) or AMD Ryzen/Threadripper (requires AMD Vanilla kernel patches + `AppleMCEReporterDisabler`).
2. **GPU & Display Routing:** Select one active graphics path using `references/architecture-matrix.md`. Never enable `WhateverGreen.kext` and `WhateverXe.kext` together.
3. **Storage, Network, Audio, Input:** Identify exact NVMe model (check known incompatible controllers like Samsung PM981/PM991 or Micron 2200S), Ethernet chip (`RTL8111` vs `RTL8125` vs `IntelMausi`), Wi-Fi/BT card, Realtek audio codec, and trackpad bus (`I2C HID` vs `PS2` vs `SMBus`).

### 2. Inspect ACPI Tables (Avoid Blind Copy-Paste)

When `.aml` tables are available, decompile with `iasl -d` and verify exact ACPI paths before building SSDTs:

- **EC Device:** Check if `EC`, `EC0`, `H_EC`, or `ECDV` already exists. If `EC` already exists in the OEM tables, use `SSDT-USBX.aml` only (adding a fake `EC` causes `AE_ALREADY_EXISTS`).
- **CPU Scope (`SSDT-PLUG` vs `SSDT-PLUG-ALT`):** Check whether `PR00`/`CPU0` is `ProcessorObj` or `DeviceObj`. On 12th-14th Gen or any BIOS using `DeviceObj`, use the official Acidanthera `SSDT-PLUG-ALT.dsl` (`Processor (CP00, ...)`).
- **dGPU Disable Path:** Locate the exact `_OFF` method (e.g. `\_SB.PC00.PEG1.PEGP._OFF` or `\_SB.PCI0.PEG0.PEGP._OFF`) for `SSDT-dGPU-Off.aml` when disabling an unsupported laptop dGPU.

### 3. Build a Two-Stage EFI Using `scripts/build_universal_efi.py`

Run `scripts/build_universal_efi.py` with the target machine's flags (or customize the generated `EFI/OC/config.plist`), then always validate with `ocvalidate`:

- **Stage 1 (`--phase install`):** Boot Recovery safely with minimal stable kexts, VESA graphics (`-igfxvesa` + `-wegnoegpu` if dGPU unsupported), and OS-matched Ethernet/Wi-Fi. Keep experimental kexts (`WhateverXe`, `AMFIAnchor`, `VoodooI2C`, `NullMoth`) disabled during initial OS installation to avoid `AppleCredentialManager` or probe stalls.
- **Stage 2 (`--phase post-install`):** Enable full graphics acceleration, `AppleALC`, Bluetooth, `ECEnabler`, and `VoodooI2C` (with Alder Lake-P `0x51e88086` PCI match if needed) once the OS reaches the desktop.

### 4. Complete User Prerequisites Before Boot

1. **SMBIOS (`GenSMBIOS`):** Generate unique `SystemSerialNumber`, `MLB`, and `SystemUUID` matching the chosen SMBIOS (e.g. `MacBookPro16,3` / `iMac20,1` / `MacPro7,1`).
2. **USB Mapping (`USBToolBox`):** Map active ports + USB3/USB2 companion pairs on Windows (stay under the 15-port macOS limit), add `UTBMap.kext` to `EFI/OC/Kexts/`, and register it in `config.plist`.
3. **BIOS Setup:** Disable `Secure Boot`, `Fast Boot`, `Resizable BAR`, and `Intel VMD Controller` (if NVMe is missing in Disk Utility). Enable `Above 4G Decoding` and `XHCI Hand-off` where present.

### 5. Install and Tune Post-Install

- **Offline Install Shortcut:** If Online Recovery is slow, download `InstallAssistant.pkg` onto an ExFAT external drive, mount in Recovery Terminal (`fsck_exfat -y /dev/diskXs1 && mount_exfat -o rdonly /dev/diskXs1 /tmp/exf`), expand via `pkgutil --expand-full`, and run `startosinstall --agreetolicense --volume /Volumes/<Target>`. Ignore progress counters temporarily exceeding `100%` (e.g. `102%`) during Preboot finalization.
- **Post-Install Graphics & Peripherals:** Follow `references/architecture-matrix.md` for `WhateverXe-Graphics.pkg` (and `TrDiTu/WhateverXe` + `-wex-adlp-allow-vcs2` on 48-EU `0x46A3`), `NullMoth` + `nmx-intel` on RTX laptops, Intel `AX211` Bluetooth `v2.3.0`, and Realtek `class-code = 00030400` audio fixes.

## Gotchas

- **Never reuse someone else's `EFI` blindly:** Always match ACPI paths (`PC00` vs `PCI0`, `EC` vs `EC0`, `_OFF` path), `UTBMap.kext`, and `AirportItlwm` kernel range (`Monterey 21.x`, `Ventura 22.x`, `Sonoma 23.0-23.3` vs `23.4+`).
- **Finder folder Replace wipes `.aml` files:** On macOS, drag individual `.aml` files or merge folders instead of replacing `EFI/OC/ACPI/`.
- **Always run `ocvalidate`:** Never deliver a `config.plist` without zero errors from `ocvalidate` matching the bundled `OpenCorePkg` version.
