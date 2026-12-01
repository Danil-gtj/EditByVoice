import asyncio
import json
import os
import queue
import socket
import subprocess
import sys
import time
import winreg

import sounddevice as sd
import websockets
from rapidfuzz import fuzz, process
from vosk import KaldiRecognizer, Model

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

MODEL_PATH = os.path.join(BASE_DIR, "vosk-model-small-ru-0.22")

DEBUG_PORT = 9222
WAKE_WORD = "нажми"
SIMILARITY_THRESHOLD = 75
LISTEN_TIMEOUT = 4.0

STOP_WORDS = {"стоп", "выход", "остановись", "заверши работу", "выключись"}
BACK_COMMANDS = {"назад", "верни назад", "страницу назад", "предыдущая страница"}
FORWARD_COMMANDS = {"вперед", "вперёд", "страницу вперед", "страницу вперёд", "следующая страница"}

NUM_WORDS = {
    "ноль": 0, "нулевой": 0, "нулевая": 0,
    "один": 1, "одна": 1, "первый": 1, "первая": 1, "первое": 1,
    "два": 2, "две": 2, "второй": 2, "вторая": 2, "второе": 2,
    "три": 3, "третий": 3, "третья": 3, "третье": 3,
    "четыре": 4, "четвертый": 4, "четвертая": 4, "четвертое": 4,
    "пять": 5, "пятый": 5, "пятая": 5, "пятое": 5,
    "шесть": 6, "шестой": 6, "шестая": 6, "шестое": 6,
    "семь": 7, "седьмой": 7, "седьмая": 7, "седьмое": 7,
    "восемь": 8, "восьмой": 8, "восьмая": 8, "восьмое": 8,
    "девять": 9, "девятый": 9, "девятая": 9, "девятое": 9,
    "десять": 10, "десятый": 10, "десятая": 10,
    "одиннадцать": 11, "одиннадцатый": 11,
    "двенадцать": 12, "двенадцатый": 12,
    "тринадцать": 13, "тринадцатый": 13,
    "четырнадцать": 14, "четырнадцатый": 14,
    "пятнадцать": 15, "пятнадцатый": 15,
    "шестнадцать": 16, "шестнадцатый": 16,
    "семнадцать": 17, "семнадцатый": 17,
    "восемнадцать": 18, "восемнадцатый": 18,
    "девятнадцать": 19, "девятнадцатый": 19,
    "двадцать": 20, "двадцатый": 20,
    "тридцать": 30, "тридцатый": 30,
    "сорок": 40, "сороковой": 40,
    "пятьдесят": 50, "пятидесятый": 50,
    "шестьдесят": 60, "шестидесятый": 60,
    "семьдесят": 70, "семидесятый": 70,
    "восемьдесят": 80, "восьмидесятый": 80,
    "девяносто": 90, "девяностый": 90,
}

audio_queue = queue.Queue()


def audio_callback(indata, frames, time_info, status):
    if status:
        print(status, file=sys.stderr)
    audio_queue.put(bytes(indata))


def normalize_numbers(text: str) -> str:
    words = text.lower().split()
    result = []
    i = 0
    while i < len(words):
        word = words[i]
        if word in NUM_WORDS:
            val = NUM_WORDS[word]
            if val >= 20 and val % 10 == 0 and i + 1 < len(words):
                next_val = NUM_WORDS.get(words[i + 1])
                if next_val is not None and 1 <= next_val <= 9:
                    val += next_val
                    i += 1
            result.append(str(val))
        else:
            result.append(word)
        i += 1
    return " ".join(result)


def find_firefox_path() -> str | None:
    reg_paths = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\firefox.exe"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\firefox.exe"),
    ]
    for root, subkey in reg_paths:
        try:
            with winreg.OpenKey(root, subkey) as key:
                path, _ = winreg.QueryValueEx(key, "")
                if path and os.path.exists(path):
                    return path
        except OSError:
            continue

    for path in [r"C:\Program Files\Mozilla Firefox\firefox.exe", r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe"]:
        if os.path.exists(path):
            return path
    return None


def is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", port)) == 0


def is_firefox_running() -> bool:
    out = subprocess.check_output(
        ["tasklist", "/FI", "IMAGENAME eq firefox.exe", "/NH"],
        stderr=subprocess.DEVNULL,
        text=True,
    )
    return "firefox.exe" in out.lower()


def launch_firefox_with_debug() -> bool:
    if is_port_open(DEBUG_PORT):
        print("[*] Найден уже открытый Firefox в режиме управления.")
        return True

    ff_path = find_firefox_path()
    if not ff_path:
        print("[-] Ошибка: Mozilla Firefox не найден.")
        return False

    if is_firefox_running():
        print("[*] Перезапускаю уже открытый Firefox в режиме управления...")
        subprocess.run(["taskkill", "/F", "/IM", "firefox.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            if not is_firefox_running():
                break
            time.sleep(0.2)
        time.sleep(0.5)
    else:
        print("[*] Запускаю Firefox...")

    subprocess.Popen([ff_path, f"--remote-debugging-port={DEBUG_PORT}", "--remote-allow-origins=*"])

    for _ in range(30):
        if is_port_open(DEBUG_PORT):
            time.sleep(0.8)
            print("[+] Firefox готов к работе!")
            return True
        time.sleep(0.3)

    print("[-] Не удалось дождаться ответа от Firefox.")
    return False


class FirefoxBiDiClient:
    def __init__(self, port: int):
        self.ws_url = f"ws://127.0.0.1:{port}/session"
        self.ws = None
        self.cmd_id = 0

    async def connect(self):
        for attempt in range(5):
            try:
                self.ws = await websockets.connect(self.ws_url, open_timeout=3)
                await self.send("session.new", {"capabilities": {}})
                return
            except Exception:
                if attempt == 4:
                    raise
                await asyncio.sleep(0.5)

    async def close(self):
        if self.ws:
            await self.ws.close()

    async def send(self, method: str, params: dict = None) -> dict:
        self.cmd_id += 1
        current_id = self.cmd_id
        await self.ws.send(json.dumps({"id": current_id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == current_id:
                return msg

    async def get_active_context(self) -> str | None:
        tree = await self.send("browsingContext.getTree")
        contexts = tree.get("result", {}).get("contexts", [])
        return contexts[-1]["context"] if contexts else None

    async def navigate_history(self, direction: str):
        ctx = await self.get_active_context()
        if not ctx:
            return
        js_cmd = "window.history.back()" if direction == "back" else "window.history.forward()"
        await self.send("script.evaluate", {"expression": js_cmd, "target": {"context": ctx}, "awaitPromise": False})
        print(f"[+] Навигация: страница {'назад' if direction == 'back' else 'вперед'}.")

    async def click_by_text(self, target_text: str):
        ctx = await self.get_active_context()
        if not ctx:
            return

        js_get_buttons = """
        () => {
            const selectors = 'button, a, [role="button"], input[type="submit"], input[type="button"]';
            const els = Array.from(document.querySelectorAll(selectors));
            return els.map((el, idx) => {
                const rect = el.getBoundingClientRect();
                const visible = rect.width > 0 && rect.height > 0 && window.getComputedStyle(el).visibility !== 'hidden';
                if (!visible) return null;
                const rawText = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || el.value || '').trim();
                const cleanText = rawText.replace(/\\s+/g, ' ').toLowerCase();
                return cleanText ? { idx, text: cleanText } : null;
            }).filter(Boolean);
        }
        """
        eval_res = await self.send("script.evaluate", {
            "expression": f"({js_get_buttons})()",
            "target": {"context": ctx},
            "awaitPromise": False
        })
        raw_list = eval_res.get("result", {}).get("result", {}).get("value", [])
        candidates = [
            ({k: v["value"] for k, v in item["value"]}["text"], {k: v["value"] for k, v in item["value"]}["idx"])
            for item in raw_list
        ]

        if not candidates:
            print("[!] На открытой вкладке не найдено видимых кнопок.")
            return

        if target_text.isdigit():
            for text, dom_idx in candidates:
                if text == target_text:
                    print(f"[+] Точное совпадение цифры: '{text}'. Кликаю в фоне...")
                    await self._js_click(ctx, dom_idx)
                    return

        texts = [c[0] for c in candidates]
        best_match = process.extractOne(target_text, texts, scorer=fuzz.token_set_ratio)

        if best_match and best_match[1] >= SIMILARITY_THRESHOLD:
            matched_text, score, list_idx = best_match
            dom_idx = candidates[list_idx][1]
            print(f"[+] Найдено: '{matched_text}' ({score:.0f}%). Кликаю в фоне...")
            await self._js_click(ctx, dom_idx)
        else:
            print(f"[-] Кнопка '{target_text}' не найдена.")

    async def _js_click(self, context_id: str, dom_idx: int):
        js_click = f"""
        () => {{
            const selectors = 'button, a, [role="button"], input[type="submit"], input[type="button"]';
            const els = document.querySelectorAll(selectors);
            if (els[{dom_idx}]) els[{dom_idx}].click();
        }}
        """
        await self.send("script.evaluate", {
            "expression": f"({js_click})()",
            "target": {"context": context_id},
            "awaitPromise": False
        })


async def main_async():
    if not os.path.exists(MODEL_PATH):
        print(f"[-] Папка с моделью Vosk не найдена:\n    {MODEL_PATH}")
        return

    print("Загрузка модели Vosk...")
    model = Model(MODEL_PATH)
    samplerate = 16000
    recognizer = KaldiRecognizer(model, samplerate)

    if not launch_firefox_with_debug():
        return

    client = FirefoxBiDiClient(DEBUG_PORT)
    try:
        await client.connect()
    except Exception as e:
        print(f"[-] Ошибка подключения к Firefox: {e}")
        return

    print("\nГотово! Программа слушает команды только после слова 'нажми':")
    print("  - 'нажми [название кнопки или цифра]'")
    print("  - 'назад' / 'вперед' — листать историю браузера")
    print("  - 'стоп' / 'выход' — завершить работу\n")

    loop = asyncio.get_running_loop()
    listening_for_target = False
    listen_start_time = 0.0

    try:
        with sd.RawInputStream(
            samplerate=samplerate,
            blocksize=4000,
            dtype="int16",
            channels=1,
            callback=audio_callback,
        ):
            while True:
                data = await loop.run_in_executor(None, audio_queue.get)
                is_final = recognizer.AcceptWaveform(data)

                if is_final:
                    raw_phrase = json.loads(recognizer.Result()).get("text", "").strip().lower()
                else:
                    raw_phrase = json.loads(recognizer.PartialResult()).get("partial", "").strip().lower()

                if listening_for_target and (time.time() - listen_start_time > LISTEN_TIMEOUT):
                    listening_for_target = False
                    recognizer.Reset()
                    print("[-] Время ожидания команды истекло.")
                    continue

                if not raw_phrase:
                    continue

                if raw_phrase in STOP_WORDS:
                    print("[*] Получена команда остановки. Завершаю работу...")
                    break

                if raw_phrase in BACK_COMMANDS:
                    recognizer.Reset()
                    listening_for_target = False
                    await client.navigate_history("back")
                    continue

                if raw_phrase in FORWARD_COMMANDS:
                    recognizer.Reset()
                    listening_for_target = False
                    await client.navigate_history("forward")
                    continue

                if not listening_for_target:
                    words = raw_phrase.split()
                    if WAKE_WORD in words:
                        wake_idx = words.index(WAKE_WORD)
                        tail = " ".join(words[wake_idx + 1 :]).strip()

                        if is_final and tail:
                            target = normalize_numbers(tail)
                            print(f"Команда: '{tail}' -> '{target}'")
                            await client.click_by_text(target)
                        elif is_final and not tail:
                            listening_for_target = True
                            listen_start_time = time.time()
                            print("[!] Слушаю название кнопки...")
                else:
                    if is_final:
                        listening_for_target = False
                        clean_target = raw_phrase
                        if clean_target.startswith(WAKE_WORD):
                            clean_target = clean_target[len(WAKE_WORD) :].strip()
                        target = normalize_numbers(clean_target)
                        print(f"Команда: '{clean_target}' -> '{target}'")
                        if target:
                            await client.click_by_text(target)
    finally:
        await client.close()
        print("Программа остановлена.")


if __name__ == "__main__":
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\nПрограмма остановлена вручную.")