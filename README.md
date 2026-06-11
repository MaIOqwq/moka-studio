# Moka Studio 🎙️

**AI 语音工作站** — 一站式语音合成、音色转换、零样本克隆、实时变声桌面应用。

![](https://img.shields.io/badge/python-3.10+-blue)
![](https://img.shields.io/badge/platform-Windows-blueviolet)
![](https://img.shields.io/badge/GUI-PySide6-green)

## 功能概览

| 功能 | 引擎 | 说明 |
|------|------|------|
| 🗣️ **语音合成** | Edge-TTS | 微软神经网络 TTS，14 种中文音色 |
| 🎭 **音色转换** | RVC | 检索式声音转换，支持 11 种动漫角色 |
| 🎵 **歌曲翻唱** | RVC + UVR | 自动人声分离 → 音色转换 → 混音 |
| 🧬 **少样本克隆** | GPT-SoVITS | 5 秒参考音频即可克隆任意声音 |
| ⚡ **零样本克隆** | MOSS-TTS-Nano | 无需训练，一段音频直接克隆 |
| 🎤 **实时变声** | RVC | 麦克风输入实时转换输出 |
| 🤖 **AI 智能体** | OpenAI 兼容 | 自然语言描述需求自动选引擎，支持任意兼容 API（DeepSeek/OpenAI/Ollama 等） |
| 📦 **模型训练** | RVC / GSV | 图形化训练向导，一键从头训练 |

## 引擎架构

```
┌──────────────┐   ┌──────────┐   ┌───────────────┐   ┌────────────────┐
│   Edge-TTS   │   │   RVC    │   │  GPT-SoVITS   │   │ MOSS-TTS-Nano │
│  在线 / 免费  │   │ 本地推理  │   │ 本地推理+训练  │   │  本地推理 / CPU │
└──────────────┘   └──────────┘   └───────────────┘   └────────────────┘
       ↑                ↑                ↑                   ↑
       └────────────────┴────────────────┴───────────────────┘
                              │
                     EngineRegistry
                     check_dependencies()
                     自动检测可用性
```

## 项目结构

```
moka-studio/
├── src/                     # 源代码
│   ├── app.py               # 入口
│   ├── config.py            # 统一路径管理
│   ├── engine.py            # TTS + RVC 核心
│   ├── gsv_engine.py        # GPT-SoVITS 推理
│   ├── gsv_infer.py         # GSV 推理子进程
│   ├── engines/             # 引擎适配层
│   │   ├── base.py          # 抽象基类 + check_dependencies()
│   │   ├── registry.py      # 引擎注册表
│   │   ├── rvc_adapter.py   # RVC 适配器
│   │   ├── gsv_adapter.py   # GSV 适配器
│   │   ├── moss_adapter.py  # MOSS 适配器
│   │   └── tts_adapter.py   # TTS 适配器
│   ├── training/            # 训练流水线
│   │   ├── worker.py        # RVC 训练
│   │   └── gsv_worker.py    # GSV 训练
│   ├── realtime/            # 实时变声
│   ├── agent/               # AI 智能体
│   └── ui/                  # PySide6 界面
│       ├── main_window.py   # 主窗口 + 引擎状态指示灯
│       └── pages/           # 6 个功能页面
├── tests/                   # 测试套件 (194 tests)
├── assets/                  # 图标、样式、字体
├── docs/                    # 文档
├── scripts/                 # 构建/部署脚本
├── pyproject.toml
└── README.md
```

## 外部依赖

Moka Studio 依赖以下外部引擎（不在本仓库中）：

| 引擎 | 仓库 | 用途 |
|------|------|------|
| RVC | [RVC-Project/Retrieval-based-Voice-Conversion-WebUI](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI) | 音色转换、实时变声、训练 |
| GPT-SoVITS | [RVC-Boss/GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS) | 少样本克隆、训练 |
| MOSS-TTS-Nano | [OpenMOSS/MOSS-TTS-Nano](https://github.com/OpenMOSS/MOSS-TTS-Nano) | 零样本克隆 |
| moss_audio_tokenizer | [OpenMOSS/moss_audio_tokenizer](https://github.com/OpenMOSS/moss_audio_tokenizer) | MOSS 音频编解码 |

首次启动时应用会自动检测引擎是否安装，缺失的引擎会在顶栏显示灰色指示灯，点击即可查看安装教程。

## 开发者快速开始

```bash
# 1. 克隆仓库
git clone <repo-url>
cd moka-studio

# 2. 创建虚拟环境
python -m venv venv
venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 安装外部引擎（放到 external/ 目录下）
#    参考上方链接克隆对应仓库

# 5. 运行
python src/app.py
```

## 测试

```bash
pytest tests/ -v
# 188 passed, 0 failed
```

## 发行版

普通用户请下载 **MokaStudio Setup.exe** 安装器，开箱即用，无需手动配置 Python 或外部引擎。

## 许可

[LICENSE](LICENSE)
