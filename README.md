# EditByVoice

A background voice-control tool for **Mozilla Firefox** on Windows. Click buttons, follow links, and navigate browser history by voice without minimizing a game or fullscreen app on your main monitor.

## Download & Run (No Python Required)

1. Go to **[Releases](../../releases)** on the right and download **`EditByVoice-Windows-x64.zip`**.
2. Extract the archive into any folder.
3. Launch **`EditByVoice.exe`**.
   > The app automatically finds your installed Firefox and restarts it with the remote debugging port (`9222`) enabled.

Download the vosk-model-small-ru-0.22 speech recognition model from the official Vosk website and extract it into the project root.

## Voice Commands

Click commands are triggered **only after the wake word «нажми»** (you can say the phrase continuously or pause briefly after the wake word):

* **`нажми [button text]`** — finds and clicks a button or link on the active tab (e.g., *«нажми далее»*, *«нажми следующий вопрос»*).
* **`нажми [number]`** — converts spoken numbers into digits and clicks the matching item (e.g., *«нажми пять»*, *«нажми двадцать три»*, *«нажми второй»*).
* **`назад`** / **`вперед`** — navigates backward or forward in the active tab's history.
* **`стоп`** / **`выход`** — shuts down the application cleanly.

## Building from Source

Requires Python 3.11+ and `uv` (or `pip`).

1. Install dependencies:
   ```powershell
   uv sync
