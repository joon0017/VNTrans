"""Windows process picker data and Textractor's UTF-16 CLI bridge.

Protocol: https://github.com/Artikash/Textractor/blob/v5.2.0/host/CLI/main.cpp
Only a selected PID is attached; the game is never launched or terminated here.
"""
from __future__ import annotations
from contextlib import ExitStack
import ctypes
from ctypes import wintypes as W
from dataclasses import dataclass
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time

from vntrans_core import Preset, translate
from text_cleanup import remove_unofficial_label


@dataclass(frozen=True)
class GameProcess:
    pid: int
    name: str
    title: str = ""
    path: str = ""
    created: int = 0


class ProcessHandle:
    """Keep a handle to the selected process to avoid PID reuse races."""
    def __init__(self, pid: int, created: int = 0):
        self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
        self.kernel.OpenProcess.restype = W.HANDLE
        self.kernel.CloseHandle.argtypes = [W.HANDLE]
        self.kernel.GetProcessTimes.argtypes = [W.HANDLE] + [ctypes.POINTER(W.FILETIME)] * 4
        self.kernel.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
        self.kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
        self.handle = self.kernel.OpenProcess(0x1000, False, pid)
        if not self.handle:
            raise RuntimeError("프로세스를 열 수 없습니다. 게임 종료 여부와 실행 권한을 확인하세요.")
        try:
            times = [W.FILETIME() for _ in range(4)]
            if not self.kernel.GetProcessTimes(self.handle, *(ctypes.byref(t) for t in times)):
                raise ctypes.WinError(ctypes.get_last_error())
            self.created = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
            if created and self.created != created:
                raise RuntimeError("선택한 게임이 종료되었습니다. 인스턴스를 다시 선택하세요.")
        except Exception:
            self.close()
            raise

    def alive(self):
        code = W.DWORD()
        return bool(self.kernel.GetExitCodeProcess(self.handle, ctypes.byref(code))) and code.value == 259

    def architecture(self):
        process_machine, native_machine = W.USHORT(), W.USHORT()
        function = self.kernel.IsWow64Process2
        function.argtypes = [W.HANDLE, ctypes.POINTER(W.USHORT), ctypes.POINTER(W.USHORT)]
        if not function(self.handle, ctypes.byref(process_machine), ctypes.byref(native_machine)):
            raise ctypes.WinError(ctypes.get_last_error())
        machine = process_machine.value or native_machine.value
        if machine not in (0x14c, 0x8664):
            raise RuntimeError("후킹은 x86/x64 게임 프로세스를 지원합니다.")
        return "x86" if machine == 0x14c else "x64"

    def path(self):
        buffer, size = ctypes.create_unicode_buffer(32768), W.DWORD(32768)
        return buffer.value if self.kernel.QueryFullProcessImageNameW(self.handle, 0, buffer, ctypes.byref(size)) else ""

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None

    def __enter__(self): return self
    def __exit__(self, *args): self.close()


def list_processes() -> list[GameProcess]:
    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", W.DWORD), ("cntUsage", W.DWORD), ("th32ProcessID", W.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", W.DWORD),
                    ("cntThreads", W.DWORD), ("th32ParentProcessID", W.DWORD),
                    ("pcPriClassBase", W.LONG), ("dwFlags", W.DWORD), ("szExeFile", W.WCHAR * 260)]
    kernel, user = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = W.HANDLE
    kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes = [W.HANDLE]
    titles = {}
    callback_type = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    user.EnumWindows.argtypes = [callback_type, W.LPARAM]
    user.IsWindowVisible.argtypes = [W.HWND]
    user.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
    user.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]

    @callback_type
    def window(hwnd, _):
        if user.IsWindowVisible(hwnd):
            title, pid = ctypes.create_unicode_buffer(1024), W.DWORD()
            user.GetWindowTextW(hwnd, title, len(title))
            user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if title.value:
                titles.setdefault(pid.value, title.value)
        return True

    user.EnumWindows(window, 0)
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    if snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    result = []
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(entry)
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            pid = entry.th32ProcessID
            if pid and pid != os.getpid():
                path, created = "", 0
                try:
                    with ProcessHandle(pid) as process:
                        path, created = process.path(), process.created
                except OSError:
                    pass
                except RuntimeError:
                    pass
                result.append(GameProcess(pid, entry.szExeFile, titles.get(pid, ""), path, created))
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return sorted(result, key=lambda p: (not bool(p.title), p.name.lower(), p.pid))


def runtime_path(arch: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    path = base / "textractor" / arch / "TextractorCLI.exe"
    if not path.is_file() or not path.with_name("texthook.dll").is_file():
        raise RuntimeError("후킹 런타임이 없습니다. setup.bat 또는 prepare_textractor.py를 실행하세요.")
    return path


@dataclass(frozen=True)
class HookText:
    pid: int
    stream: str
    name: str
    text: str


HEADER = re.compile(r"^\[([0-9a-f]+):([0-9a-f]+):([0-9a-f]+):([0-9a-f]+):([0-9a-f]+):([^:]*):([^\]]*)\] ?(.*)$", re.I)
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff66-\uff9f]")


def prepare_hook_text(text: str, name: str) -> str:
    text = text.strip()
    if name == "V8 UTF-16" or name.startswith("RPG Maker"):
        # Preserve dialogue repetitions in complete output buffers. ESC is an
        # RPG Maker control-code prefix, not a corrupted character.
        return text.replace("\x1b", "\\")
    if len(text) < 12:
        return text
    # Legacy render hooks concatenate repeated draws. A prefix table finds a
    # repeated phrase in linear time, including a final partial draw.
    prefix = [0] * len(text)
    for i in range(1, len(text)):
        j = prefix[i - 1]
        while j and text[i] != text[j]:
            j = prefix[j - 1]
        if text[i] == text[j]:
            j += 1
        prefix[i] = j
    period = len(text) - prefix[-1]
    if period >= 4 and len(text) >= period * 3:
        return text[:period].strip()
    return text


def is_readable_japanese(text: str) -> bool:
    if not JAPANESE.search(text) or len(text) > 12000:
        return False
    # Pointer data misread as UTF-16 often contains C0 controls, private-use
    # characters and replacement glyphs. Keep the raw stream preview available.
    bad = sum((ord(c) < 32 and c not in "\n\r\t\x1b") or c == "\ufffd"
              or 0xe000 <= ord(c) <= 0xf8ff for c in text)
    return bad == 0


def parse_output(line: str) -> HookText | None:
    match = HEADER.match(line.lstrip("\ufeff").rstrip("\r\n"))
    if not match:
        return None
    handle, pid, address, context, context2, name, code, text = match.groups()
    if name.lower() in ("console", "clipboard") or not int(pid, 16):
        return None
    if name.startswith("UserHook") and ":" in code:
        name = code.rsplit(":", 1)[-1]
    return HookText(int(pid, 16), ":".join((handle, address, context, context2)), name, text)


class HookControl:
    def __init__(self, hide_unofficial=False):
        self.selected = "auto"
        self.hide_unofficial = hide_unofficial
        self._lock = threading.Lock()
        self._streams = {}

    def record(self, event: HookText):
        """Bounded live previews, including non-Japanese and noisy streams."""
        with self._lock:
            if event.stream not in self._streams and len(self._streams) >= 128:
                return
            self._streams[event.stream] = HookText(event.pid, event.stream, event.name, event.text[:1200])

    def snapshot(self):
        with self._lock:
            return dict(self._streams)


class TextractorClient:
    def __init__(self, executable: Path, pid: int):
        self.pid = pid
        self.events = queue.Queue(maxsize=256)
        self.diagnostic = ""
        self.done = threading.Event()
        self.connected = threading.Event()
        self.process = subprocess.Popen([str(executable)], cwd=str(executable.parent),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()
        try:
            self.command("attach")
        except Exception:
            self.close()
            raise

    def command(self, command):
        self.process.stdin.write(f"{command} -P{self.pid}\n".encode("utf-16-le"))
        self.process.stdin.flush()

    def enable_render_hooks(self, arch):
        # RGSS draws from a DLL. Default hooks can discard calls whose return
        # address is outside the main EXE; N disables that context filter.
        offsets = (("TextOutW", "Q", "10", "-54"),
                   ("ExtTextOutW", "Q", "18", "10"),
                   ("GetTextExtentPoint32W", "Q", "8", "-24"),
                   ("GetGlyphOutlineW", "W", "8", "-24"))
        for function, kind, x86, x64 in offsets:
            self.command(f"H{kind}N{x86 if arch == 'x86' else x64}@0:gdi32.dll:{function}")

    def _read(self):
        import io
        try:
            with io.TextIOWrapper(self.process.stdout, encoding="utf-16-le", errors="replace") as output:
                pending = None
                for line in output:
                    if "Textractor: pipe connected" in line:
                        self.connected.set()
                    event = parse_output(line)
                    if HEADER.match(line.lstrip("\ufeff")):
                        pending = event
                        if event is None:
                            self.diagnostic = line.rstrip("\r\n")[-500:]
                    elif pending and line.strip():
                        # CLI prints embedded newlines without another header.
                        event = HookText(pending.pid, pending.stream, pending.name,
                                         pending.text + "\n" + line.rstrip("\r\n"))
                        pending = event
                    if event and event.pid == self.pid:
                        try:
                            self.events.put_nowait(event)
                        except queue.Full:
                            try:
                                self.events.get_nowait()
                            except queue.Empty:
                                pass
                            self.events.put_nowait(event)
        except (OSError, ValueError):
            pass
        finally:
            self.done.set()

    def close(self):
        if self.process.poll() is None:
            try:
                if self.connected.is_set():
                    self.command("detach")
                    # Leave time for the detach IPC to reach the injected DLL.
                    time.sleep(0.3)
                self.process.stdin.close()
                self.process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                self.process.terminate()
                self.process.wait(timeout=2)
        if not self.process.stdin.closed:
            self.process.stdin.close()
        self.reader.join(timeout=2)

    def __enter__(self): return self
    def __exit__(self, *args): self.close()


class V8Client:
    def __init__(self, pid, source=None):
        import frida
        from v8_hook import SCRIPT
        self.pid = pid
        self.events = queue.Queue(maxsize=256)
        self.connected, self.done = threading.Event(), threading.Event()
        self.diagnostic = "V8 UTF-16 출력 버퍼 후킹"
        self.session = frida.attach(pid)
        self.script = None
        try:
            self.session.on("detached", lambda *args: self.done.set())
            self.script = self.session.create_script(source or SCRIPT)
            self.script.on("message", self._message)
            self.script.load()
            self.supported = bool(self.script.exports_sync.count())
            self.connected.set()
        except Exception:
            self.close()
            raise

    def _message(self, message, data):
        if message.get("type") == "error":
            self.diagnostic = message.get("description", "V8 hook error")
        if message.get("type") != "send":
            return
        if message.get("payload", {}).get("error"):
            self.diagnostic = message["payload"]["error"]
        for item in message.get("payload", {}).get("texts", []):
            event = HookText(self.pid, item["stream"], item.get("name", "V8 UTF-16"), item["text"])
            try:
                self.events.put_nowait(event)
            except queue.Full:
                try:
                    self.events.get_nowait()
                except queue.Empty:
                    pass
                self.events.put_nowait(event)

    def enable_render_hooks(self, arch):
        # V8 rendering does not use GDI; do not add unrelated native hooks.
        pass

    def close(self):
        import frida
        try:
            if self.script is not None and not self.done.is_set():
                self.script.unload()
        except frida.InvalidOperationError:
            pass
        finally:
            try:
                self.session.detach()
            except frida.InvalidOperationError:
                pass
            finally:
                self.done.set()

    def __enter__(self): return self
    def __exit__(self, *args): self.close()


class RPGScreenClient(V8Client):
    visible_snapshots = True
    def __init__(self, pid, hide_unofficial=False):
        from rpgmaker_screen import make_script
        self.engine_ready = threading.Event()
        self.cleaned = threading.Event()
        self.engine_supported = False
        super().__init__(pid, make_script(hide_unofficial))
        if self.supported:
            self.engine_ready.wait(2)
            self.supported = self.engine_supported
        self.diagnostic = "RPG Maker 화면의 실제 그리기 결과 수집 중 — 다음 대사를 진행하세요."

    def _message(self, message, data):
        payload = message.get("payload", {})
        if payload.get("engine") is True:
            self.engine_supported = True
            self.engine_ready.set()
        if payload.get("cleaned"):
            self.cleaned.set()
        super()._message(message, data)

    def close(self):
        import frida
        if self.script is not None and not self.done.is_set():
            try:
                self.script.exports_sync.stop()
                self.cleaned.wait(1.2)
            except (frida.InvalidOperationError, frida.RPCException):
                pass
        super().close()


def open_hook_client(target, pid, hide_unofficial=False):
    folder = Path(target.path()).parent
    if any((folder / name).is_file() for name in ("nw.dll", "node.dll")):
        try:
            screen = RPGScreenClient(pid, hide_unofficial)
            if screen.supported:
                return screen
            screen.close()
            client = V8Client(pid)
        except ImportError as exc:
            raise RuntimeError("V8 후킹에 필요한 frida가 없습니다. setup.bat을 실행하세요.") from exc
        if client.supported:
            return client
        client.close()
    return TextractorClient(runtime_path(target.architecture()), pid)


def hook_worker(game: GameProcess, preset: Preset, key: str, stop: threading.Event,
                publish, control: HookControl):
    try:
        with ExitStack() as resources:
            target = resources.enter_context(ProcessHandle(game.pid, game.created))
            if not target.alive():
                raise RuntimeError("선택한 게임이 종료되었습니다. 인스턴스를 다시 선택하세요.")
            arch = target.architecture()
            client = resources.enter_context(open_hook_client(target, game.pid, control.hide_unofficial))
            local = None
            if preset.provider == "eztrans":
                from eztrans_bridge import EzTransClient
                local = resources.enter_context(EzTransClient(preset.eztrans_path))
            status = (client.diagnostic if getattr(client, "visible_snapshots", False)
                      else "자동 후킹 중 — 게임에서 다음 대사를 진행하세요.")
            publish("", "", status)
            known, cache, latest = set(), {}, {}
            previous_selection = None
            active, rank = None, -1
            last, translated = "", ""
            deadline = time.monotonic() + 20
            fallback_at = time.monotonic() + 3
            while not stop.is_set():
                if not target.alive():
                    publish(last, translated, "게임이 종료되었습니다. 창을 닫고 인스턴스를 다시 선택하세요.")
                    return
                if not known and time.monotonic() > fallback_at and client.connected.is_set():
                    client.enable_render_hooks(arch)
                    fallback_at = float("inf")
                try:
                    event = client.events.get(timeout=0.15)
                except queue.Empty:
                    if client.done.is_set():
                        raise RuntimeError("후킹 도우미가 종료되었습니다. 게임과 앱의 실행 권한을 확인하세요.")
                    if not known and time.monotonic() > deadline:
                        detail = getattr(client, "diagnostic", "")
                        publish("", "", "텍스트를 받지 못했습니다. 다음 대사를 진행하거나 다른 게임 프로세스를 선택하세요. 이 엔진 버전은 자동 후킹을 지원하지 않을 수 있습니다. " + detail)
                        deadline = float("inf")
                    event = None
                # CLI may split multiline text into several lines. Coalesce a
                # small burst before translating, while discovering every stream.
                batch = [event] if event else []
                if batch and stop.wait(0.15):
                    return
                for _ in range(255):
                    try:
                        batch.append(client.events.get_nowait())
                    except queue.Empty:
                        break
                candidates = []
                for item in batch:
                    if control.hide_unofficial:
                        item = HookText(item.pid, item.stream, item.name, remove_unofficial_label(item.text))
                    item = HookText(item.pid, item.stream, item.name, prepare_hook_text(item.text, item.name))
                    visible = item.name.startswith("RPG Maker")
                    if item.text.strip() or visible:
                        control.record(item)
                        if item.stream in latest or len(latest) < 128:
                            latest[item.stream] = HookText(item.pid, item.stream, item.name, item.text[:12001])
                    if not is_readable_japanese(item.text) and not visible:
                        continue
                    candidates.append(item)
                    if item.stream not in known:
                        known.add(item.stream)
                    # Prefer engine hooks over generic Windows rendering hooks.
                    score = 0 if item.name.lower().startswith(("textout", "exttextout", "getglyph", "drawtext", "gettextextent")) else 1
                    if active is None or score > rank:
                        active, rank = item.stream, score
                selection = control.selected
                selected = active if selection == "auto" else selection
                changed = selection != previous_selection
                previous_selection = selection
                matches = [item for item in candidates if item.stream == selected]
                if changed:
                    last = ""
                    # A manual selection also displays the last captured text,
                    # without waiting for the game to redraw that stream.
                    if selected in latest:
                        matches = [latest[selected]]
                if not matches:
                    continue
                event = matches[-1]
                text = event.text.strip()
                if event.name.startswith("RPG Maker") and not text:
                    last = translated = ""
                    publish("", "", "화면에 표시된 텍스트가 없습니다. 다음 대사를 진행하세요.")
                    continue
                if not is_readable_japanese(text):
                    publish(text[:1200], "", "선택한 후킹의 문자가 깨져 있거나 일본어가 없습니다. 다른 후킹을 선택하세요.")
                    continue
                if text == last:
                    continue
                for attempt in range(4):
                    try:
                        publish(text, "", f"번역 중 — {event.name}")
                        result = cache.get(text)
                        if result is None:
                            result = local.translate(text) if local else translate(text, preset, key)
                            if control.hide_unofficial:
                                result = remove_unofficial_label(result)
                            if len(cache) >= 128:
                                cache.pop(next(iter(cache)))
                            cache[text] = result
                        last, translated = text, result
                        if not stop.is_set():
                            publish(text, result, f"후킹 중 — {event.name} / PID {game.pid}")
                        break
                    except Exception as exc:
                        publish(text, "", f"번역 오류: {exc} ({attempt + 1}/4)")
                        if stop.wait(min(30, 2 ** attempt)):
                            return
    except Exception as exc:
        if not stop.is_set():
            publish("", "", f"후킹을 시작/유지할 수 없습니다: {exc}")
