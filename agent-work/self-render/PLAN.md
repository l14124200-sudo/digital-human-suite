# 自建渲染方案 · LiveTalking 接入计划

定稿：2026-12-01 晚（用户拍板：弃 Vidu 主渲染，成本打下来，产品走包月竞争力路线）

## 选型结论

**lipku/LiveTalking**（GitHub 11,547 星，Apache-2.0 可商用，2026-12-01 当天仍在更新）

- 模型：wav2lip（最轻）/ musetalk（画质好）/ ultralight / ernerf，config 一行切换
- 输入：`/human` 接口收文本（echo 直读 / chat 对话），`/humanaudio` 收音频文件
- TTS：edgetts（免费起步）/ cosyvoice / gpt-sovits（声音克隆）等，模块化
- 输出：WebRTC（浏览器页 :8010）/ RTMP / 虚拟摄像头 — 直播伴侣窗口捕获方式与现链路一致
- 形象：上传视频自动生成 avatar（/avatar.html + avatar API）
- 支持多并发、说话打断、待机动作编排（不说话时播自定义视频）
- 官方提供 Windows 整合包与 UCloud 云镜像，可快速验证

## 与现有系统的接法（只换渲染层）

```
弹幕 → douyinLive → relay → 桥（人设 + DeepSeek 生成回答文本）
                              │ POST /human（echo 模式，文本直读）
                              ▼
                        LiveTalking（TTS + 口型渲染）
                              │ WebRTC 页 / RTMP
                              ▼
                        直播伴侣窗口捕获 → 抖音直播间
```

- 桥、采集、账本、巡检全部不动；桥新增一个 livetalking 渲染适配（把现在的 Vidu 会话驱动换成 /human 文本投递 + 舞台嵌流）
- 声音克隆二期：桥的 OmniVoice 音频走 /humanaudio，或直接用 LiveTalking 的 cosyvoice 克隆，二选一实测后定
- 计费随之改口径：从按秒（Vidu billed_seconds）改包月订阅 + 时长上限，账本结构不变

## 三阶段

1. **验证（家用机，0 成本）**：Windows 整合包跑起来 → 默认形象 → /human 喊话出声出口型 → WebRTC 页进直播伴侣 → 抖音开播 10 分钟。验收：延迟、口型质量、4070S 12G 显存占用、连续稳定性
2. **接入（一周内）**：桥渲染适配 + 人设/弹幕全链路联调 + 客户实例脚本改指 LiveTalking（new-client/start-client 相应更新）
3. **量产（GPU 服务器）**：Ubuntu 22.04 + 3090/4090 24G 起步；实测单卡并发路数（musetalk 预期 1–2 路/卡，待验）；按客户数加卡/加机。AutoDL 可作先行测试场（Linux 原生最顺）

## 接入进度（2026-12-01 晚）

- ✅ 驱动客户端 `bridge/src/livetalking.py`：/human 投递、会话自动发现、打断、音频直喂；模拟服务自测全过（顺带修了 trust_env=False 防系统代理干扰本地服务）
- ✅ 引擎模式开关：config 新增 `renderer.mode = vidu | livetalking`（没配全自动回退 Vidu）；livetalking 模式下 start/stop/chat/say_text 全走 LT（start 只确认 LT 会话、stop 记 seconds 时长供包月计量）。本地端到端实测通过（假 LT 服务收到原文投递），Vidu 默认模式回归无变化（say 仍 409、start 仍走 Vidu 建会话报错路径）
- ✅ 弹幕批量播报 LT 版已接通并本地端到端实测（复读→LLM 整批回答→逐块投递；_ws_ok 改为模式感知；_speak_seq 代号让位）；礼物合并感谢 LT 直投实测通过；动作/点歌仍为 Vidu 专属、LT 模式不用；舞台页在 LT 模式下只作控制台，视频看 LT 自己的 WebRTC 页（直播伴侣捕获对象随之切换）
- ✅ 一键启动/客户实例脚本已改指 LT（new-client 默认 -Renderer livetalking 并写入实例配置；start-client 增加 LT 共享服务启动步、打开 LT 页并提示直播伴侣捕获该窗口；附 start-lt.ps1 模板）；形象/音色 SOP 已成文（AVATAR-VOICE-SOP.md）
- ⏳ 待做：真机部署与实测、CosyVoice 克隆实机启用、PRICING 包月重写

## 风险与待验

- 画质/口型比 Vidu s2 逊一档（预期内，靠 musetalk + 形象素材质量往上追）— 验证阶段用同一张演示形象图对比
- 单卡并发与长播稳定性未实测 — 阶段 1/3 各测一次
- 抖音合规不变：AI 标识、真人场控、账号注册形象等要求与渲染引擎无关，照旧执行
- LiveTalking 自带 LLM 对话模式不用（产品大脑仍是桥里的 DeepSeek + 人设纪律，防编造靠现有机制）
