r"""Hook an isolated GDI target with the real x86/x64 CLI; no game needed.

Run: .venv\Scripts\python.exe tests\hook_smoke.py
Only the child created by this script is injected and later terminated.
"""
from pathlib import Path
import os
import queue
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def target():
    import ctypes
    from ctypes import wintypes as W
    gdi = ctypes.WinDLL("gdi32")
    gdi.CreateCompatibleDC.argtypes = [W.HDC]
    gdi.CreateCompatibleDC.restype = W.HDC
    gdi.TextOutW.argtypes = [W.HDC, ctypes.c_int, ctypes.c_int, W.LPCWSTR, ctypes.c_int]
    gdi.DeleteDC.argtypes = [W.HDC]
    dc = gdi.CreateCompatibleDC(None)
    text = "こんにちは。翻訳テストです。"
    print(os.getpid(), flush=True)
    try:
        while True:
            gdi.TextOutW(dc, 0, 0, text, len(text))
            time.sleep(0.7)
    finally:
        gdi.DeleteDC(dc)


def check(python, label):
    from game_hook import ProcessHandle, TextractorClient, runtime_path
    child = subprocess.Popen([str(python), str(Path(__file__).resolve()), "--target"],
                             stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        pid = int(child.stdout.readline())
        with ProcessHandle(pid) as process:
            assert process.architecture() == label
        with TextractorClient(runtime_path(label), pid) as client:
            # Calls originate in ctypes' libffi DLL, like RGSS DLL rendering.
            assert client.connected.wait(timeout=10), f"No connection: {client.diagnostic}"
            client.enable_render_hooks(label)
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                try:
                    event = client.events.get(timeout=1)
                except queue.Empty:
                    if client.done.is_set():
                        raise AssertionError(f"CLI exited: {client.process.poll()}; target: {child.poll()}; {client.diagnostic}")
                    continue
                if "こんにちは" in event.text:
                    break
            else:
                raise AssertionError(f"No hooked text: {label}; {client.diagnostic}")
        assert child.poll() is None, "Detaching must leave the target alive"
        assert client.process.poll() is not None, "CLI must close"
        print(f"{label}: actual injection, Japanese text extraction, detach and helper cleanup passed")
    finally:
        child.terminate()
        child.wait(timeout=5)
        child.stdout.close()


def check_worker():
    import threading
    from game_hook import GameProcess, HookControl, ProcessHandle, hook_worker
    from vntrans_core import Preset
    from eztrans_bridge import detect_eztrans
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--target"],
                             stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
    stop, updates = threading.Event(), queue.Queue()
    thread = None
    try:
        pid = int(child.stdout.readline())
        with ProcessHandle(pid) as process:
            game = GameProcess(pid, "synthetic GDI target", created=process.created)
        preset = Preset(provider="eztrans", eztrans_path=detect_eztrans())
        thread = threading.Thread(target=hook_worker, args=(game, preset, "", stop, lambda *args: updates.put(args), HookControl()))
        thread.start()
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            text, translation, state = updates.get(timeout=25)
            if translation:
                assert "こんにちは" in text
                assert "안녕하세요" in translation
                break
            if "수 없습니다" in state:
                raise AssertionError(state)
        else:
            raise AssertionError("Hook worker did not translate")
        stop.set()
        thread.join(timeout=10)
        assert not thread.is_alive()
        assert child.poll() is None
        print("Hook worker: automatic fallback, actual Japanese extraction, offline Korean translation and shutdown passed")
    finally:
        stop.set()
        if thread:
            thread.join(timeout=10)
        child.terminate()
        child.wait(timeout=5)
        child.stdout.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--target"]:
        target()
    else:
        check(Path(sys.executable), "x64")
        helper = Path(__file__).resolve().parents[1] / "runtime32" / "python.exe"
        if helper.exists():
            check(helper, "x86")
        check_worker()
