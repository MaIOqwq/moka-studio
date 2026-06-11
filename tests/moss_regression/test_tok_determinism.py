"""Regression test: tokenizer determinism across multiple encode calls.

Converted from test_tok.py.
"""
import pytest
import torch

pytestmark = [pytest.mark.regression]


class TestTokenizerDeterminism:
    @pytest.fixture(scope="module")
    def tokenizer(self):
        import sys, os
        _root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        sys.path.insert(0, _root)
        torch.set_num_threads(1)
        torch.manual_seed(42)
        from moss_tts_nano.tokenization_moss_tts_nano import MossTTSNanoSentencePieceTokenizer
        _moss = os.path.join(_root, "MOSS-TTS-Nano")
        return MossTTSNanoSentencePieceTokenizer.from_pretrained(_moss)

    def test_three_encodes_identical(self, tokenizer):
        text = "你好，欢迎使用模思智能语音合成系统，这是一个由人工智能驱动的文本转语音模型。"
        results = [tokenizer.encode(text) for _ in range(3)]
        assert results[0] == results[1] == results[2]

    def test_same_input_same_output(self, tokenizer):
        text = "你好世界"
        r1 = tokenizer.encode(text)
        r2 = tokenizer.encode(text)
        assert r1 == r2
