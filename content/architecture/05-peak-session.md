# Peak session

`peak-session` is the Debian package that starts and supervises the Peak OS desktop after login. Its launcher, `/usr/lib/peak-session/peak-session.mjs`, runs as the signed-in Linux user. It starts `peakd`, waits for Settings to become available, and then starts the Peak Desktop Environment browser under the Cage Wayland compositor.

## Login and startup

1. The package installs a `greetd.service` drop-in at `/usr/lib/systemd/system/greetd.service.d/peak.conf`. Before `greetd` starts, `peak-greetd-config` writes `/run/peak-greetd/config.toml` for virtual terminal 1. On an installed system, `agreety` prompts for a Linux account and runs the launcher after sign-in. On a live boot, the generated configuration also starts an automatic initial session if the `peak-live` account exists.
2. The launcher checks that it is running as a non-root user with `XDG_RUNTIME_DIR` set. It prepares the browser profile and creates a private directory for this login.
3. The launcher starts `peakd` with the packaged Node.js runtime and the NetworkManager Wi-Fi provider. The daemon checks that its login session is active, local, attached to a seat, and owned by the daemon’s user. After binding to `127.0.0.1:3800`, it reports readiness to the launcher. If the daemon exits first or readiness takes more than 60 seconds, startup fails.
4. The launcher starts Cage with `peak-cage-client`. The client records the Wayland socket name for Display settings, then launches Peak Desktop Environment with its dedicated browser profile in kiosk mode. Settings opens at `http://127.0.0.1:3800/`. On a detected virtual machine, the launcher selects Cage’s Pixman renderer.

See the [Debian image startup sequence](#debian-image--session) for the installed and live boot flows.

## How Settings signs in

The launcher generates a credential for the desktop login. It passes the credential to `peakd` over standard input and leaves a user-only file for Firefox to read. Firefox removes the file after reading it and supplies the credential through privileged browser code when the Settings page posts to the same-origin `/api/v1/session` endpoint.

`peakd` accepts this bootstrap credential once, within two minutes of installing its session handler. It issues a browser session cookie and checks that the original Linux login is still active when Settings uses a protected API. Signing into Linux is the user-facing login step for packaged Settings. See the [browser and daemon boundary](#security--browser-and-daemon-boundary) for the request checks.

## Runtime files and browser profile

| Location | Purpose |
| --- | --- |
| `/run/peak-greetd/config.toml` | Generated `greetd` configuration for the current boot. |
| `$XDG_RUNTIME_DIR/peak-desktop-*/settings-auth` | Temporary bootstrap credential file with mode `0600`. Firefox removes it after reading it. |
| `$XDG_RUNTIME_DIR/peak-desktop-*/terminal-auth` | Terminal credential file with mode `0600`, passed to Firefox through `PEAK_TERMINAL_SESSION_FILE`. Firefox removes it after reading it. |
| `$XDG_RUNTIME_DIR/peak-desktop-*/terminal-gateway-auth` | The gateway’s copy of the Terminal credential with mode `0600`, passed to `peakd` through `PEAK_TERMINAL_GATEWAY_FILE`. `peakd` removes it after reading it. |
| `$XDG_RUNTIME_DIR/peak-desktop-*/terminal.sock` | Backend socket passed to `peakd` and the Terminal backend through `PEAK_TERMINAL_SOCKET`. |
| `$XDG_RUNTIME_DIR/peak-desktop-*/wayland-display` | Socket name published by the Cage client. The daemon uses it to reach Cage for resolution changes. |
| `$XDG_DATA_HOME/peak-desktop-environment` | Dedicated browser profile. If `XDG_DATA_HOME` is unset, the base directory is `~/.local/share`. The profile persists across logins on an installed system. |

Each login gets a new `peak-desktop-*` directory. When Cage exits, `peakd` fails, or the launcher receives a termination signal, the launcher stops its remaining child processes. It allows up to 4.5 seconds for shutdown before force-stopping any remaining children. It then removes the private runtime directory.

## App tab close requests

Firefox uses the session environment to identify which bundled apps can request to close their own tabs. See [App tab close requests](#app-tab-close).

## Terminal backend

The launcher starts one Terminal backend for each desktop login, including the live session. It supplies a login-specific prefix through `PEAK_TERMINAL_SCOPE` so it can ask the user’s systemd manager to stop the login’s remaining Terminal scopes before restarting a failed backend or completing shutdown. The browser depends on Settings readiness to start. Terminal’s backend is supervised independently and can recover while the desktop stays open. See [Terminal shell startup and cleanup](#terminal--shell-startup-and-cleanup) and [Terminal browser authorization](#terminal--http-and-browser-authorization).

## Diagnose startup

From another console on the installed system, inspect the greeter service and its log for the current boot. Journal access depends on the account’s permissions.

```sh
systemctl status greetd.service
journalctl -b -u greetd.service
```

If the login prompt works but the desktop never appears, check for a `peakd` startup error before `Peak Settings could not start.` The daemon must be ready before Cage opens the browser. If the browser opens and Display reports that resolution controls are unavailable, see [Display system integration](#display-settings--system-integration) for the Wayland requirements.

[Debian package recipe](../peak-os/packaging/debian/build-packages.sh) · [Session launcher source](../peak-os/packaging/debian/session/peak-session.mjs) · [Greeter configuration source](../peak-os/packaging/debian/session/peak-greetd-config)
