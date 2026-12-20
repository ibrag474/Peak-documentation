# Display settings

Open **Display** in System Settings to adjust brightness and resolution.

## Brightness

Use **Screen brightness** to adjust the backlight. If the system reports several backlights, use **Screen backlight** to choose one. The slider starts at 1% and the daemon rounds each change to a level the hardware supports. The page shows the level reported by the device.

A monitor or virtual machine may have no screen backlight accessible to `brightnessctl`. You can still change its resolution if the Wayland compositor exposes supported modes. When a backlight is readable but the session cannot change it, Settings shows its current level and disables the slider.

## Resolution

Choose a resolution and refresh rate for an active display, then select **Apply**. The mode marked **Preferred** is the one the compositor reports as preferred. Select **Keep changes** within 15 seconds to use the new mode for the rest of the desktop session. Select **Revert** to restore the previous mode immediately. The Settings service restores the previous mode when the preview expires, even if the browser closes.

## System integration

Settings uses `brightnessctl` to read and set devices in the Linux `backlight` class in both the packaged desktop and workspace launches. The `brightness-udev` package grants members of the `video` group write access to those backlights. [Debian backlight udev rules](https://sources.debian.org/src/brightnessctl/0.5.1-3.1/90-brightnessctl.rules/)

Settings uses `wlr-randr` to read and set modes in a Wayland session that supports the wlr output management protocol. The packaged desktop connects to Cage using the socket name recorded in its private session directory. A workspace launch uses `WAYLAND_DISPLAY` from the terminal that started it. On X11, the Resolution section reports that it is unavailable and brightness can still work. [Debian wlr-randr manual](https://manpages.debian.org/trixie/wlr-randr/wlr-randr.1.en.html)

## Configure a Linux Mint development workstation

Install the brightness utility and its udev rules. [Ubuntu brightnessctl source package](https://packages.ubuntu.com/source/noble/brightnessctl)

```sh
sudo apt install brightnessctl brightness-udev
```

List the backlights and check the groups of your current desktop session. [brightnessctl manual](https://manpages.debian.org/trixie/brightnessctl/brightnessctl.1.en.html)

```sh
brightnessctl -c backlight -m -l
id -nG
```

If `video` is missing and the brightness slider is disabled because the session lacks write access, add your account to the group. Sign out of the desktop and back in, then run `id -nG` again from a new terminal.

```sh
sudo usermod -aG video "$USER"
```

Use the device name from the backlight listing in the following check. If the device is still read-only after signing back in, reboot to let udev apply the installed rule as the device is added, then repeat the check.

```sh
device=amdgpu_bl1
test -w "/sys/class/backlight/$device/brightness" && echo "Backlight is writable"
```

## Test brightness on the workstation

1. Stop any running Settings instance. From the `peak-os` checkout, run `npm run dev:system` as your regular user in a terminal in your desktop session.
2. Open `http://127.0.0.1:3800/` in Firefox. Sign in as `peak` with the temporary password printed in the terminal and open **Display**. If several backlights are listed, select the device you checked above.
3. In a second terminal, run `brightnessctl -c backlight -d "$device" -m info`, setting `device` in that terminal first. Note the reported percentage, move the slider to a visibly different level, and rerun the command. Confirm that the screen changes and that Settings shows the new hardware level. Restore the original brightness after the check.
4. If the slider fails, check the terminal running `npm run dev:system` for `peakd` logs. In Firefox DevTools, open **Network** and filter for `/api/v1/display/brightness` to inspect the response to a slider change. If the slider is disabled, check the device's write access first.

During development verification on Linux Mint, `brightnessctl` reported `amdgpu_bl1,backlight,135,53%,255` and the Display API showed the same backlight at 53%. The verification environment had read-only access to the backlight, so that check covered detection and readback. The slider test above checks a physical brightness change.

## Test resolution on a Wayland workstation

In a compatible Wayland desktop session, install and run `wlr-randr` from the same terminal you use to start Settings. The command should list the active outputs and their modes. [Debian wlr-randr manual](https://manpages.debian.org/trixie/wlr-randr/wlr-randr.1.en.html)

```sh
sudo apt install wlr-randr
wlr-randr
npm run dev:system
```

In **Display**, apply another advertised mode and let the 15-second countdown expire. Verify that the previous mode returns. Apply the mode again and select **Keep changes**, then use `wlr-randr` to confirm the new current mode. Restore the original mode when you finish. On an X11 workstation, use the brightness test above.

## Display API

All endpoints are under `/api/v1/display` and return the current Display state. The state includes backlights, active outputs and their modes, any pending preview, and whether restoring the previous mode failed. A hardware list is `null` if the corresponding tool could not report its state and empty if it reported no devices.

| Request | JSON body | Behavior |
| --- | --- | --- |
| `GET /state` | None | Reads Display state. |
| `PUT /brightness` | `{ "deviceId": "intel_backlight", "brightnessPercent": 65 }` | Sets brightness from 1 through 100. |
| `POST /resolution` | `{ "outputId": "eDP-1", "modeId": "1920x1080@60.000Hz" }` | Applies an advertised mode and starts a preview. |
| `POST /resolution/{id}/keep` | `{}` | Keeps the mode for the current preview ID. |
| `POST /resolution/{id}/revert` | `{}` | Restores the mode saved for the current preview ID. |

Reads require the `display:read` scope. Writes require `display:write`, the Settings application header, and the same origin. Both require the authenticated local Settings session.
