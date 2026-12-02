# 全栈视频工具链 · 20 仓库入库笔记（2026-12-02）

用户 2026-12-02 晚发来 20 个 GitHub 仓库（语音转写有讹字，已逐个还原核对），要求「全部读取」。
处置：源码全量下载存档于 `~/workspace/agent-kit/repos/<名>/`，README 与 LICENSE 已逐个读过。
未安装、未运行（均为工具/模型代码，落地时按需装到家用机/部署机）。

## 按管线环节分组

### 工作流引擎
- **ComfyUI**（Comfy-Org）— 节点式 AI 创作引擎，可串起下面几乎所有模型做图/视频/音频。**GPL-3.0**：自用运行没问题，把它改了再分发/嵌进卖的产品要守 copyleft，商用集成前先评估。

### 视频生成
- **Wan2.2**（Wan-Video，阿里通义万相）— Apache-2.0。MoE 架构文生/图生视频，权重在 HF/ModelScope 另下。
- **LTX-Video**（Lightricks）— Apache-2.0。注意：此仓库已是 Legacy，官方推荐新项目用 **LTX-2.5**（原生多镜头+音画同步）。

### 数字人 / 口型（与 LiveTalking 线直接相关）
- **MuseTalk**（TMElyralab，腾讯音乐）— MIT。实时高质量口型同步，**正是 LiveTalking 默认 musetalk 模型的上游**。
- **LivePortrait**（KwaiVGI，快手）— MIT。一张肖像+驱动视频→表情姿态迁移动画。
- **SadTalker**（OpenTalker，腾讯）— Apache-2.0（README 声明已去掉非商用限制）。单张照片+音频→说话头像，老牌方案，效果不如 MuseTalk 实时路线。

### 语音合成 TTS
- **CosyVoice**（FunAudioLLM，阿里）— Apache-2.0，现版 Fun-CosyVoice 3.0。**LiveTalking 的克隆音色路线就是它**，与 VoxCPM 同赛道。
- **fish-speech**（fishaudio）— ⚠️ **Fish Audio Community License（非标准开源）**：商用条款要单独核，未确认前不进产品线，只作技术参考。
- **kokoro**（hexgrad）— Apache-2.0，权重同为 Apache。82M 超小 TTS，极快极省，适合做管线里的轻量旁白/预览音色。

### 音乐与音效
- **ACE-Step**（ace-step）— Apache-2.0。文本生成音乐（3.5B），正好补我们成片一直缺的 **BGM** 环节。
- **MMAudio**（hkchengrex，Sony）— MIT。视频→音效/拟音合成（CVPR 2025），给无声生成片段配环境音。
- **demucs**（facebookresearch，Meta）— MIT。人声/伴奏分离。注意：原仓库已停维护，作者 fork 在 adefossez/demucs。

### 语音识别与字幕
- **faster-whisper**（SYSTRAN）— MIT。**我们管线已在用**（配音对齐/字幕时间戳就是它）。
- **whisperX**（m-bain）— BSD-2。词级对齐+说话人分离，比裸 faster-whisper 更细。
- **pysubs2**（tkarabela）— MIT。字幕文件编辑库（SRT/ASS/VTT 互转与修改），比手写脚本正规。

### 剪辑与增强
- **PySceneDetect**（Breakthrough）— BSD-3。镜头切分检测，autoclip 类切片管线的基础件，v0.7.3。
- **auto-editor**（WyattBlue）— 公共领域（Unlicense）。按音量自动剪静音段，粗剪提速。
- **Real-ESRGAN**（xinntao，腾讯 ARC）— BSD-3。图/视频超分修复，成片放大到 1080p/4K 前处理。
- **RIFE**（hzwer，旷视 ECCV2022）— MIT。补帧插帧；作者推荐 Practical-RIFE 给扩散生成视频做后处理（治生成视频的卡顿感）。

### 底座
- **FFmpeg**（FFmpeg）— LGPL-2.1 为主。**已在用**（本机 8.1.2），全部合成/烧字幕/混音都靠它；源码存档备查。

## 与现有工作的关系
- 数字人线：MuseTalk + CosyVoice 就是 LiveTalking 的内部两件套，源码在手后调参/排障不用再猜。
- 视频线：这套正好补齐我们管线的缺口——ACE-Step 补 BGM、MMAudio 补音效、Real-ESRGAN+RIFE 补画质后处理、PySceneDetect 补长视频切片（autoclip 之外多一条自研路）。
- 落地顺序建议（未开工）：先在家用机 ComfyUI 里串 Wan2.2/LTX 做本地出片试验，再决定哪些进 produce.py 管线。
