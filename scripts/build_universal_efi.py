#!/usr/bin/env python3
"""
Universal OpenCore EFI Builder for x86_64 PCs, Laptops, and Notebooks.
Supports Intel (4th-14th Gen Desktop/Laptop) & AMD Desktop, multiple GPU stacks
(WhateverGreen, WhateverXe, NullMoth RTX), Ethernet/Wi-Fi/BT/Touchpad options,
two-stage install/post-install configs, and automatic ocvalidate checks.

Example:
  python3 build_universal_efi.py --arch intel-laptop --cpu-gen alder-lake \
    --gpu whateverxe --os sonoma --phase install --eth rtl8111 --wifi intel \
    --bt intel --touchpad i2c --out ./EFI_Out
"""
import argparse
import json
import os
import plistlib
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

UA = "Mozilla/5.0 (compatible; Google-Agent; +https://developers.google.com/crawling/docs/crawlers-fetchers/google-agent)"
SKILL_ROOT = Path(__file__).resolve().parent.parent
ACPI_DIR = SKILL_ROOT / "assets" / "acpi"


def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read()


def github_release(repo: str, tag: str | None, match_fn, dl_dir: Path):
    api = (
        f"https://api.github.com/repos/{repo}/releases/tags/{tag}"
        if tag
        else f"https://api.github.com/repos/{repo}/releases/latest"
    )
    req = urllib.request.Request(api, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    data = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
    rel_tag = data.get("tag_name", "unknown")
    for asset in data.get("assets", []):
        if match_fn(asset["name"]):
            dest = dl_dir / f"{repo.replace('/', '_')}_{rel_tag}_{asset['name']}"
            if not dest.exists():
                print(f"Downloading {repo} ({rel_tag}) -> {asset['name']}")
                dest.write_bytes(http_get(asset["browser_download_url"]))
            return dest, rel_tag
    raise RuntimeError(f"No matching asset in {repo} ({rel_tag})")


def extract_zip(zpath: Path, out_dir: Path) -> Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath, "r") as zf:
        zf.extractall(out_dir)
    return out_dir


def copy_kext(src_dir: Path, kext_name: str, dest_dir: Path):
    matches = [p for p in src_dir.rglob(kext_name) if p.is_dir() and "__MACOSX" not in str(p) and "dSYM" not in str(p)]
    if not matches:
        raise FileNotFoundError(f"{kext_name} not found in {src_dir}")
    matches.sort(key=lambda p: (0 if "Release" in str(p) else 1, len(str(p))))
    dst = dest_dir / kext_name
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(matches[0], dst, symlinks=True)


def make_kext_entry(kexts_dir: Path, bundle_rel: str, comment: str, enabled: bool, min_k="", max_k=""):
    kpath = kexts_dir / bundle_rel
    info = plistlib.loads((kpath / "Contents" / "Info.plist").read_bytes())
    exe = info.get("CFBundleExecutable", "")
    exe_rel = f"Contents/MacOS/{exe}" if exe and (kpath / "Contents" / "MacOS" / exe).exists() else ""
    return {
        "Arch": "Any",
        "BundlePath": bundle_rel,
        "Comment": comment,
        "Enabled": enabled,
        "ExecutablePath": exe_rel,
        "MaxKernel": max_k,
        "MinKernel": min_k,
        "PlistPath": "Contents/Info.plist",
    }


def main():
    ap = argparse.ArgumentParser(description="Universal OpenCore EFI Builder")
    ap.add_argument("--arch", choices=["intel-laptop", "intel-desktop", "amd-desktop"], default="intel-laptop")
    ap.add_argument("--cpu-gen", choices=["legacy", "modern", "alder-lake", "ryzen"], default="alder-lake",
                    help="legacy=4th-10th Gen Intel, modern=11th Gen, alder-lake=12th-14th Gen, ryzen=AMD")
    ap.add_argument("--gpu", choices=["whatevergreen", "whateverxe", "nullmoth-rtx"], default="whateverxe")
    ap.add_argument("--os", choices=["monterey", "ventura", "sonoma", "sequoia"], default="sonoma")
    ap.add_argument("--phase", choices=["install", "post-install"], default="install")
    ap.add_argument("--eth", choices=["rtl8111", "rtl8125", "intelmausi", "none"], default="rtl8111")
    ap.add_argument("--wifi", choices=["intel", "none"], default="intel")
    ap.add_argument("--bt", choices=["intel", "none"], default="intel")
    ap.add_argument("--touchpad", choices=["i2c", "ps2", "none"], default="i2c")
    ap.add_argument("--native-ec", action="store_true", help="Set if OEM ACPI already defines EC (avoids AE_ALREADY_EXISTS)")
    ap.add_argument("--disable-dgpu", action="store_true", help="Compile SSDT-dGPU-Off.aml")
    ap.add_argument("--alcid", default="11")
    ap.add_argument("--smbios", default="")
    ap.add_argument("--serial", default="C02REPLACEME1")
    ap.add_argument("--mlb", default="C0200000000000001")
    ap.add_argument("--uuid", default="00000000-0000-0000-0000-000000000000")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default="./_oc_cache")
    args = ap.parse_args()

    out_root = Path(args.out).resolve()
    dl_dir = Path(args.cache).resolve()
    dl_dir.mkdir(parents=True, exist_ok=True)
    efi = out_root / "EFI"
    if efi.exists():
        shutil.rmtree(efi)

    is_laptop = (args.arch == "intel-laptop")
    is_post = (args.phase == "post-install")
    is_alder = (args.cpu_gen in {"modern", "alder-lake"})

    # 1. OpenCorePkg
    oc_zip, _ = github_release("acidanthera/OpenCorePkg", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)
    oc_ext = extract_zip(oc_zip, dl_dir / "ext_oc")
    shutil.copytree(oc_ext / "X64" / "EFI", efi)

    oc = efi / "OC"
    for f in list((oc / "Drivers").iterdir()):
        if f.name not in {"OpenRuntime.efi", "ResetNvramEntry.efi"}:
            f.unlink()
    (oc / "Drivers" / "HfsPlus.efi").write_bytes(
        http_get("https://raw.githubusercontent.com/acidanthera/OcBinaryData/master/Drivers/HfsPlus.efi")
    )
    for f in list((oc / "Tools").iterdir()):
        if f.name != "OpenShell.efi":
            f.unlink()

    # 2. Core & Optional Kexts
    kexts = oc / "Kexts"
    copy_kext(extract_zip(github_release("acidanthera/Lilu", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "lilu"), "Lilu.kext", kexts)
    copy_kext(extract_zip(github_release("acidanthera/WhateverGreen", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "weg"), "WhateverGreen.kext", kexts)
    vsmc = extract_zip(github_release("acidanthera/VirtualSMC", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "vsmc")
    copy_kext(vsmc, "VirtualSMC.kext", kexts)
    if args.arch != "amd-desktop":
        copy_kext(vsmc, "SMCProcessor.kext", kexts)
        copy_kext(vsmc, "SMCSuperIO.kext", kexts)
    if is_laptop:
        copy_kext(vsmc, "SMCBatteryManager.kext", kexts)
        copy_kext(extract_zip(github_release("1Revenger1/ECEnabler", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "ec"), "ECEnabler.kext", kexts)

    if args.cpu_gen == "alder-lake":
        copy_kext(extract_zip(github_release("b00t0x/CpuTopologyRebuild", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "ctr"), "CpuTopologyRebuild.kext", kexts)
    copy_kext(extract_zip(github_release("acidanthera/RestrictEvents", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "re"), "RestrictEvents.kext", kexts)

    if args.gpu == "whateverxe":
        copy_kext(extract_zip(github_release("b00t0x/AMFIAnchor", None, lambda n: "Release" in n and n.endswith(".zip"), dl_dir)[0], dl_dir / "amfi"), "AMFIAnchor.kext", kexts)
        inj = kexts / "AMFIAnchorInjector.kext" / "Contents" / "Info.plist"
        inj.parent.mkdir(parents=True, exist_ok=True)
        inj.write_bytes(http_get("https://raw.githubusercontent.com/b00t0x/AMFIAnchor/main/Injectors/AMFIAnchorInjector.kext/Contents/Info.plist"))
        copy_kext(extract_zip(github_release("b00t0x/WhateverXe", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "wex"), "WhateverXe.kext", kexts)

    copy_kext(extract_zip(github_release("acidanthera/AppleALC", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "alc"), "AppleALC.kext", kexts)
    copy_kext(extract_zip(github_release("acidanthera/NVMeFix", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "nvme"), "NVMeFix.kext", kexts)
    copy_kext(extract_zip(github_release("USBToolBox/kext", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "utb"), "USBToolBox.kext", kexts)

    if args.eth == "rtl8111":
        copy_kext(extract_zip(github_release("Mieze/RTL8111_driver_for_OS_X", "2.4.2", lambda n: n.endswith(".zip"), dl_dir)[0], dl_dir / "rtl"), "RealtekRTL8111.kext", kexts)
    elif args.eth == "rtl8125":
        copy_kext(extract_zip(github_release("Mieze/LucyRTL8125Ethernet", None, lambda n: n.endswith(".zip"), dl_dir)[0], dl_dir / "rtl25"), "LucyRTL8125Ethernet.kext", kexts)
    elif args.eth == "intelmausi":
        copy_kext(extract_zip(github_release("acidanthera/IntelMausi", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "mausi"), "IntelMausi.kext", kexts)

    if args.wifi == "intel":
        if args.os == "sonoma":
            copy_kext(extract_zip(github_release("OpenIntelWireless/itlwm", "v2.3.0", lambda n: "Sonoma14.0" in n, dl_dir)[0], dl_dir / "itl140"), "AirportItlwm.kext", kexts)
            shutil.move(str(kexts / "AirportItlwm.kext"), str(kexts / "AirportItlwm_Sonoma140.kext"))
            copy_kext(extract_zip(github_release("OpenIntelWireless/itlwm", "v2.3.0", lambda n: "Sonoma14.4" in n, dl_dir)[0], dl_dir / "itl144"), "AirportItlwm.kext", kexts)
            shutil.move(str(kexts / "AirportItlwm.kext"), str(kexts / "AirportItlwm_Sonoma144.kext"))
        elif args.os == "ventura":
            copy_kext(extract_zip(github_release("OpenIntelWireless/itlwm", "v2.3.0", lambda n: "Ventura" in n, dl_dir)[0], dl_dir / "itlven"), "AirportItlwm.kext", kexts)
        elif args.os == "monterey":
            copy_kext(extract_zip(github_release("OpenIntelWireless/itlwm", "v2.3.0", lambda n: "Monterey" in n, dl_dir)[0], dl_dir / "itlmon"), "AirportItlwm.kext", kexts)
        else:
            copy_kext(extract_zip(github_release("OpenIntelWireless/itlwm", "v2.3.0", lambda n: n.startswith("itlwm_"), dl_dir)[0], dl_dir / "itlseq"), "itlwm.kext", kexts)

    if args.bt == "intel":
        bt_ext = extract_zip(github_release("OpenIntelWireless/IntelBluetoothFirmware", "v2.3.0", lambda n: n.endswith(".zip"), dl_dir)[0], dl_dir / "bt")
        copy_kext(bt_ext, "IntelBluetoothFirmware.kext", kexts)
        copy_kext(bt_ext, "IntelBTPatcher.kext", kexts)
        copy_kext(extract_zip(github_release("acidanthera/BrcmPatchRAM", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "brcm"), "BlueToolFixup.kext", kexts)

    if is_laptop and args.touchpad != "none":
        copy_kext(extract_zip(github_release("acidanthera/VoodooPS2", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "ps2"), "VoodooPS2Controller.kext", kexts)
        if args.touchpad == "i2c":
            i2c_ext = extract_zip(github_release("VoodooI2C/VoodooI2C", None, lambda n: n.endswith("-RELEASE.zip"), dl_dir)[0], dl_dir / "i2c")
            copy_kext(i2c_ext, "VoodooI2C.kext", kexts)
            copy_kext(i2c_ext, "VoodooI2CHID.kext", kexts)
            ip = kexts / "VoodooI2C.kext" / "Contents" / "Info.plist"
            vinfo = plistlib.loads(ip.read_bytes())
            vinfo["IOKitPersonalities"]["VoodooI2CPCILakeController"]["IOPCIMatch"] += " 0x51e88086&0xFFFCFFFF 0xa0e88086&0xFFFCFFFF"
            with open(ip, "wb") as f:
                plistlib.dump(vinfo, f)

    # 3. Compile ACPI SSDTs
    acpi_out = oc / "ACPI"
    ssdt_names = ["SSDT-AWAC.dsl"]
    ssdt_names.append("SSDT-USBX.dsl" if args.native_ec else "SSDT-EC-USBX.dsl")
    if args.cpu_gen != "ryzen":
        ssdt_names.append("SSDT-PLUG-ALT.dsl" if is_alder else "SSDT-PLUG.dsl")
    if is_laptop:
        ssdt_names.append("SSDT-PNLF.dsl")
        if args.touchpad == "i2c":
            ssdt_names.append("SSDT-XOSI.dsl")
    if args.disable_dgpu:
        ssdt_names.append("SSDT-dGPU-Off.dsl")

    acpi_add = []
    for name in ssdt_names:
        dsl = ACPI_DIR / name
        if not dsl.exists():
            continue
        aml = acpi_out / (dsl.stem + ".aml")
        res = subprocess.run(["iasl", "-p", str(aml), str(dsl)], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"iasl failed on {name}: {res.stdout}\n{res.stderr}")
        enabled = True
        if name in {"SSDT-PNLF.dsl", "SSDT-XOSI.dsl"} and not is_post:
            enabled = False
        acpi_add.append({"Comment": dsl.stem, "Enabled": enabled, "Path": aml.name})

    # 4. Build config.plist
    cfg = plistlib.loads((oc_ext / "Docs" / "Sample.plist").read_bytes())
    for k in list(cfg.keys()):
        if k.startswith("#WARNING"):
            del cfg[k]

    cfg["ACPI"]["Add"] = acpi_add
    cfg["ACPI"]["Delete"] = []
    cfg["ACPI"]["Patch"] = [{
        "Base": "", "BaseSkip": 0, "Comment": "_OSI to XOSI", "Count": 0,
        "Enabled": (is_laptop and args.touchpad == "i2c" and is_post),
        "Find": bytes.fromhex("5F4F5349"), "Limit": 0, "Mask": b"", "OemTableId": b"",
        "Replace": bytes.fromhex("584F5349"), "ReplaceMask": b"", "Skip": 0, "TableLength": 0, "TableSignature": b"",
    }]
    cfg["ACPI"]["Quirks"]["ResetLogoStatus"] = True

    cfg["Booter"]["Quirks"].update({
        "AvoidRuntimeDefrag": True, "DevirtualiseMmio": True, "EnableSafeModeSlide": True,
        "EnableWriteUnprotector": False, "FixupAppleEfiImages": True, "ProtectUefiServices": True,
        "ProvideCustomSlide": True, "RebuildAppleMemoryMap": True, "ResizeAppleGpuBars": -1,
        "SetupVirtualMap": True, "SyncRuntimePermissions": True,
    })

    cfg["DeviceProperties"]["Add"] = {}
    if is_post and args.gpu == "whateverxe":
        cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x2,0x0)"] = {
            "framebuffer-patch-enable": bytes.fromhex("01000000"),
            "framebuffer-stolenmem": bytes.fromhex("0000C003"),
        }
    if is_post and is_laptop and args.touchpad == "i2c":
        cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x15,0x0)"] = {"force-polling": bytes.fromhex("01000000")}
    if is_post and args.cpu_gen == "alder-lake":
        cfg["DeviceProperties"]["Add"]["PciRoot(0x0)/Pci(0x1F,0x3)"] = {"class-code": bytes.fromhex("00030400")}

    k_list = [make_kext_entry(kexts, "Lilu.kext", "Core", True)]
    use_weg = (args.gpu == "whatevergreen") or (args.gpu == "whateverxe" and not is_post)
    k_list.append(make_kext_entry(kexts, "WhateverGreen.kext", "Graphics", use_weg))
    k_list.append(make_kext_entry(kexts, "VirtualSMC.kext", "SMC", True))
    if args.arch != "amd-desktop":
        k_list.append(make_kext_entry(kexts, "SMCProcessor.kext", "CPU", True))
        k_list.append(make_kext_entry(kexts, "SMCSuperIO.kext", "SuperIO", True))
    if is_laptop:
        k_list.append(make_kext_entry(kexts, "SMCBatteryManager.kext", "Battery", True))
        k_list.append(make_kext_entry(kexts, "ECEnabler.kext", "EC Battery", is_post))

    if args.gpu == "whateverxe":
        k_list.extend([
            make_kext_entry(kexts, "AMFIAnchor.kext", "WhateverXe dep", is_post),
            make_kext_entry(kexts, "AMFIAnchorInjector.kext", "WhateverXe dep", is_post),
            make_kext_entry(kexts, "WhateverXe.kext", "Intel Xe iGPU", is_post),
        ])
    if args.cpu_gen == "alder-lake":
        k_list.append(make_kext_entry(kexts, "CpuTopologyRebuild.kext", "Hybrid P+E", True))
    k_list.extend([
        make_kext_entry(kexts, "RestrictEvents.kext", "Compat", True),
        make_kext_entry(kexts, "AppleALC.kext", "Audio", is_post),
        make_kext_entry(kexts, "NVMeFix.kext", "NVMe", True),
    ])
    if args.eth == "rtl8111":
        k_list.append(make_kext_entry(kexts, "RealtekRTL8111.kext", "LAN", True))
    elif args.eth == "rtl8125":
        k_list.append(make_kext_entry(kexts, "LucyRTL8125Ethernet.kext", "LAN 2.5G", True))
    elif args.eth == "intelmausi":
        k_list.append(make_kext_entry(kexts, "IntelMausi.kext", "Intel LAN", True))

    if args.wifi == "intel":
        if args.os == "sonoma":
            k_list.append(make_kext_entry(kexts, "AirportItlwm_Sonoma140.kext", "Wi-Fi 14.0-14.3", True, "23.0.0", "23.3.99"))
            k_list.append(make_kext_entry(kexts, "AirportItlwm_Sonoma144.kext", "Wi-Fi 14.4+", True, "23.4.0", "23.99.99"))
        elif args.os in {"ventura", "monterey"}:
            k_list.append(make_kext_entry(kexts, "AirportItlwm.kext", "Wi-Fi", True))
        else:
            k_list.append(make_kext_entry(kexts, "itlwm.kext", "Wi-Fi (HeliPort)", True))

    if args.bt == "intel":
        k_list.extend([
            make_kext_entry(kexts, "IntelBluetoothFirmware.kext", "BT FW", is_post),
            make_kext_entry(kexts, "IntelBTPatcher.kext", "BT Patcher", is_post),
            make_kext_entry(kexts, "BlueToolFixup.kext", "BT Fixup", is_post),
        ])

    if is_laptop and args.touchpad != "none":
        k_list.append(make_kext_entry(kexts, "VoodooPS2Controller.kext", "PS2", True))
        k_list.append(make_kext_entry(kexts, "VoodooPS2Controller.kext/Contents/PlugIns/VoodooPS2Keyboard.kext", "KB", True))
        k_list.append(make_kext_entry(kexts, "VoodooPS2Controller.kext/Contents/PlugIns/VoodooInput.kext", "PS2 Input", (args.touchpad == "ps2" or not is_post)))
        if args.touchpad == "i2c":
            k_list.extend([
                make_kext_entry(kexts, "VoodooI2C.kext/Contents/PlugIns/VoodooI2CServices.kext", "I2C Services", is_post),
                make_kext_entry(kexts, "VoodooI2C.kext/Contents/PlugIns/VoodooGPIO.kext", "I2C GPIO", is_post),
                make_kext_entry(kexts, "VoodooI2C.kext/Contents/PlugIns/VoodooInput.kext", "I2C Input", is_post),
                make_kext_entry(kexts, "VoodooI2C.kext", "I2C", is_post),
                make_kext_entry(kexts, "VoodooI2CHID.kext", "I2C HID", is_post),
            ])

    k_list.append(make_kext_entry(kexts, "USBToolBox.kext", "USBMap loader", True))
    cfg["Kernel"]["Add"] = k_list

    if is_alder:
        cfg["Kernel"]["Emulate"].update({
            "Cpuid1Data": bytes.fromhex("55060A00000000000000000000000000"),
            "Cpuid1Mask": bytes.fromhex("FFFFFFFF000000000000000000000000"),
        })
    cfg["Kernel"]["Quirks"].update({
        "AppleXcpmCfgLock": (args.arch != "amd-desktop"),
        "DisableIoMapper": True,
        "DisableLinkeditJettison": True,
        "DisableRtcChecksum": True,
        "DummyPowerManagement": (args.arch == "amd-desktop"),
        "PanicNoKextDump": True,
        "PowerTimeoutKernelPanic": True,
        "ProvideCurrentCpuInfo": (is_alder or args.arch == "amd-desktop"),
    })

    cfg["Misc"]["Boot"].update({"PickerMode": "Builtin", "PollAppleHotKeys": True, "ShowPicker": True, "Timeout": 5})
    cfg["Misc"]["Debug"].update({"AppleDebug": True, "ApplePanic": True, "DisableWatchDog": True, "Target": 3})
    cfg["Misc"]["Security"].update({"AllowSetDefault": True, "BlacklistAppleUpdate": True, "DmgLoading": "Signed", "ExposeSensitiveData": 6, "ScanPolicy": 0, "SecureBootModel": "Disabled", "Vault": "Optional"})
    cfg["Misc"]["Tools"] = [{
        "Arguments": "", "Auxiliary": True, "Comment": "OpenShell.efi", "Enabled": True,
        "Flavour": "OpenShell:UEFIShell:Shell", "FullNvramAccess": False, "Name": "OpenShell.efi",
        "Path": "OpenShell.efi", "RealPath": False, "TextMode": False,
    }]

    guid = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
    boot_args = "-v debug=0x100 keepsyms=1"
    if not is_post:
        boot_args += " -igfxvesa"
        if args.disable_dgpu:
            boot_args += " -wegnoegpu"
    else:
        boot_args += f" alcid={args.alcid}"
        if args.gpu == "whateverxe":
            boot_args += " -allow3d -disablegfxfirmware -igfxdvmt -wex-adlp-allow-vcs2"
        elif args.gpu == "nullmoth-rtx":
            boot_args += " nvfb=1 nvaccel=1 nvfbheads=4 -nvkmsnosmooth amfi_get_out_of_my_way=0x1 amfi=0x80 ipc_control_port_options=0"
        if is_laptop and args.touchpad == "i2c":
            boot_args += " -vi2c-force-polling"

    cfg["NVRAM"]["Add"][guid] = {
        "ForceDisplayRotationInEFI": 0,
        "SystemAudioVolume": b"\x46",
        "bluetoothExternalDongleFailed": bytes.fromhex("00"),
        "bluetoothInternalControllerInfo": bytes.fromhex("0000000000000000000000000000"),
        "boot-args": boot_args,
        "csr-active-config": bytes.fromhex("03080000") if (args.gpu in {"whateverxe", "nullmoth-rtx"}) else bytes.fromhex("00000000"),
        "prev-lang:kbd": b"en-US:0",
        "run-efi-updater": "No",
    }
    cfg["NVRAM"]["Delete"][guid] = ["boot-args", "csr-active-config", "ForceDisplayRotationInEFI", "bluetoothExternalDongleFailed", "bluetoothInternalControllerInfo"]
    cfg["NVRAM"]["WriteFlash"] = True

    smbios = args.smbios or ("MacBookPro16,3" if is_laptop else ("MacPro7,1" if args.arch == "amd-desktop" else "iMac20,1"))
    cfg["PlatformInfo"]["Automatic"] = True
    cfg["PlatformInfo"]["Generic"].update({
        "MLB": args.mlb,
        "ROM": bytes.fromhex("112233445566"),
        "SystemProductName": smbios,
        "SystemSerialNumber": args.serial,
        "SystemUUID": args.uuid,
    })

    cfg["UEFI"]["APFS"].update({"EnableJumpstart": True, "HideVerbose": True, "MinDate": -1, "MinVersion": -1})
    cfg["UEFI"]["Drivers"] = [
        {"Arguments": "", "Comment": "OpenRuntime", "Enabled": True, "HideVerbose": False, "LoadEarly": False, "Path": "OpenRuntime.efi"},
        {"Arguments": "", "Comment": "HfsPlus", "Enabled": True, "HideVerbose": False, "LoadEarly": False, "Path": "HfsPlus.efi"},
        {"Arguments": "", "Comment": "ResetNvramEntry", "Enabled": True, "HideVerbose": False, "LoadEarly": False, "Path": "ResetNvramEntry.efi"},
    ]
    cfg["UEFI"]["Quirks"]["ReleaseUsbOwnership"] = True

    cfg_path = oc / "config.plist"
    with open(cfg_path, "wb") as f:
        plistlib.dump(cfg, f, sort_keys=True)

    ocval = list(oc_ext.rglob("ocvalidate.linux"))
    if ocval:
        os.chmod(ocval[0], 0o755)
        v = subprocess.run([str(ocval[0]), str(cfg_path)], capture_output=True, text=True)
        print(v.stdout)
        if v.returncode != 0:
            raise RuntimeError("ocvalidate failed")
    print(f"Done! Built {args.arch}/{args.cpu_gen}/{args.gpu}/{args.os} ({args.phase}) -> {efi}")


if __name__ == "__main__":
    main()
