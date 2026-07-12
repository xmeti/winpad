"""One-off diagnostic: does Display 2 (VDD) already expose 2752x2064 as an
available mode without a driver restart, and can we switch to it?

Run via probe_resolution.bat (double-click) -- writes results to
probe_resolution_log.txt next to this script, since we can't read a
terminal's live output directly in this environment.
"""
import ctypes
from ctypes import wintypes

import win32api
import win32con

LOG_PATH = __file__.replace("probe_resolution.py", "probe_resolution_log.txt")


def log(f, *args):
    line = " ".join(str(a) for a in args)
    print(line)
    f.write(line + "\n")


def main():
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        log(f, "=== Display enumeration ===")
        i = 0
        devices = []
        while True:
            try:
                d = win32api.EnumDisplayDevices(None, i)
            except Exception:
                break
            devices.append(d)
            log(f, i, d.DeviceName, d.DeviceString, "Attached:", bool(d.StateFlags & 1))
            i += 1

        target_device_name = None
        for d in devices:
            if "MTT" in d.DeviceString.upper() or "VDD" in d.DeviceString.upper():
                target_device_name = d.DeviceName
                log(f, "Matched VDD device:", d.DeviceName, d.DeviceString)

        if target_device_name is None:
            # fall back: assume the non-primary attached display is Display2
            for d in devices:
                if d.StateFlags & 1 and not (d.StateFlags & 4):  # attached, not primary
                    target_device_name = d.DeviceName
                    log(f, "Fallback non-primary device:", d.DeviceName, d.DeviceString)
                    break

        if target_device_name is None:
            log(f, "Could not find a target display device. Aborting.")
            return

        log(f, "\n=== Modes for", target_device_name, "===")
        i = 0
        found_2752 = False
        while True:
            try:
                mode = win32api.EnumDisplaySettings(target_device_name, i)
            except Exception:
                break
            if mode is None:
                break
            w, h, freq = mode.PelsWidth, mode.PelsHeight, mode.DisplayFrequency
            if w == 2752 and h == 2064:
                found_2752 = True
                log(f, "  FOUND 2752x2064 @", freq, "Hz  (mode index", i, ")")
            i += 1
        log(f, "Total modes enumerated:", i)
        log(f, "2752x2064 present in mode list:", found_2752)

        if found_2752:
            log(f, "\n=== Attempting ChangeDisplaySettingsEx to 2752x2064@60 ===")
            devmode = win32api.EnumDisplaySettings(target_device_name, win32con.ENUM_CURRENT_SETTINGS)
            devmode.PelsWidth = 2752
            devmode.PelsHeight = 2064
            devmode.DisplayFrequency = 60
            devmode.Fields = win32con.DM_PELSWIDTH | win32con.DM_PELSHEIGHT | win32con.DM_DISPLAYFREQUENCY
            try:
                result = win32api.ChangeDisplaySettingsEx(target_device_name, devmode, 0)
                log(f, "ChangeDisplaySettingsEx result code:", result)
            except Exception as exc:
                log(f, "ChangeDisplaySettingsEx raised:", repr(exc))

            # Verify
            current = win32api.EnumDisplaySettings(target_device_name, win32con.ENUM_CURRENT_SETTINGS)
            log(f, "Current mode after attempt:", current.PelsWidth, "x", current.PelsHeight, "@", current.DisplayFrequency)
        else:
            log(f, "\n2752x2064 not yet in the driver's mode list -- a driver")
            log(f, "restart (disable/enable in Device Manager, or reboot) is")
            log(f, "needed before Windows will see the new vdd_settings.xml entry.")

        log(f, "\n=== Done ===")


if __name__ == "__main__":
    main()
