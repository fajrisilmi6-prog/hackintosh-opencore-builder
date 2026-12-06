# Universal Hackintosh Architecture & Troubleshooting Matrix

## 1. CPU & Platform Matrix

| Platform | CPU Spoof (`Kernel -> Emulate`) | Power Management | Key Kernel Quirks | Suggested SMBIOS |
| :--- | :--- | :--- | :--- | :--- |
| Intel 4th-10th Gen (Haswell-Comet Lake) | None | `SSDT-PLUG.aml` | `AppleXcpmCfgLock`, `DisableIoMapper` | `iMac20,1` / `MacBookPro16,1-4` |
| Intel 11th Gen (Rocket/Tiger Lake) | Comet Lake `55060A00...` | `SSDT-PLUG-ALT.aml` | `ProvideCurrentCpuInfo`, `AppleXcpmCfgLock` | `iMac20,1` / `MacBookPro16,3` |
| Intel 12th-14th Gen (Alder/Raptor Lake) | Comet Lake `55060A00...` | `SSDT-PLUG-ALT.aml` + `CpuTopologyRebuild.kext` + `RestrictEvents.kext` | `ProvideCurrentCpuInfo`, `AppleXcpmCfgLock`, `DisableRtcChecksum` | `MacPro7,1` (Desktop) / `MacBookPro16,3` (Laptop) |
| AMD Ryzen / Threadripper | None (requires `AMD Vanilla` `Kernel -> Patch`) | `SSDT-CPUR.aml` (B550/A520) + `SMCAMDProcessor` | `ProvideCurrentCpuInfo`, `DummyPowerManagement` | `MacPro7,1` / `iMacPro1,1` |

## 2. GPU & macOS Compatibility Matrix

| GPU Family | Driver Stack | Supported macOS | Notes |
| :--- | :--- | :--- | :--- |
| AMD RX 400/500, RX 5000/6000 | `WhateverGreen.kext` + `agdpmod=pikera` | Up to Sequoia / Tahoe | Native Metal; best desktop choice |
| Intel iGPU 4th-10th Gen | `WhateverGreen.kext` + `AAPL,ig-platform-id` | Up to Sequoia (10th Gen) | Patch DVMT/connectors via DeviceProperties |
| Intel iGPU 11th-14th Gen (Xe-LP) | `WhateverXe.kext` + `AMFIAnchor` + `WhateverXe-Graphics.pkg` | Big Sur 11.7.11, Monterey 12.7.6, Ventura 13.7.8, Sonoma 14.8.9, Sequoia 15.8.x, Tahoe 26.7+ | Add `-allow3d -disablegfxfirmware`; if 60MB DVMT add `-igfxdvmt` + `framebuffer-stolenmem 0000C003`; for `0x46A3` (48-EU) use `TrDiTu/WhateverXe` + `-wex-adlp-allow-vcs2` |
| NVIDIA Turing/Ampere/Ada/Blackwell (GTX 16xx, RTX 20/30/40/50) | `nullmoth/nvidia-macos-driver` (+ `kitsuneislife/nmx-intel` if Optimus laptop without MUX) | Sequoia 15.5+ (15.8.x) or Tahoe 26+ | Requires `nvfb=1 nvaccel=1 nvfbheads=4 -nvkmsnosmooth amfi_get_out_of_my_way=0x1 amfi=0x80 ipc_control_port_options=0`; keep `SSDT-dGPU-Off` disabled |
| Unsupported Laptop dGPU (when using iGPU) | Disable via `SSDT-dGPU-Off.aml` + `-wegnoegpu` | Any | Saves battery and prevents hangs; ports wired to dGPU (often HDMI) stay off |

## 3. Peripheral & Driver Quick Reference

- **Ethernet:**
  - Realtek GbE (`RTL8111`/`8168`): Use `RealtekRTL8111.kext` **v2.4.2** (more reliable than v3.0.0 in Recovery/Sonoma).
  - Realtek 2.5GbE (`RTL8125`): Use `LucyRTL8125Ethernet.kext`.
  - Intel GbE (`I219-V`): Use `IntelMausi.kext` (`I225-V`/`I226-V` use `AppleIGC.kext` or `e1000=0` + `dk.e1000=0` depending on OS).
- **Intel Wi-Fi & Bluetooth:**
  - Monterey (`21.x`), Ventura (`22.x`), Sonoma (`23.0-23.3` vs `23.4+`): `AirportItlwm.kext` matched by `MinKernel`/`MaxKernel`.
  - Sequoia (`24.x`) & Tahoe (`25.x`): `itlwm.kext` + `HeliPort.app` (or OCLP root patches for `AirportItlwm`).
  - Bluetooth on Sonoma (`AX201`/`AX211`): Pin `IntelBluetoothFirmware.kext` + `IntelBTPatcher.kext` to **v2.3.0** + `BlueToolFixup.kext` + NVRAM `bluetoothExternalDongleFailed = <00>` and `bluetoothInternalControllerInfo = <0000000000000000000000000000>`.
- **Audio (`AppleALC.kext`):**
  - On 12th-14th Gen Intel laptops where `HDEF` reports `pciclass,040100` (Intel SST), inject `class-code = 00030400` on `PciRoot(0x0)/Pci(0x1F,0x3)`.
  - Test `alcid=` values matching the exact codec (`ioreg -rc IOHDACodecDevice | grep -i VendorID`).
- **I2C Trackpads (11th-14th Gen):**
  - Patch `VoodooI2C.kext/Contents/Info.plist` (`VoodooI2CPCILakeController`) with `0x51e88086&0xFFFCFFFF 0xa0e88086&0xFFFCFFFF`.
  - Include `SSDT-XOSI.aml` + `_OSI -> XOSI` patch, `force-polling = 01000000` on the I2C PCI path, and `-vi2c-force-polling`. Use `VoodooI2C`'s `VoodooInput.kext` and disable `VoodooPS2Controller`'s `VoodooInput.kext`.

## 4. Common Failure Modes & Fixes

- **Boot hangs at `AppleCredentialManager: init: returning, result = true`:** Check for duplicate `EC` in ACPI (`AE_ALREADY_EXISTS`), wrong `SSDT-PLUG-ALT` (`DeviceObj` vs `ProcessorObj`), or experimental GPU/I2C kexts active during Recovery.
- **No NVMe drives in Disk Utility:** Disable `Intel VMD Controller` in BIOS and include `NVMeFix.kext`.
- **Browser video freezes on `WhateverXe` (`0x46A3`):** Launch Chrome/Chromium with `--disable-accelerated-video-decode --use-angle=gl`.
