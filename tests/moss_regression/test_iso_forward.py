"""Regression test: isolated forward pass determinism with fixed random input.

Converted from test_iso.py.
Requires MOSS checkpoint. Marked as slow.
"""
import pytest
import torch

pytestmark = [pytest.mark.regression, pytest.mark.slow]


class TestIsoForward:
    @pytest.fixture(scope="module")
    def model(self):
        import sys, os
        _root = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        sys.path.insert(0, _root)
        torch.set_num_threads(1)
        torch.manual_seed(42)
        from moss_tts_nano.modeling_moss_tts_nano import MossTTSNanoForCausalLM
        _moss = os.path.join(_root, "MOSS-TTS-Nano")
        m = MossTTSNanoForCausalLM.from_pretrained(
            _moss,
            trust_remote_code=True,
            torch_dtype=torch.float32,
        )
        m.eval()
        return m

    def test_fixed_input_produces_consistent_hidden(self, model):
        torch.manual_seed(1234)
        device = next(model.parameters()).device
        dummy_embeds = torch.randn(1, 10, 768, device=device)
        dummy_mask = torch.ones(1, 10, dtype=torch.bool, device=device)

        with torch.no_grad():
            out = model.transformer(
                inputs_embeds=dummy_embeds,
                attention_mask=dummy_mask,
                use_cache=False,
                return_dict=True,
            )
        hidden = out.last_hidden_state

        assert hidden.shape == (1, 10, 768)
        # Verify non-NaN and finite
        assert torch.isfinite(hidden).all()

    def test_two_runs_produce_same_output(self, model):
        torch.manual_seed(1234)
        device = next(model.parameters()).device
        embeds1 = torch.randn(1, 10, 768, device=device)
        mask = torch.ones(1, 10, dtype=torch.bool, device=device)

        torch.manual_seed(1234)
        embeds2 = torch.randn(1, 10, 768, device=device)

        with torch.no_grad():
            o1 = model.transformer(inputs_embeds=embeds1, attention_mask=mask, use_cache=False, return_dict=True)
            o2 = model.transformer(inputs_embeds=embeds2, attention_mask=mask, use_cache=False, return_dict=True)

        assert torch.equal(o1.last_hidden_state, o2.last_hidden_state)
