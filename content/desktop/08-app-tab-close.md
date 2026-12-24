# App tab close requests

Peak Desktop Environment lets a bundled app request that Firefox close the tab displaying it. The app dispatches a bubbling event on its top-level document.

```js
document.dispatchEvent(new Event('PeakApp:Close', { bubbles: true }));
```

[Terminal](#terminal) sends this event after the shell exits with a numeric status and the connection closes.

The Firefox patches below use commit `16d77dc8c77d`, which added Terminal to the dock, as their base.

## Actor registration

`browser/components/DesktopActorRegistry.sys.mjs` registers `PeakApp` as a Firefox window actor with child and parent modules at `resource:///actors/PeakAppChild.sys.mjs` and `resource:///actors/PeakAppParent.sys.mjs`. Its child listens for `PeakApp:Close` with `wantUntrusted: true` so it receives DOM events dispatched by app JavaScript.

The registration applies to top-level documents in the `browsers` message manager group and matches `http://127.0.0.1/*` and `http://127.0.0.2/*`. The `safeForUntrustedWebProcess: true` flag allows the actor to run in Firefox's web content processes. The parent checks the exact origin, including the port. [DesktopActorRegistry.sys.mjs](../Peak-Desktop-Environment/browser/components/DesktopActorRegistry.sys.mjs)

<details><summary>View patch for DesktopActorRegistry.sys.mjs</summary><pre><code>@@ -79,6 +79,21 @@ let JSPROCESSACTORS = {
  * available at https://firefox-source-docs.mozilla.org/dom/ipc/jsactors.html
  */
 let JSWINDOWACTORS = {
<span class="diff-add">+  PeakApp: {</span>
<span class="diff-add">+    parent: {</span>
<span class="diff-add">+      esModuleURI: "resource:///actors/PeakAppParent.sys.mjs",</span>
<span class="diff-add">+    },</span>
<span class="diff-add">+    child: {</span>
<span class="diff-add">+      esModuleURI: "resource:///actors/PeakAppChild.sys.mjs",</span>
<span class="diff-add">+      events: {</span>
<span class="diff-add">+        "PeakApp:Close": { wantUntrusted: true },</span>
<span class="diff-add">+      },</span>
<span class="diff-add">+    },</span>
<span class="diff-add">+    matches: ["http://127.0.0.1/*", "http://127.0.0.2/*"],</span>
<span class="diff-add">+    messageManagerGroups: ["browsers"],</span>
<span class="diff-add">+    safeForUntrustedWebProcess: true,</span>
<span class="diff-add">+  },</span>
<span class="diff-add">+</span>
   Megalist: {
     parent: {
       esModuleURI: "resource://gre/actors/MegalistParent.sys.mjs",</code></pre></details>

## Content process

`PeakAppChild.handleEvent` checks that the event target is the actor's document. It then sends the parent an asynchronous `PeakApp:Close` message with no payload. [PeakAppChild.sys.mjs](../Peak-Desktop-Environment/browser/actors/PeakAppChild.sys.mjs)

<details><summary>View patch for PeakAppChild.sys.mjs</summary><pre><code>@@ -0,0 +1,11 @@
<span class="diff-add">+/* This Source Code Form is subject to the terms of the Mozilla Public</span>
<span class="diff-add">+ * License, v. 2.0. If a copy of the MPL was not distributed with this</span>
<span class="diff-add">+ * file, You can obtain one at http://mozilla.org/MPL/2.0/. */</span>
<span class="diff-add">+</span>
<span class="diff-add">+export class PeakAppChild extends JSWindowActorChild {</span>
<span class="diff-add">+  handleEvent(event) {</span>
<span class="diff-add">+    if (event.target === this.document) {</span>
<span class="diff-add">+      this.sendAsyncMessage("PeakApp:Close");</span>
<span class="diff-add">+    }</span>
<span class="diff-add">+  }</span>
<span class="diff-add">+}</span></code></pre></details>

## Browser process

`PeakAppParent.receiveMessage` accepts only `PeakApp:Close` from a top-level browsing context whose window global is still current. It reads the sender's principal origin and requires the document URI's `prePath` to equal that origin. The origin must appear in `APP_SESSION_ENV` with its corresponding environment variable present.

| App | Allowed origin | Environment variable |
| --- | --- | --- |
| Settings | `http://127.0.0.1:3800` | `PEAK_DESKTOP_SESSION_FILE` |
| Terminal | `http://127.0.0.2:3801` | `PEAK_TERMINAL_SESSION_FILE` |

These variables are set when the [Peak session](#peak-session) starts Firefox. The handler checks their presence.

Firefox finds the tab through the sender's browsing context. It takes the context's embedding browser, gets its tab browser, and resolves the tab with `getTabForBrowser`. If it finds a tab, it calls `gBrowser.removeTab(tab, { animate: true, closeWindowWithLastTab: false })`. This uses Firefox's normal tab removal path and keeps the browser window open when the app closes its last tab. [PeakAppParent.sys.mjs](../Peak-Desktop-Environment/browser/actors/PeakAppParent.sys.mjs)

<details><summary>View patch for PeakAppParent.sys.mjs</summary><pre><code>@@ -0,0 +1,40 @@
<span class="diff-add">+/* This Source Code Form is subject to the terms of the Mozilla Public</span>
<span class="diff-add">+ * License, v. 2.0. If a copy of the MPL was not distributed with this</span>
<span class="diff-add">+ * file, You can obtain one at http://mozilla.org/MPL/2.0/. */</span>
<span class="diff-add">+</span>
<span class="diff-add">+const APP_SESSION_ENV = new Map([</span>
<span class="diff-add">+  ["http://127.0.0.1:3800", "PEAK_DESKTOP_SESSION_FILE"],</span>
<span class="diff-add">+  ["http://127.0.0.2:3801", "PEAK_TERMINAL_SESSION_FILE"],</span>
<span class="diff-add">+]);</span>
<span class="diff-add">+</span>
<span class="diff-add">+export class PeakAppParent extends JSWindowActorParent {</span>
<span class="diff-add">+  receiveMessage({ name }) {</span>
<span class="diff-add">+    const context = this.browsingContext;</span>
<span class="diff-add">+    if (</span>
<span class="diff-add">+      name !== "PeakApp:Close" ||</span>
<span class="diff-add">+      !context ||</span>
<span class="diff-add">+      context.parent ||</span>
<span class="diff-add">+      !this.manager?.isCurrentGlobal</span>
<span class="diff-add">+    ) {</span>
<span class="diff-add">+      return;</span>
<span class="diff-add">+    }</span>
<span class="diff-add">+</span>
<span class="diff-add">+    const { documentPrincipal, documentURI } = this.manager;</span>
<span class="diff-add">+    const origin = documentPrincipal.originNoSuffix;</span>
<span class="diff-add">+    const sessionEnv = APP_SESSION_ENV.get(origin);</span>
<span class="diff-add">+    if (</span>
<span class="diff-add">+      !sessionEnv ||</span>
<span class="diff-add">+      !Services.env.exists(sessionEnv) ||</span>
<span class="diff-add">+      documentURI?.prePath !== origin</span>
<span class="diff-add">+    ) {</span>
<span class="diff-add">+      return;</span>
<span class="diff-add">+    }</span>
<span class="diff-add">+</span>
<span class="diff-add">+    const browser = context.embedderElement;</span>
<span class="diff-add">+    const gBrowser = browser?.getTabBrowser?.();</span>
<span class="diff-add">+    const tab = gBrowser?.getTabForBrowser(browser);</span>
<span class="diff-add">+    if (tab) {</span>
<span class="diff-add">+      gBrowser.removeTab(tab, { animate: true, closeWindowWithLastTab: false });</span>
<span class="diff-add">+    }</span>
<span class="diff-add">+  }</span>
<span class="diff-add">+}</span></code></pre></details>

## Build integration

`browser/actors/moz.build` adds both modules to `FINAL_TARGET_FILES.actors`. This installs them in the browser's actor directory so Firefox can resolve the module URLs in the registry. [moz.build](../Peak-Desktop-Environment/browser/actors/moz.build)

<details><summary>View patch for moz.build</summary><pre><code>@@ -125,6 +125,8 @@ FINAL_TARGET_FILES.actors += [
     "PageInfoPreviewChild.sys.mjs",
     "PageStyleChild.sys.mjs",
     "PageStyleParent.sys.mjs",
<span class="diff-add">+    "PeakAppChild.sys.mjs",</span>
<span class="diff-add">+    "PeakAppParent.sys.mjs",</span>
     "PluginChild.sys.mjs",
     "PluginParent.sys.mjs",
     "PointerLockChild.sys.mjs",</code></pre></details>
