import unittest

from text_cleanup import remove_unofficial_label


class LabelCleanupTests(unittest.TestCase):
    def test_exact_label_removed_without_losing_dialogue_and_numbers(self):
        text = "\u200b【非公式翻訳 / Unofficial Translation】\n- ダイダレイアの迷宮 1階 -\n【非公式翻訳 / Unofficial Translation】409\n118探索中\n100\n【非公式翻訳 / Unofficial Translation】"
        self.assertEqual(remove_unofficial_label(text), "- ダイダレイアの迷宮 1階 -\n409\n118探索中\n100\n")

    def test_ordinary_dialogue_and_similar_wording_unchanged(self):
        for text in ("これは非公式翻訳です。", "Unofficial Translation", "【公式翻訳】", "はいはい\n409"):
            self.assertEqual(remove_unofficial_label(text), text)

    def test_supported_brackets_and_case(self):
        for text in ("（非公式翻訳 / Unofficial Translation）名前", "[非公式翻訳 / unofficial translation]名前"):
            self.assertEqual(remove_unofficial_label(text), "名前")
