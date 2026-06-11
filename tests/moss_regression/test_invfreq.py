"""Regression test: inv_freq quality — measure deviation from ideal float64 value.

Converted from test_moss_invfreq_quality.py.
Requires MOSS checkpoint (~1.2GB). Marked as slow.
"""
import pytest
import torch
import numpy as np

pytestmark = [pytest.mark.regression, pytest.mark.slow]

BASE = 10000.0
DIM = 64


@pytest.fixture(scope="module")
def ideal_invfreq():
    return 1.0 / (BASE ** (torch.arange(0, DIM, 2, dtype=torch.float64) / DIM))


class TestInvFreqQuality:
    def test_ideal_invfreq_range(self, ideal_invfreq):
        assert ideal_invfreq.min().item() > 0
        assert ideal_invfreq.max().item() <= 1.0

    def test_ideal_invfreq_monotonic(self, ideal_invfreq):
        diffs = ideal_invfreq[1:] - ideal_invfreq[:-1]
        assert (diffs < 0).all(), "inv_freq should be strictly decreasing"


class TestInvFreqDeviation:
    @pytest.fixture(scope="module")
    def model(self):
        import sys, os
        _root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        sys.path.insert(0, _root)
        from moss_tts_nano.modeling_moss_tts_nano import MossTTSNanoForCausalLM
        torch.manual_seed(42)
        _moss = os.path.join(_root, "MOSS-TTS-Nano")
        m = MossTTSNanoForCausalLM.from_pretrained(
            _moss,
            trust_remote_code=True,
            torch_dtype=torch.float32,
        )
        m.eval()
        return m

    def test_invfreq_deviation_acceptable(self, model, ideal_invfreq):
        max_err = 0.0
        for name, buf in model.named_buffers():
            if "rotary_emb.inv_freq" in name:
                buf_f64 = buf.double()
                err = (buf_f64 - ideal_invfreq).abs().max().item()
                max_err = max(max_err, err)
        assert max_err < 0.01, f"inv_freq max deviation {max_err} exceeds threshold"
