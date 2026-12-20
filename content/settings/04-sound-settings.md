# Sound settings

**Sound** controls the volume and mute state of the current default playback output. Settings accepts whole percentages from 0% through 100% and displays higher levels reported by the system. Volume and mute are independent. Changing the volume while muted sets the level that will take effect when the output is unmuted.

<h2 id="use-sound-from-a-linux-workspace">System integration</h2>

The Settings client sends same-origin JSON requests to `peakd`, which uses `wpctl` as its sole audio interface. The `@DEFAULT_AUDIO_SINK@` alias resolves to the PipeWire session's current default playback output on each command. Sound uses live audio in every runtime, including when Wi-Fi runs in demo mode.

`peakd` runs as the logged-in user and passes the session environment, including `XDG_RUNTIME_DIR`, to the subprocess. Sound requires `/usr/bin/wpctl`, a reachable PipeWire session and a usable default output. The packaged desktop session declares `pipewire-audio` as a dependency. [Session launcher](../peak-os/packaging/debian/session/peak-session.mjs), [Debian package recipe](../peak-os/packaging/debian/build-packages.sh).

## API

| Request | Scope | JSON body | HTTP 200 result |
| --- | --- | --- | --- |
| `GET /api/v1/sound/state` | `sound:read` | None | Current output state. |
| `PUT /api/v1/sound/volume` | `sound:write` | `{ "volumePercent": 35 }` with an integer from 0 through 100. | Output state read back after writing the absolute level. |
| `PUT /api/v1/sound/mute` | `sound:write` | `{ "muted": true }` to mute or `{ "muted": false }` to unmute. | Output state read back with the requested mute flag confirmed. |

Every successful response uses the same shape, such as `{ "volumePercent": 35, "muted": false }`. The response percentage is a nonnegative integer and can exceed 100. The routes reject query parameters and extra fields in write bodies before invoking Bash. [Shared contracts](../peak-os/packages/contracts/src/index.ts), [Sound routes](../peak-os/services/peakd/src/modules/sound/sound.routes.ts).

All endpoints require the `peak_session` cookie issued by `POST /api/v1/session`. Sound scopes require an authenticated local session through the terminal-issued credential or the packaged desktop bootstrap. The bootstrap and both `PUT` requests require a matching `Origin` and `X-Peak-App: settings`. JSON bodies use `Content-Type: application/json`. [Local session code](../peak-os/services/peakd/src/auth/local-session.ts).

## Backend Bash commands

The backend runs these commands to read the output, set its volume to 35%, mute it and unmute it, respectively.

```bash
/bin/bash -p -c 'exec /usr/bin/wpctl get-volume @DEFAULT_AUDIO_SINK@' --
/bin/bash -p -c 'exec /usr/bin/wpctl set-volume @DEFAULT_AUDIO_SINK@ "${1}%" --limit 1.0' -- 35
/bin/bash -p -c 'exec /usr/bin/wpctl set-mute @DEFAULT_AUDIO_SINK@ "$1"' -- 1
/bin/bash -p -c 'exec /usr/bin/wpctl set-mute @DEFAULT_AUDIO_SINK@ "$1"' -- 0
```

`peakd` uses Node's `execFile` with fixed Bash command strings and passes validated write values as separate arguments. It sets `LC_ALL=C`, clears `BASH_ENV` and applies a 1.5-second timeout and a 4 KiB output buffer limit per command. The reader converts a line such as `Volume: 0.35 [MUTED]` to `{ "volumePercent": 35, "muted": true }` by multiplying the level by 100, rounding to a whole percentage and checking for `[MUTED]`.

The daemon serializes volume and mute writes with their readbacks and allows one waiting write behind the active operation. A volume write returns the level that `wpctl` reports after the change. A mute write also checks that the reported flag matches the request. [Sound provider](../peak-os/services/peakd/src/modules/sound/sound.provider.ts).

## Refresh and failures

Settings reads the system state when Sound becomes visible and every two seconds while it is visible and idle. This picks up changes made elsewhere. The client coalesces rapid slider changes and retains the most recent pending value for each control. After a failed write it refreshes the system state. If the read fails, Settings marks output volume unavailable and disables both controls. [Sound state hook](../peak-os/apps/settings/src/modules/sound/useSound.ts).

The API returns errors as JSON with `error.code` and `error.message`.

| HTTP status | Code | When it occurs |
| --- | --- | --- |
| 400 | `INVALID_REQUEST` | The request fails input validation. |
| 401 | `UNAUTHORIZED` | The Settings session is missing or expired. |
| 403 | `FORBIDDEN` | The request fails origin, app header or local access checks. |
| 503 | `AUDIO_UNAVAILABLE` | The state read cannot reach or identify a usable output, or a write readback fails or returns empty output. |
| 502 | `VOLUME_CHANGE_FAILED` or `MUTE_CHANGE_FAILED` | The queue is full, a write fails while the output remains readable, a write readback returns nonempty but unrecognized output, or the reported mute flag differs from the request. |
