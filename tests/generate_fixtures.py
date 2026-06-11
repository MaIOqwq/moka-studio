import numpy as np
import soundfile as sf
import os

out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
os.makedirs(out_dir, exist_ok=True)

sr = 16000
# 3s 440Hz sine wave
t = np.linspace(0, 3, sr * 3, endpoint=False)
audio = (np.sin(2 * np.pi * 440 * t) * 0.5).astype(np.float32)
path = os.path.join(out_dir, "sine_440hz_3s.wav")
sf.write(path, audio, sr)
print(f"Created: {path}")

# 1s short clip
sf.write(os.path.join(out_dir, "sine_440hz_1s.wav"), audio[:sr], sr)
# Stereo
stereo = np.column_stack([audio[:sr*2], audio[:sr*2]*0.7]).astype(np.float32)
sf.write(os.path.join(out_dir, "sine_stereo_2s.wav"), stereo, sr)
# Silent
sf.write(os.path.join(out_dir, "silent_1s.wav"), np.zeros(sr, dtype=np.float32), sr)
# Non-ASCII name
sf.write(os.path.join(out_dir, "test_chinese.wav"), audio[:sr], sr)

print("All fixtures generated")
