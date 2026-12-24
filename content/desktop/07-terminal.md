# Terminal

Open **Terminal** from the Peak dock. As soon as the page loads, Terminal starts the interactive shell configured for your Linux account in your home directory. On the live ISO, that account is `peak-live`. A shell keeps running while its tab is in the background. Closing or reloading the tab ends the shell and stops the jobs in its process scope. When the shell exits with a numeric status, Terminal closes its tab after the connection closes. If a signal ends the shell or the connection fails, Terminal shows the result and you can reload the tab to start a fresh session.

The console fills the window below the title bar while the shell is running. Connection and exit messages appear along the bottom when needed.

Select text in the console and press <kbd>Ctrl</kbd>+<kbd>C</kbd> to copy it. Press <kbd>Ctrl</kbd>+<kbd>V</kbd> to paste from the system clipboard. With no text selected, <kbd>Ctrl</kbd>+<kbd>C</kbd> interrupts a foreground command. You can resize the workspace while running full-screen programs such as `top`. Terminal works offline in live and installed sessions.

## How it works

Terminal has its own backend process. Firefox runs the interface, `peakd` serves the frontend and authorizes connections, and the Terminal backend creates and manages the Linux shells. One backend serves the desktop login. Each active Terminal tab gets a separate shell, pseudoterminal (PTY), and systemd user scope.

```text
Firefox tab (React + xterm.js)
    │ HTTP for assets and authorization, WebSocket for the live stream
    ▼
peakd Terminal gateway (127.0.0.2:3801)
    │ WebSocket over the login's private terminal.sock
    ▼
Terminal backend (Node.js + node-pty)
    │ Linux PTY master ↔ slave
    ▼
User shell and its jobs (systemd user scope)
```

The two WebSockets carry traffic in both directions. The connection to the backend comes from `peakd` and uses a socket path set by the launcher. Settings stays on `127.0.0.1:3800`. The separate Terminal origin keeps shell access outside the browser origin that serves Settings and Help.

## Technology stack

| Component | Tools and responsibilities |
| --- | --- |
| `peak-os/apps/terminal` | TypeScript, React 19, and Vite 7 with the `/terminal/` base path. xterm.js 6 renders terminal escape sequences and handles input and browser clipboard events. `@xterm/addon-fit` and a `ResizeObserver` fit the grid to the workspace. The app uses shared Peak UI tokens, xterm.js screen-reader mode, and a 1,500-line scrollback held in the tab. |
| `peak-os/services/peakd/src/modules/terminal` | A dedicated Fastify 5 instance in `peakd`. `@fastify/static` serves the compiled app. `ws` 8 handles the HTTP upgrade and relays WebSocket messages to the backend. |
| `peak-os/services/terminal` | A separate TypeScript service running on packaged Node.js 26. It uses Node’s HTTP server and `ws` 8 over a Unix socket. `node-pty` 1.1.0 provides native Linux PTY access. The systemd user manager tracks each shell and its jobs. |
| `peak-os/packages/contracts` | `@peak-os/contracts` supplies shared Zod schemas, inferred TypeScript types, error codes, routes, and transport limits. |
| `Peak-Desktop-Environment` | The Firefox dock opens a foreground Terminal tab when `PEAK_TERMINAL_SESSION_FILE` is present. `BrowserGlue.sys.mjs` handles proof of desktop authorization in privileged browser code. |

A PTY gives interactive programs a terminal device, terminal dimensions, and job control. A pair of ordinary stdin and stdout pipes would lack those terminal semantics. A full-duplex WebSocket lets program output, input, and resize messages travel independently as they happen. Binary messages preserve terminal bytes and JSON messages give the control protocol a typed structure.

## HTTP and browser authorization

All browser requests below go to `http://127.0.0.2:3801`. On load, the frontend runs the two authorization requests and attempts the WebSocket upgrade to start a shell.

| Request | Purpose |
| --- | --- |
| `GET /terminal/` and `GET /terminal/assets/…` | `peakd` returns the built HTML, JavaScript, and CSS. Assets load locally, including offline. |
| `POST /api/apps/terminal/v1/challenge` | The gateway returns `{ "challenge": "…" }` for a same-origin request from an active desktop login. A challenge is random, single-use, and valid for 30 seconds. The gateway holds up to 32 unexpired challenges and returns HTTP `429` when that limit is reached. |
| `POST /api/apps/terminal/v1/session` | The frontend submits the challenge in the JSON body and in `X-Peak-Terminal-Challenge`. Firefox adds `X-Peak-Terminal-Proof`. On success the gateway responds with HTTP `204` and sets or reissues the Terminal cookie. An invalid proof returns `401`. |
| `GET /api/apps/terminal/v1/stream` with WebSocket upgrade | The browser sends the cookie with the upgrade. The gateway checks the origin, cookie, and active login. It returns `403` if authorization fails or `429` if all four stream slots are in use. A successful upgrade switches to WebSocket message exchange. |

At login, `peak-session` generates a random 32-byte credential and writes it as base64url to two private files with mode `0600`. Firefox and `peakd` each read and remove their copy. Firefox signs only the expected `POST /session` request initiated by a top-level document on the Terminal origin. The proof is HMAC-SHA-256 of the challenge, a newline, and the absolute session endpoint. Firefox keeps the key in privileged browser code and attaches the proof directly to the request. The gateway validates the proof and consumes the challenge before issuing the cookie.

`peak_terminal_session` is an opaque `HttpOnly`, `SameSite=Strict` session cookie scoped to `/api/apps/terminal/v1`. It authorizes the browser, so several tabs can use the same cookie while each opens its own shell stream. The gateway holds up to 32 session tokens in memory and evicts the oldest when issuing another at capacity. The gateway clears its tokens and challenges when it observes an inactive login or a failed login check. `loginctl` must report an active, local session on a seat with the daemon’s user ID. The gateway also checks `Host`, API and upgrade `Origin`, and same-origin fetch metadata when supplied. Content Security Policy, frame denial, and same-origin resource headers protect the Terminal page and assets. See [Security](#security) for the system-wide browser boundary.

## WebSocket protocol

The browser connects to `ws://127.0.0.2:3801/api/apps/terminal/v1/stream`. After it receives a valid `open` message, `peakd` opens a second WebSocket to `/stream` over the private Unix socket and forwards the message. The backend validates control messages and owns the PTY. The gateway relays messages in both directions and closes both connections when either side disconnects.

| Direction | Message | Effect |
| --- | --- | --- |
| Browser → backend | `{ "type": "open", "cols": 80, "rows": 24 }` | First message on each stream. Creates a PTY at the requested size and starts one shell. Sizes are integer values of 2–500 columns and 1–300 rows. |
| Backend → browser | `{ "type": "ready" }` | The systemd scope became active. The app enables input, sends its current dimensions, and focuses the emulator. |
| Browser → backend | Binary input | xterm.js emits keyboard and pasted text as UTF-8 bytes and forwards its binary input events as raw bytes. The backend writes them to the PTY master. |
| Backend → browser | Binary output | The backend reads the PTY master. xterm.js interprets the bytes as text and terminal control sequences. |
| Browser → backend | `{ "type": "resize", "cols": 100, "rows": 30 }` | Updates the PTY size so programs such as `top` can redraw when the workspace changes. |
| Browser → backend | `{ "type": "ack", "totalBytes": 4096 }` | Reports the cumulative output bytes processed by xterm.js. The backend checks that the count never decreases or exceeds the bytes sent. |
| Backend → browser | `{ "type": "exit", "code": 7, "signal": null }` | Reports a numeric exit status or signal and closes the stream. The unused field is `null`. The backend allows up to one second to drain queued output. |
| Gateway or backend → browser | `{ "type": "error", "code": "START_FAILED" }` | Reports a stream failure and closes the connection. The app shows the failure in the status. |

Both WebSocket servers cap incoming messages at 64 KiB and disable compression. The client splits input into 64 KiB chunks and rejects a write that would put its browser send queue over 1 MiB. The relay checks for more than 1 MiB of pending sends on either leg. The backend sends at most 256 KiB of unacknowledged output. It pauses PTY reads when that window fills and resumes below 128 KiB. If queued output exceeds 512 KiB, it ends the stream with `STREAM_TIMEOUT`. This bounds memory use when programs print faster than the browser can render.

The gateway allows five seconds for `open` and backend connection setup, with a three-second timeout on the backend upgrade. The backend has its own five-second startup timer. The gateway rechecks the cookie and login every two seconds and sends a WebSocket ping about every ten seconds. A failed authorization check or a missing pong closes the relay and triggers shell cleanup. The main stream failures report `BACKEND_UNAVAILABLE`, `INVALID_MESSAGE`, `START_FAILED`, or `STREAM_TIMEOUT`.

## Shell startup and cleanup

1. **Desktop login.** [Peak session](#peak-session) starts the backend alongside `peakd` in live and installed sessions. The backend requires Linux, an unprivileged user, a private runtime directory owned by that user, and executable `systemd-run`. It binds `$XDG_RUNTIME_DIR/peak-desktop-*/terminal.sock` with owner-only access. The gateway points to that socket for this login.
2. **PTY and scope.** The backend reads the account’s home directory, user name, and shell from the operating system. It requires an absolute, executable shell path and rejects the disabled shell entries `/usr/sbin/nologin` and `/bin/false`. It uses `node-pty` to launch `/usr/bin/systemd-run --user --scope --quiet --unit <scope> -- <shell>` in the home directory with the initial grid dimensions. The scope name is `peak-terminal-<login-id>-<uuid>.scope`.
3. **Shell environment.** The backend supplies `HOME`, `USER`, `LOGNAME`, `SHELL`, `PATH=/usr/local/bin:/usr/bin:/bin`, `LANG` (default `C.UTF-8`), `TERM=xterm-256color`, and `COLORTERM=truecolor`. It passes through `XDG_RUNTIME_DIR` and `DBUS_SESSION_BUS_ADDRESS` when available. The process runs with the desktop account’s Linux permissions. The backend checks the user manager for `ActiveState=active` before sending `ready`.
4. **Interactive I/O.** The backend holds the PTY master and the shell uses the slave as its terminal. The Linux terminal driver handles control characters. With no selection in Terminal and the usual terminal settings, <kbd>Ctrl</kbd>+<kbd>C</kbd> generates `SIGINT` for the foreground process group. Terminal scrollback lives in xterm.js and shell history follows the configured shell’s own settings.
5. **Session end.** Closing or reloading the tab closes the WebSocket. A disconnect, loss of login authorization, backend shutdown, or normal shell exit also ends the stream. The backend kills the PTY child if it is still running and stops the entire scope with `systemctl --user stop`, falling back to `systemctl --user kill --signal=KILL` if stopping fails. This reaches background jobs still in the scope. Reloading the tab creates a fresh PTY and scope. The four-stream cap applies at both the gateway and the backend.
6. **Backend failure or logout.** When the backend exits, `peak-session` stops any leftover scopes for that login and removes its socket. During an active desktop session it waits one second before restarting the backend. The user can open a fresh shell after it restarts. At desktop shutdown the launcher waits for cleanup and removes the private runtime directory. The user manager can find and stop the jobs in each scope even after a backend crash.

## Development and packaging

With the Peak OS workspace dependencies installed, start the frontend from the `peak-os` checkout.

```sh
cd ~/PeakOS/peak-os
npm run dev:terminal
```

Open `http://127.0.0.1:5174/terminal/`. The command builds the contracts workspace and starts Vite on port `5174`. This preview provides the layout and emulator. To start a real shell, use the packaged desktop with its Terminal gateway, Firefox authorization, and backend running. Both the live ISO and an installed Peak OS system provide that environment.

`npm run build` in `peak-os` builds the Vite frontend and compiles the daemon and backend with TypeScript. The Debian image installs these pieces together.

| Package | Installed Terminal component |
| --- | --- |
| `peak-os` | Compiled frontend under `/usr/lib/peak-os/apps/terminal/dist/`, the gateway inside `peakd`, and the shared runtime dependencies. |
| `peak-terminal` | `/usr/lib/peak-os/services/terminal/dist/server.js` and the native `node-pty` module. The amd64 packaging step checks that this module loads with the packaged Node runtime. |
| `peak-node-runtime` | Pinned Node.js executable at `/usr/lib/peak-node-runtime/bin/node`. |
| `peak-session` | Login launcher at `/usr/lib/peak-session/peak-session.mjs`. It creates credentials, starts the backend, and supervises cleanup. |
| `peak-desktop-environment` | Firefox dock entry and privileged request signing. |

For startup failures, check `journalctl -b -u greetd.service` from a console with journal access. `Terminal could not start.` comes from the gateway startup path. `Peak Terminal backend exited. Restarting it.` comes from the launcher and indicates that existing streams were lost. See [Peak session diagnostics](#peak-session--diagnose-startup).

## Verify Terminal

1. After the desktop opens, launch Terminal from the dock. Run `tty`, `id -un`, and `pwd` to confirm that the shell starts automatically, has a PTY, and uses the desktop account and its home directory. Expect `peak-live` on the live ISO or your login name on an installed system.
2. Run `stty size` before and after resizing the workspace. Open `top` to check interactive redraw, then quit it with <kbd>Q</kbd>.
3. Select some console output, copy it with <kbd>Ctrl</kbd>+<kbd>C</kbd>, and paste it at the prompt with <kbd>Ctrl</kbd>+<kbd>V</kbd>. Check that the selected text appears at the prompt. Clear the input before proceeding.
4. Run a harmless foreground process such as `sleep 60` and interrupt it with <kbd>Ctrl</kbd>+<kbd>C</kbd> with no text selected. Check that the prompt returns.
5. In Bash, run `xit` to produce a command-not-found error, then run `exit`. Confirm that the Terminal tab closes. Open Terminal again from the dock and confirm that the new shell starts in your home directory.
6. In separate sessions, run `exit 7` and `exit 0`. Confirm that the Terminal tab closes each time.
7. In Bash, run `kill -KILL "$$"` to end the shell by signal. Confirm that Terminal displays the signal and keeps the tab open. Reload the tab to start a fresh session.
8. Test again with networking disabled. Terminal and [Settings](#getting-started) both load from local assets.

