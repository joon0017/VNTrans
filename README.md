# VNTrans — Python

A Windows visual novel translator written in Python with a Tkinter interface. It captures a selected desktop rectangle, recognizes text locally with Windows OCR, and displays the original text and a translation from Azure or the installed EZTrans XP engine. Screenshots stay in memory and are never saved.

The separate **쯔꾸르 / RPG Maker** tab translates text extracted directly from an already running game process, without screen capture or OCR.

## 쯔꾸르 / RPG Maker process translation

1. Run `setup.bat` once after updating. It installs Frida for temporary in-memory NW.js/RPG Maker hooks and downloads the official, checksum-verified Textractor 5.2.0 x86/x64 CLI runtimes into the project-local `textractor` directory. For an existing Python environment, install `requirements.txt` again and run `.\.venv\Scripts\python.exe prepare_textractor.py`. The packaged executable includes these runtimes.
2. Start your game as usual.
3. Configure **Translation engine**, the EZTrans folder or Azure key/region in **화면 번역 (OCR)**. These settings are shared with the game tab. Screen coordinates and OCR language settings are not needed for process translation.
4. Open **RPG Maker**, click **인스턴스 선택**, and select the game by PID, executable, window title and path. Search and refresh are available; all running processes are listed, with visible windows first. The picker does not assume every `Game.exe` is RPG Maker.
5. Click **시작** and advance the dialogue in the game. A separate viewer displays Japanese text and its Korean translation. This tab always uses Japanese → Korean, with the existing Azure or EZTrans translation engine.
6. Engine detection and hook insertion are automatic. If no Japanese text arrives after three seconds, generic Unicode GDI rendering hooks are added automatically to cover DLL-based rendering such as RGSS. When two or more text streams are detected, a **번역할 후킹 선택** window opens once. Compare each hook's name, stream ID and live original-text preview, then click **이 후킹으로 번역** or double-click a row. The selected stream's last captured text is translated immediately. English and noisy streams also appear for comparison. Use **후킹 선택…** to reopen this window, or **대사 후킹 스트림** to change streams or return to automatic selection at any time. Closing the picker keeps the current selection; it does not stop detection.
7. Close the viewer to detach from the game, close the private helper, and return to settings. The game remains running. If the selected process exits or is replaced, select it again.

**비공식 번역 표식 숨기기** is a temporary display workaround, enabled by default in the game tab. It removes only the bracketed `非公式翻訳 / Unofficial Translation` label from VNTrans text. With the supported RPG Maker screen hook, it also filters that exact label from display strings before drawing, including messages that are subsequently typed character by character. Game data, scripts and saves are not changed. Ordinary dialogue and numbers are retained. Turn this option off before starting to compare unfiltered behavior. Closing the hook restores the original display functions. Existing pixels are not erased retrospectively: advance/redraw the game screen to see the change. This hides the symptom; the original trigger for the reported label has not been established.

For supported Windows x64 MV/MZ runtimes, **RPG Maker 화면** observes final `Bitmap.drawText` calls in memory and reconstructs text from bitmaps attached to the visible scene. It reads actual drawn text after escape-code processing, joins typed characters and lines by position, excludes hidden/closed windows and clipped bitmap rows, and removes text when its bitmap is cleared or its window disappears. **RPG Maker 대사·선택지** limits this view to message, speaker-name, choice and scrolling-message windows. Choose between them in the hook picker. Start the hook and advance to the next dialogue: bitmaps drawn before attachment cannot be reconstructed retrospectively. Text already present in image assets, custom drawing paths that bypass `Bitmap.drawText`, unusual masks/transforms and partially erased glyphs may require additional engine-specific support. This is a text view, not a pixel-perfect screen replica.

These hooks are installed only in the running process. Closing the viewer restores the observed functions; a short in-memory lease also removes them if the connection is lost. **VNTrans never edits game scripts, plugins, package files or save data.** No plugin is installed into the game folder, and no restart is required.

If the screen hook API is unavailable, NW.js can fall back to the **V8 UTF-16** buffer hook. This reads completed conversion buffers without assuming V8 internal object offsets and groups distinct strings per 120 ms batch; it can include internal or off-screen text and does not promise screen matching. Native engines use Textractor; RGSS uses the GDI fallback where applicable. Legacy streams collapse phrases repeated at least three times by rendering, while the screen and V8 buffer hooks preserve repetitions present in their source. Streams containing invalid memory/control characters are excluded from automatic translation and remain available in previews for diagnosis.

**All RPG Maker versions and games are not guaranteed to work.** Unsupported NW.js/V8 exports, custom renderers and protected processes may produce no text or noisy streams. MV/MZ may expose several processes; select the process that runs the game renderer if the first selection yields no dialogue. Do not run another hooker against the same game at the same time. Match the game's elevation if process access fails. RPG Maker control codes may still appear in otherwise correctly extracted text.

Only the selected process is attached. No game files are edited, and the game is never restarted or terminated. Text and the bounded translation cache stay in memory; Azure mode sends extracted text to Azure, and EZTrans mode translates it locally. This mode does not read the clipboard. The existing OCR workflow and preset format are unchanged.

Textractor is a separate GPL-3.0 program by Artikash. Its license and source links are installed in `textractor/LICENSE.txt` and `textractor/NOTICE.txt`. See the [official release and source](https://github.com/Artikash/Textractor/releases/tag/v5.2.0) and [CLI protocol](https://github.com/Artikash/Textractor/blob/v5.2.0/host/CLI/main.cpp). Preserve the license and comply with its source-distribution requirements when redistributing the runtime.

## Offline usage with EZTrans XP
EZTrans XP is a proprietary Japanese-to-Korean translation engine. VNTrans does not include or install it, and does not modify its installation. It must be installed and working on the destination PC for offline translation. 
To use EZTrans XP, select **EZTrans XP (offline)** in the settings, and configure the capture area. The app automatically detects the installation folder; use **Browse…** if it was installed elsewhere. No Azure key or internet connection is required for local translation.


## Run the ready-made application

Double-click **`dist\VNTrans.exe`**. This standalone x64 build includes Python and its dependencies. You do not need to install Python, Visual Studio, or a compiler to run it. It targets Windows 10/11 on x64 computers; other architectures require a separate build on that architecture.

Windows OCR still needs the source language's OCR feature. Azure translation needs a key and internet access; EZTrans XP uses your installed engine offline. The first launch may take a few seconds while the bundled runtime is extracted.

## Run from Python source

1. Install **CPython 3.10–3.14** from [python.org](https://www.python.org/downloads/windows/), including **Tcl/Tk and IDLE** and the **Python launcher**. Python 3.10.6 was used for the verified build.
2. Double-click **`setup.bat`** once. It creates a project-local `.venv`, installs prebuilt packages, and downloads a portable 32-bit Python helper into `runtime32`. No Visual Studio is needed; installation explicitly prohibits compiling dependencies from source. The helper is not installed globally.
3. Double-click **`run.bat`** to open the app.

If you have multiple Python versions and the default is outside the supported range, create the environment with your preferred supported version first, for example:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe prepare_eztrans.py
.\.venv\Scripts\python.exe vntrans.py
```

## Configure a game

1. Install the source language's Windows OCR feature in Windows Settings → Time & language → Language & region → language options. Installing a display language alone may not include OCR. An administrator PowerShell can list available capabilities with `Get-WindowsCapability -Online | Where-Object Name -Like 'Language.OCR*'`.
2. Select the **Translation engine**: **Azure Translator (online)** or **EZTrans XP (offline)**.
3. Enter a preset name. For Azure, enter the source language (`ja`, `en`, `ko`, etc.), target language (`ko`, `en`, `zh-Hans`, etc.), Azure key and region. Azure usage follows the resource's pricing and quota. For EZTrans, the app sets Japanese (`ja`) → Korean (`ko`), disables Azure fields, and automatically detects the installation folder. Use **Browse…** if it was installed elsewhere.
4. Open the game in windowed or borderless mode. Click **Select screen area** and drag over the dialogue box. Escape cancels. The coordinates use physical screen pixels; monitors with negative coordinates are supported. You can also enter the rectangle manually.
5. Choose the capture interval in milliseconds: **500–60000**, with **2000** as the default.
6. Click **Save preset**. An existing name is replaced; a new name creates another preset. The dropdown restores settings for each game.
7. Click **시작**. A new window displays the original and translated text. Keep it outside the capture rectangle so the OCR does not read the app's own output. **Always on top** is available for borderless games.
8. Close the translation window to stop capture and return to settings. The interface stays responsive while an active OCR/network request finishes.

Start uses the current settings without requiring a save. The capture interval is a delay after each cycle, so processing time also contributes to the actual interval. Unchanged text skips another translation request. Failed requests are retried with a delay that grows to at most 60 seconds. Windows OCR's spaces between adjacent Japanese characters are removed before translation.

## EZTrans XP setup

On this PC, the app detected **`C:\Program Files (x86)\ChangShinSoft\ezTrans XP`** and successfully called its engine. Select **EZTrans XP (offline)**, configure your capture area, save the preset, and click **시작**. No Azure key or internet connection is required for local translation.

The chosen folder must contain `J2KEngine.dll` and the `Dat` dictionary folder. You need a working installed/activated EZTrans XP. VNTrans does not include or install the proprietary engine or its dictionaries, and does not modify its installation.

EZTrans XP's Japanese-to-Korean engine is 32-bit. A private helper process runs it using the bundled portable Python runtime, allowing the main app to stay 64-bit. Communication uses local pipes; no HTTP server or listening port is opened. The helper is kept alive while the viewer runs, and closed when you stop translation. A stuck translation times out and stops the helper; close the viewer and start again to reload the engine.

For a command-line installation check, run `.\.venv\Scripts\python.exe vntrans.py --check-eztrans`. The packaged executable also accepts `--check-eztrans` and returns exit code 0 on success, or 1 on failure.

## Saved settings and privacy

Presets are stored in `%LOCALAPPDATA%\VNTrans\presets.json`. The API key is saved separately in `key.dat`, encrypted using Windows DPAPI for the current Windows account. The key is shared across presets; each preset has its own translation engine, EZTrans folder, region, languages, area and interval. Click **Save preset** after editing the key to persist it. Old presets default to Azure.

The Python version reads the previous C++ version's preset and key formats. Copying an encrypted key to a different Windows account will not make it readable.

In Azure mode, only recognized text is sent to Azure over HTTPS. In EZTrans mode, recognized text is processed locally. OCR runs locally in both modes. Screenshots and text history are not written to disk. A packaged executable extracts program libraries to a temporary folder when launched; these are application files, not screenshots.

## Build another executable

After running setup, double-click **`build_exe.bat`**. It uses PyInstaller to produce **`dist\VNTrans.exe`**, without Visual Studio. Distribute that executable. Rebuild after changing Python source. Build on the intended Windows architecture with a Python interpreter of that architecture.

Equivalent commands:

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: "pyinstaller>=6,<7"
.\.venv\Scripts\python.exe prepare_eztrans.py
.\.venv\Scripts\python.exe prepare_textractor.py
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name VNTrans --collect-submodules winrt --collect-all frida --add-data "runtime32;runtime32" --add-data "textractor;textractor" --add-data "eztrans_helper.py;." vntrans.py
```

## Limitations

- OCR accuracy depends on font, contrast, size and layout. Stylized or vertical Japanese text can be read poorly. Text that appears character by character can trigger partial translations.
- Capture reads visible desktop pixels. Covered, minimized, protected or exclusive fullscreen games can produce wrong or black images. Use windowed/borderless mode and keep the dialogue visible.
- Reselect the area after moving the game or changing monitor layout or scaling. Width and height must be 10–4096 pixels and fit the desktop and OCR engine limit.
- EZTrans XP supports Japanese → Korean with the original CP932/CP949 encodings. Symbols its engine cannot represent are replaced. Choose Azure for other language pairs.
- The proprietary EZTrans engine is not bundled; it must be installed and working on the destination PC.

## Verification

Verified on this Windows computer with Python 3.10.6:

- Twenty-seven automated tests covering invalid settings and monitor bounds, Unicode and empty-key DPAPI encryption, preset persistence, corrupted settings, Azure UTF-8 requests/responses, rate-limit errors, provider validation, old-preset compatibility, hook output parsing, multiline text, process identity, stream selection, selection replay, bounded previews, repetition handling, V8 multiline grouping, visible draw collection, hidden-window exclusion, clearing, exact-label filtering, source-data preservation and detach behavior. The injected-script tests use Node when available.
- Actual desktop capture and actual Windows OCR of an in-memory rendered text image, with a simulated translation response. Verified repeated text triggers one translation request and the worker stops cleanly.
- GUI startup, area-selector cancellation, original/translation pane updates, and return to settings when capture stops.
- Actual installed EZTrans translations, multiline text, repeated calls, helper cleanup, and Japanese OCR → Korean translation without calling Azure.
- EZTrans settings behavior and viewer startup with no Azure key.
- A standalone executable build, followed by launching/closing the packaged settings window and calling the installed EZTrans engine through the packaged helper successfully.
- RPG Maker tab, process picker, fixed Japanese-to-Korean settings, hook viewer updates, stream discovery and return to settings; actual x86/x64 GDI text extraction and automatic fallback through the real EZTrans engine using isolated synthetic targets. Both hook runtimes and the Textractor license were verified inside the rebuilt executable.

A live Azure translation has not been tested because no Azure key was supplied. Translation response/error handling is tested with simulated responses. Multi-monitor selection at different DPI settings and live game capture still need testing on the intended setup.

Run the tests from the project root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe tests\windows_smoke.py
.\.venv\Scripts\python.exe tests\hook_smoke.py
.\.venv\Scripts\python.exe tests\exe_smoke.py
```

The Windows smoke test briefly opens GUI windows and needs access to an interactive Windows desktop, installed English/Japanese OCR, and EZTrans XP. It makes no translation API calls and saves no screenshots. The executable smoke test requires an existing build and EZTrans installation.

The hook smoke test creates its own isolated GDI text-rendering targets, checks real x86/x64 injection and text extraction, and checks automatic fallback → Japanese-to-Korean EZTrans translation. It detaches before terminating only its own test children. Actual RPG Maker game compatibility still requires testing with the intended games.

## Files

- `vntrans.py`: Tkinter settings, presets UI, area selection and translation viewer.
- `vntrans_core.py`: configuration, encrypted key storage, OCR worker and translation client.
- `eztrans_bridge.py`, `eztrans_helper.py`: automatic installation detection and the local 32-bit engine bridge.
- `prepare_eztrans.py`: downloads the official portable Python helper runtime.
- `game_hook.py`: process enumeration, PID identity validation, x86/x64 Textractor bridge, stream selection and hook translation worker.
- `v8_hook.py`: NW.js/V8 completed UTF-16 buffer hook and redraw suppression.
- `rpgmaker_screen.py`: temporary in-memory MV/MZ draw observation, visible scene snapshots and restoration; contains no game-file writes.
- `text_cleanup.py`: exact-label display cleanup, without writing back to game data.
- `prepare_textractor.py`: installs the checksum-verified official x86/x64 hook runtimes.
- `requirements.txt`: prebuilt Python dependencies.
- `setup.bat`, `run.bat`, `build_exe.bat`: install, launch and package scripts.
- `tests/`: automated and Windows integration checks.

## References

- [PyWinRT OCR package and prebuilt wheels](https://pypi.org/project/winrt-Windows.Media.Ocr/)
- [PyWinRT asynchronous API usage](https://pywinrt.readthedocs.io/en/stable/types.html)
- [Azure Translator REST quickstart](https://github.com/MicrosoftDocs/azure-ai-docs/blob/main/articles/ai-services/translator/text-translation/quickstarts/rest-api.md)
- [EZTrans integration API signatures](https://github.com/sokcuri/araltrans02/blob/master/Translator/ezTransXP/ezTransXP.h)
- [Official bundled Python 3.13.16 distribution](https://www.python.org/ftp/python/3.13.16/)
