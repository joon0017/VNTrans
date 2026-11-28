import io
from pathlib import Path
import queue
import threading
import unittest
from unittest.mock import patch

from game_hook import (GameProcess, HookControl, HookText, TextractorClient, V8Client,
                       hook_worker, parse_output, ProcessHandle, prepare_hook_text, is_readable_japanese)
from vntrans_core import Preset


class FakeTarget:
    def __init__(self, *args): pass
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def alive(self): return True
    def architecture(self): return "x86"


class HookTests(unittest.TestCase):
    def test_cli_header_hex_pid_hookcode_colons_and_brackets(self):
        event = parse_output("\ufeff[1:1A:1234:0:5:JavaScript:HQ8@0:nw.dll] こんにちは[名前]\r\n")
        self.assertEqual(event, HookText(26, "1:1234:0:5", "JavaScript", "こんにちは[名前]"))
        self.assertIsNone(parse_output("[0:0:0:0:0:Console:HQ@0] Japanese log"))
        self.assertIsNone(parse_output("[1:1A:0:0:0:Console:HQ@0] 日本語ログ"))
        self.assertIsNone(parse_output("Usage: attach -Ppid"))

    def test_reader_utf16_multiline_and_pid_filter(self):
        client = TextractorClient.__new__(TextractorClient)
        client.pid = 26
        client.done = threading.Event()
        client.connected = threading.Event()
        client.events = queue.Queue(maxsize=256)
        output = ("Usage: command\n[1:1A:1234:0:0:JavaScript:HQ8@0:nw.dll] 一行目\n二行目\n"
                  "[2:1B:1234:0:0:TextOutW:HQ@0] 別プロセス\n"
                  "[0:0:0:0:0:Console:HQ@0] ログ\n")
        client.process = type("Process", (), {"stdout": io.BytesIO(output.encode("utf-16-le"))})()
        client._read()
        events = list(client.events.queue)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[-1].text, "一行目\n二行目")
        self.assertTrue(client.done.is_set())

    def test_stale_process_identity_rejected(self):
        import os
        with ProcessHandle(os.getpid()) as process:
            created = process.created
        with self.assertRaisesRegex(RuntimeError, "다시 선택"):
            ProcessHandle(os.getpid(), created + 1)

    def run_worker(self, events, stop, publish, translator, control=None):
        class Client:
            def __init__(self, *args):
                self.events = queue.Queue()
                self.done = threading.Event()
                for event in events:
                    self.events.put(event)
            def __enter__(self): return self
            def __exit__(self, *args): self.closed = True
        with patch("game_hook.ProcessHandle", FakeTarget), patch("game_hook.open_hook_client", side_effect=lambda *args: Client()), \
             patch("game_hook.translate", side_effect=translator):
            hook_worker(GameProcess(26, "Game.exe"), Preset(), "key", stop, publish, control or HookControl())

    def test_auto_prefers_engine_hook_and_coalesces_multiline(self):
        stop, results = threading.Event(), []
        events = [HookText(26, "gdi", "GetGlyphOutlineW", "メニュー"),
                  HookText(26, "js", "JavaScript", "こんにちは"),
                  HookText(26, "js", "JavaScript", "こんにちは\n世界")]
        def publish(text, result, state):
            results.append((text, result))
            if result:
                stop.set()
        self.run_worker(events, stop, publish, lambda text, *_: "번역:" + text)
        self.assertEqual(results[-1], ("こんにちは\n世界", "번역:こんにちは\n世界"))

    def test_manual_stream_overrides_auto(self):
        stop, control = threading.Event(), HookControl()
        control.selected = "chosen"
        events = [HookText(26, "other", "JavaScript", "メニュー"),
                  HookText(26, "chosen", "TextOutW", "会話")]
        def translate(text, *_):
            self.assertEqual(text, "会話")
            stop.set()
            return "대화"
        self.run_worker(events, stop, lambda *args: None, translate, control)

    def test_selection_replays_captured_text_without_new_event(self):
        stop, control, results = threading.Event(), HookControl(), []
        events = [HookText(26, "first", "JavaScript", "最初"),
                  HookText(26, "second", "JavaScript", "次の会話")]
        def publish(text, result, state):
            if result:
                results.append(text)
                if len(results) == 1:
                    control.selected = "second"
                else:
                    stop.set()
        self.run_worker(events, stop, publish, lambda text, *_: "번역", control)
        self.assertEqual(results, ["最初", "次の会話"])

    def test_previews_include_non_japanese_and_stay_bounded(self):
        control = HookControl()
        for i in range(140):
            control.record(HookText(26, str(i), "JavaScript", "x" * 2000))
        self.assertEqual(len(control.snapshot()), 128)
        self.assertEqual(len(control.snapshot()["0"].text), 1200)
        control.record(HookText(26, "0", "JavaScript", "更新"))
        self.assertEqual(control.snapshot()["0"].text, "更新")

    def test_legacy_render_repetitions_and_partial_tail(self):
        phrase = "こんにちは。"
        self.assertEqual(prepare_hook_text(phrase * 40, "JavaScript"), phrase)
        self.assertEqual(prepare_hook_text(phrase * 4 + phrase[:3], "TextOutW"), phrase)
        self.assertEqual(prepare_hook_text("はいはい", "JavaScript"), "はいはい")
        self.assertEqual(prepare_hook_text(phrase * 3, "V8 UTF-16"), phrase * 3)

    def test_invalid_memory_characters_are_not_translation_candidates(self):
        self.assertFalse(is_readable_japanese("\u0804\x02\u0ec5\x03\x1fダイ\ue0a5"))
        self.assertTrue(is_readable_japanese("こんにちは。\n世界！"))
        self.assertEqual(prepare_hook_text("\x1bC[1]名前", "V8 UTF-16"), "\\C[1]名前")

    def test_v8_messages_keep_buffer_boundaries_and_unicode(self):
        client = V8Client.__new__(V8Client)
        client.pid = 26
        client.events = queue.Queue(maxsize=256)
        client._message({"type": "send", "payload": {"texts": [
            {"stream": "nw.dll:utf16:1", "text": "こんにちは。"},
            {"stream": "nw.dll:utf16:2", "text": "はいはい"}]}}, None)
        self.assertEqual(client.events.get_nowait().text, "こんにちは。")
        self.assertEqual(client.events.get_nowait().text, "はいはい")

    def test_v8_page_is_translated_with_all_lines(self):
        stop, control = threading.Event(), HookControl()
        page = "一行目の会話。\n二行目の会話。\n最後の会話。"
        def translator(text, *_):
            self.assertEqual(text, page)
            self.assertEqual(control.snapshot()["page"].text, page)
            stop.set()
            return "세 줄 번역"
        self.run_worker([HookText(26, "page", "V8 UTF-16", page)], stop, lambda *args: None, translator, control)

    def test_screen_snapshot_preserves_visible_repetitions_and_clears(self):
        text = "同じ台詞。" * 4
        self.assertEqual(prepare_hook_text(text, "RPG Maker 画面"), text)
        stop, results = threading.Event(), []
        def publish(text, translation, state):
            results.append((text, translation))
            if "화면에 표시된 텍스트가 없습니다" in state:
                stop.set()
        def translate(*args):
            self.fail("A cleared visible snapshot must never translate old text")
        self.run_worker([HookText(26,"screen","RPG Maker 화면","")], stop, publish, translate)
        self.assertEqual(results[-1], ("", ""))

    def test_close_sends_detach_and_never_terminates_game(self):
        from unittest.mock import Mock
        client = TextractorClient.__new__(TextractorClient)
        client.pid = 26
        client.reader = Mock()
        client.connected = threading.Event()
        client.connected.set()
        client.process = Mock()
        client.process.poll.return_value = None
        client.process.stdin = io.BytesIO()
        with patch("game_hook.time.sleep"), patch.object(client, "command") as command:
            client.close()
        command.assert_called_once_with("detach")
        client.process.terminate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
