# EditByVoice

A background voice-control tool for **Mozilla Firefox** on Windows. Click buttons, follow links, and navigate browser history by voice without minimizing a game or fullscreen app on your main monitor.

## Download & Run (No Python Required)

1. Go to **[Releases](../../releases)** on the right and download **`EditByVoice-Windows-x64.zip`**.
2. Extract the archive into any folder (the speech recognition model is already included).
3. Launch **`EditByVoice.exe`**.
   > The app automatically finds your installed Firefox and restarts it with the remote debugging port (`9222`) enabled.

## Default Voice Commands (Russian)

Click commands are triggered **only after the wake word «нажми»** (you can say the phrase continuously or pause briefly after the wake word):

* **`нажми [button text]`** — finds and clicks a button or link on the active tab (e.g., *«нажми далее»*, *«нажми следующий вопрос»*).
* **`нажми [number]`** — converts spoken numbers into digits and clicks the matching item (e.g., *«нажми пять»*, *«нажми двадцать три»*, *«нажми второй»*).
* **`назад`** / **`вперед`** — navigates backward or forward in the active tab's history.
* **`стоп`** / **`выход`** — shuts down the application cleanly.

## Language Customization (English & Other Languages)

By default, the app is configured for Russian (`vosk-model-small-ru-0.22`), **but you can easily switch it to English or any other language supported by Vosk**:

1. Download a model for your language from the [Vosk Models page](https://alphacephei.com/vosk/models) (for example, `vosk-model-small-en-us-0.15` for English) and extract it into the application folder.
2. Open `src/editbyvoice/voice_clicker.py` and update the model path and command keywords at the top of the file:

```python
MODEL_PATH = os.path.join(BASE_DIR, "vosk-model-small-en-us-0.15")

WAKE_WORD = "click"
STOP_WORDS = {"stop", "exit", "quit"}
BACK_COMMANDS = {"back", "go back"}
FORWARD_COMMANDS = {"forward", "go forward"}
```

3. *(Optional)* Update the `NUM_WORDS` dictionary in `voice_clicker.py` with English number words (`"one": 1`, `"two": 2`, etc.) if you want spoken-number-to-digit conversion.

## Building from Source

Requires Python 3.11+ and `uv` (or `pip`).

1. Install dependencies:

```powershell
uv sync
```

2. Download the **`vosk-model-small-ru-0.22`** speech recognition model from the [Vosk website](https://alphacephei.com/vosk/models) and extract it into the project root.
3. Run the script:

```powershell
uv run src/editbyvoice/voice_clicker.py
```
