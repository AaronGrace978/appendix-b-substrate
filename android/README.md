# Appendix B for Android

The native phone client supports Android 8 and later on 64-bit ARM and x86 devices. Use a current Android System WebView. The v1.2.1 APK is unsigned and must be signed before installation. For the earlier installable client, use the [signed v1.0.3 APK](https://github.com/AaronGrace978/appendix-b-substrate/releases/tag/v1.0.3) after checking its SHA-256 digest. Android may ask you to allow installation from your download app. You can revoke that permission afterwards.

## First session

1. Open **Lab** and choose **Check & save**. The example contains a true multiplication and a false primality claim. Evidence should show both results offline.
2. In **Model**, choose OpenAI, Anthropic, OpenRouter or Ollama Cloud. Enter your own key and model ID or browse models. The key lasts for this session. Cloud use can cost money.
3. Choose a starter in Chat or type a question. Tap **Adaptive** to cycle through the adaptive, fixed Protocol and standard modes. Python can be turned off independently. Only tap Send when you are ready to share the current conversation with the provider.
4. **Projects** creates or branches a local notebook. Save Markdown or JSON using the system document picker. **Evidence** shows per-claim findings, including inconclusive claims. A paused turn can be resumed after changing providers or replenishing a quota.

The phone runs the trusted bridge in Chaquopy. Model Python runs separately in a fresh WebView worker using packaged Pyodide. The worker receives the snippet only. File access, external loads and content access are disabled. Worker startup counts toward the 15-second probe budget. A script reading `DEEP_VERIFY` can earn a second pass of 90 seconds after successful assertions. The same [campaign records](../CAMPAIGNS.md) and evidence exports are available through projects. The worker has no JavaScript-to-Java bridge. WASM Python and desktop CPython support different subsets of the standard library. Treat all generated code as untrusted. Successful execution alone cannot certify the result.

Source builds from 1.1.0 also have **Integer property** in Lab. Check up to 10,000 integers offline with Python and SQLite. Use Evidence to replay the result or export a check or report for the desktop app and CLI. The signed 1.0.3 APK predates these additions.

The full external engine panel, local Ollama and comparative experiments are on desktop. Projects are app-private SQLite records, with no automatic cross-device sync. Deleting the app removes local projects. Export first.

## Build from source

Use JDK 21, Gradle 8.13, Android SDK platform and build tools 35, Python 3.12 available as `python3.12`, and Node 22 or newer. From this directory run

```sh
npm ci --ignore-scripts
gradle assembleRelease assembleDebug assembleDebugAndroidTest
```

Run `bash android/smoke.sh` from the repository root against a fresh API 35 emulator. The test opens the app, saves a local check, checks the ledger, runs a Python fraction calculation and opens the project list.

The release build is unsigned by design. Sign it with the existing private release key using Android Build Tools `apksigner`. Use the same key and increment `versionCode` for every upgrade. Never commit the keystore, password or a signed build. The signed APK is distributed directly through GitHub.

## Runtime sources

- [Chaquopy](https://github.com/chaquo/chaquopy) runs the shared trusted Python modules.
- [Pyodide 0.27.7](https://github.com/pyodide/pyodide/tree/0.27.7) supplies the offline worker under MPL-2.0 and the licenses of its bundled components. The package version and integrity are recorded in `package-lock.json`. `bundle.cjs` concatenates the launcher, module factory and local data with our own worker without editing the upstream files.
- [CPython](https://github.com/python/cpython) is distributed under the Python Software Foundation license. [Certifi](https://github.com/certifi/python-certifi) provides the Mozilla trust bundle for provider HTTPS.

Choose **Repair in new run** on a failed assertion to test trusted edits locally or send the original failure to your model. A fresh probe is required. The original result remains Inconclusive.
