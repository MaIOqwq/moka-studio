"""GSV inference subprocess — called by gsv_engine.run_gsv().

Expects CWD to be the GSV root directory so that GPT_SoVITS package resolves.
"""
import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser(description="GPT-SoVITS inference")
    parser.add_argument("--gpt_weight", required=True)
    parser.add_argument("--sovits_weight", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--ref_audio", required=True)
    parser.add_argument("--text_lang", default="多语种混合")
    parser.add_argument("--how_to_cut", default="凑四句一切")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--pause_second", type=float, default=0.3)
    parser.add_argument("--top_k", type=int, default=15)
    parser.add_argument("--top_p", type=float, default=1.0)
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--fix_seed", action="store_true")
    parser.add_argument("--ref_text", default="")
    args = parser.parse_args()

    # Ensure GPT_SoVITS and its parent are on path.
    # cwd is GSV_DIR; we need both the parent (to find GPT_SoVITS
    # as a package) and GPT_SoVITS subdir (for its internal text.* imports).
    cwd = os.getcwd()
    if cwd not in sys.path:
        sys.path.insert(0, cwd)
    gsv_root = os.path.join(cwd, "GPT_SoVITS")
    if os.path.isdir(gsv_root) and gsv_root not in sys.path:
        sys.path.insert(0, gsv_root)

    # Override inference_webui's import-time model loading with our paths.
    # It reads gpt_path / sovits_path from env vars first, then falls back
    # to weight.json which contains stale paths from other projects.
    os.environ["gpt_path"] = args.gpt_weight
    os.environ["sovits_path"] = args.sovits_weight

    from GPT_SoVITS.inference_webui import (
        change_gpt_weights,
        change_sovits_weights,
        get_tts_wav,
    )

    if args.fix_seed:
        import random
        import numpy as np
        import torch
        seed = 42
        random.seed(seed)
        os.environ["PYTHONHASHSEED"] = str(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed(seed)

    print(f"Loading GPT weights: {args.gpt_weight}")
    change_gpt_weights(gpt_path=args.gpt_weight)
    print(f"Loading SoVITS weights: {args.sovits_weight}")
    change_sovits_weights(sovits_path=args.sovits_weight)

    result = get_tts_wav(
        ref_wav_path=args.ref_audio,
        prompt_text=args.ref_text if args.ref_text else "你好，这是一个测试音频。",
        prompt_language=args.text_lang,
        text=args.text,
        text_language=args.text_lang,
        how_to_cut=args.how_to_cut,
        top_k=args.top_k,
        top_p=args.top_p,
        temperature=args.temperature,
        speed=args.speed,
        pause_second=args.pause_second,
    )

    result_list = list(result)
    if result_list:
        import soundfile as sf
        last_sr, last_audio = result_list[-1]
        sf.write(args.out, last_audio, last_sr)
        print(f"Output saved to {args.out}")
    else:
        print("ERROR: No audio generated")
        sys.exit(1)


if __name__ == "__main__":
    main()
