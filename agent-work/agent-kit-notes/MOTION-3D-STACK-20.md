# 动效 / 3D / 可编程视频工具链 · 20 仓库入库笔记（2026-12-02）

用户 2026-12-02 晚发来 20 个 GitHub 仓库（分镜、3D、物理、踩点配乐方向），要求「自己学习好这些技能」。
处置：15 个全量源码下载存档于 `~/workspace/agent-kit/repos/<名>/`；blender、three.js、remotion 三个超大仓只存 README + LICENSE 原文（文件夹内有 ARCHIVE-NOTE.txt 标注）；whisperX、FFmpeg 上一批已入库，本次跳过下载。README 与 LICENSE 已逐个读过。未安装、未运行。

一句话总述：上一批 20 个补的是「AI 出片生产线」（生成、口型、语音、剪辑、后处理），这一批补的是「程序化包装与合成线」——可编程合成（Remotion）、科普动画（Manim）、动效层（GSAP/Motion/Lottie）、3D 层（Three.js/Blender）、卡点（librosa）、免费素材（Openverse）。两批拼起来才是完整生产线，对位关系见文末「融汇贯通」一节。

## 技能类（给 AI Agent 用的方法论/技能包）

- **motion-design-skill**（LottieFiles）— MIT。迪士尼 12 动画法则 + 缓动/编排的方法论技能，教 Agent 先想时间、缓动、情绪再写动画代码，实现无关（CSS/GSAP/Lottie/弹簧都适用）。是这批所有动效工具的「上游大脑」。
- **remotion-skills**（remotion-dev）— ⚠️ **仓库未附 LICENSE 文件**（package.json 也未声明 license）。Remotion 官方 Agent 技能库：在 Remotion 项目里工作的最佳实践集合，用 `npx remotion skills add` 装。是 Remotion 的配套指导层，商用引用其文本前先核条款。
- **anatomy**（wheresryan22）— MIT。一个 Claude 技能：把概念做成可交互的等距剖面图（SVG/WebGL/3D，零件精细、零依赖，Node ≥20.10）。适合产品结构讲解的静态/交互图。
- **anatomy-reveal-skill**（annnguyentt）— MIT。anatomy 的视频版技能：任意实物（照片或名字即可）→ 等距剖面模型 → 直接产出「爆炸拆解」短片 MP4（默认 9:16 1080×1920、30fps、3–60 秒，含翻滚入场、微距特写、拆解再组装）。依赖 Node 20+、Chrome、ffmpeg、ImageMagick 7。**与带货线直接对口**：产品拆解展示片。

## 可编程视频合成

- **remotion**（remotion-dev）— ⚠️ **Remotion License（非标准许可）**，仅文字存档。用 React 写视频：组件即画面，数据驱动批量出片，自带时间轴/转场/字幕/音频 API，服务端渲染成 MP4。许可要点：个人、非营利、**员工 ≤3 人的营利组织可免费商用**；超过规模的营利组织要买 Company License；禁止拿它的代码改个衍生品去卖。我们公司规模若超 3 名员工，正式商用前必须核这条。
- （配套：remotion-skills 见上；渲染最终落到 FFmpeg 编码，与已有底座衔接。）

## 科普动画

- **manim**（ManimCommunity，3Blue1Brown 发起）— MIT。Python 写数学/科普动画：公式推导、几何变换、图表动画，精确可控。和我们外星人奶茶科普线的「身体旅行」段是天然搭档——抽象机制（糖代谢、血管沉积）用 Manim 做示意动画，比 AI 生成画面准确得多。

## 动效层（Web 动画引擎与格式）

- **GSAP**（greensock）— ⚠️ **GreenSock Standard 'no charge' License（非 OSI 开源许可）**。行业标杆动画时间轴库：时间轴编排、ScrollTrigger、MorphSVG、SplitText 等全套插件现已**全部免费（含商用）**，但许可是它自家的标准许可（免费使用，不可转售 GSAP 本身），不是 MIT。动效层二选一时的「时间轴派」代表。
- **motion**（motiondivision，前 Framer Motion）— MIT。现代动效库：弹簧物理、布局动画、手势、滚动驱动，React/Vue/原生 JS 都能用。动效层二选一时的「弹簧物理派」代表，与 GSAP 是替代关系（按项目选一）。
- **lottie-web**（airbnb）— MIT。播放 After Effects 经 Bodymovin 导出的 Lottie JSON 矢量动画，体量小、可交互。是动效的「素材格式层」：设计师产出 → 前端/Remotion 里播放。
- **hairline**（lucasmarkes）— MIT。33 个等距线条 SVG 图形组件，响应指针交互，零依赖。风格化线条点缀（片头/转场/数据图装饰），Three.js 之外的轻量 2.5D 选择。

## 3D 层

- **blender**（blender）— ⚠️ **GPL-3.0**，仅文字存档。全功能 3D 创作套件：建模、骨骼绑定、动画、模拟、渲染、合成、剪辑一体。用它渲染出的视频/图片**不被 GPL 传染**（产出物归作者），红线在分发 Blender 本体或改造版时才触发。定位：离线高质量 3D 片段的源头（产品建模、角色动画），回合制生产，不做实时。
- **three.js**（mrdoob）— MIT，仅文字存档。Web 3D 标准库（WebGL/WebGPU），场景、相机、运镜全在浏览器里跑。下面四个 pmndrs/生态件都挂在它身上。
- **react-three-rapier**（pmndrs）— MIT。Three.js（react-three-fiber）的 Rapier 物理引擎绑定：刚体、碰撞、重力。给 3D 场景加真实物理（产品掉落、堆叠、碰撞演示）。
- **react-postprocessing**（pmndrs）— MIT。Three.js 后期特效链封装：光晕、景深、暗角、噪点等电影感后期，几行代码挂满一串效果。
- **three.quarks**（Alchemist0823）— MIT。Three.js 高性能粒子系统：火焰、烟花、魔法轨迹、液体喷溅等 VFX，带可视化编辑器。
- **tweakpane**（cocopon）— MIT。实时调参面板（拖滑杆改参数、监视数值）。不是成片工具，是 3D/动效开发期的「方向盘」：调运镜、粒子、物理参数时不用改代码重跑。

## 音频分析与免费素材

- **openverse**（WordPress）— 代码 MIT；**它索引的素材各自带 CC 许可，必须逐条核**（CC0/BY 可商用，BY-SA 要署名同享，带 NC 的不可商用）。开放许可媒体搜索引擎（图片+音频），API 免 Key 可匿名调用（有限速）。补的是「真实素材源」：B-roll 照片、环境音、免费音乐，不用全靠 AI 生成。
- **librosa**（librosa）— ISC（宽松许可）。Python 音频分析库：节拍跟踪、onset 检测、频谱特征。补的是「卡点」环节：抓出 BGM 的鼓点时间戳，喂给剪辑/合成环节按拍切。

## 已在库（上一批，本次跳过）

- **whisperX**（m-bain）— BSD-2。已存 `repos/whisperX/`，字幕环节既有成员：词级对齐 + 说话人分离。
- **FFmpeg**（FFmpeg）— LGPL-2.1 为主。已存 `repos/FFmpeg/`，全线底座，本机已在用（8.1.2）。

## 分层结论（在哪台机器能落地）

- **本机（这台 VM，无 GPU）可直接用**：librosa（pip 装，已有 .venv-stack 先例）、manim（CPU 渲染短片可行，需补 LaTeX 才能排公式）、GSAP/Motion/Lottie/hairline（Node 库，写代码零门槛）、Remotion（Node + 无头 Chrome 渲染，短片 CPU 可跑、长片慢）、四个技能包（纯文本，随时装进 Agent 工作流）。
- **家用机（RTX 4080 SUPER）主力**：Blender（GPU 渲染）、Three.js 全家桶经 Chrome/Remotion 出片（GPU 加速）、anatomy-reveal-skill（要 Chrome + ImageMagick，出片在本机也能跑，家用机更快）。
- **仅参考/注意许可**：remotion（规模门槛）、GSAP（自有许可）、remotion-skills（无许可文件）、openverse 素材（逐条核 CC 条款）、blender（GPL 只约束分发本体，不约束产出物）。

## 融汇贯通：与已有装备的拼图

已有生产线（上一批 20 个）：出片 Wan2.2/LTX → 口型 MuseTalk → 语音 CosyVoice/kokoro → BGM ACE-Step → 音效 MMAudio → 字幕 faster-whisper/whisperX/pysubs2 → 剪辑 PySceneDetect/auto-editor → 合成（此前只有 FFmpeg 手工直拼）→ 后处理 Real-ESRGAN/RIFE → 底座 FFmpeg。
这批 20 个逐个对位如下（关系只有三种：替代=同环节二选一，互补=同环节分工，上下游=前后道工序）：

| 新工具 | 落在哪个环节 | 与已有工具的关系 | 生产用法（直接照做） |
|---|---|---|---|
| Remotion | **新增「可编程合成/包装」环节**：剪辑之后、后处理之前 | 与 FFmpeg 是**上下游**（Remotion 内部仍调 FFmpeg 编码，但替代 produce.py 里手写 ffmpeg 拼标题卡/字幕/画中画的部分）；与 PySceneDetect/auto-editor **互补**（它们出粗剪片段，Remotion 做精编合成） | 固定片头片尾、标题卡、字幕样式、商品信息条、批量套版出片，全部改到 Remotion 模板里，改数据即出新片 |
| remotion-skills | Remotion 的指导层（最上游） | 与 Remotion **上下游**（技能指导引擎用法） | 装进 Agent 工作流，写 Remotion 模板时按官方最佳实践来 |
| Manim | **新增「科普动画」出片支线**，与出片环节并行 | 与 Wan2.2/LTX **互补**（精确示意 vs AI 画面）；产出片段回主线，与其他片段在 Remotion 里汇合 | 外星人奶茶续集的身体内部机制（脂肪打包、血管沉积）用 Manim 画示意动画，不再全靠生成画面硬凑 |
| motion-design-skill | **新增「动效方法论」层**，所有动效的最上游 | 与 GSAP/Motion/Lottie **上下游**（法则决定实现） | 任何动效开工前先按 12 法则定节奏和缓动，再选引擎落地 |
| GSAP | 动效层（Remotion/Web 场景内部） | 与 Motion **替代**（时间轴派 vs 弹簧派，一项目选一）；是 Remotion 的**上游供给**（动画曲线由它算） | 复杂时间轴编排、文字拆分动画、路径运动优先 GSAP |
| Motion | 动效层（同上） | 与 GSAP **替代**；Remotion 的**上游供给** | 弹簧物理感强的弹性入场、布局动画优先 Motion |
| lottie-web | 动效素材格式层 | 与 GSAP/Motion **互补**（它们是引擎，它是素材格式）；素材经 Remotion 合成进成片 | 买/做的 AE 动效包（转场、贴纸、图标动画）以 Lottie 形式进模板库复用 |
| hairline | 风格化图形组件（动效层点缀） | 与 Three.js **互补**（2.5D 线条 vs 真 3D） | 片头、数据段、转场用等距线条图形做轻量装饰 |
| Blender | **新增「3D 内容生产」源头**，与出片环节并行 | 与 Wan2.2/LTX **互补**（可控建模渲染 vs AI 生成）；与 Three.js **互补分工**（离线高质量 vs Web 实时轻量）；产出物经 FFmpeg/Remotion 回主线 | 客户产品建模、爆炸图动画、角色骨骼动画这类要精确可控的镜头；回合制生产，提前排期 |
| three.js | Web 3D 场景层（3D 支线） | 与 Blender **互补**（见上）；是下面四个生态件的**底座（上游）** | 快速 3D 场景、电影运镜短片、交互式产品展示页 |
| react-three-rapier | 3D 物理（three.js 场景内） | three.js 的**下游插件**；与 Blender 的物理模拟**互补**（实时近似 vs 离线精确） | 产品掉落/堆叠/碰撞类演示镜头 |
| three.quarks | 3D 粒子特效（three.js 场景内） | three.js 的**下游插件**；与 MMAudio **互补**（它管画面粒子，MMAudio 管对应音效） | 火花、烟雾、魔法轨迹等点缀镜头，与音效对齐出片 |
| react-postprocessing | 3D 后期（three.js 渲染后） | three.js 的**下游**；与 Real-ESRGAN/RIFE **互补**（它做风格化后期：光晕/景深；那两个做画质修复：超分/补帧，顺序是先它后修复） | 3D 片段出片前统一挂电影感后期链 |
| tweakpane | 开发调参工具（不进成片链） | three.js/动效层的**旁路工具** | 调运镜、粒子、物理参数时挂面板拖参，定版后把参数写死进模板 |
| anatomy | 产品讲解图（静态/交互支线） | 与 anatomy-reveal **上下游**（先有剖面模型，再出拆解片）；与 Manim **互补**（实物结构 vs 抽象原理） | 带货产品的结构讲解图、详情页剖面图 |
| anatomy-reveal-skill | 产品拆解短片（独立成片支线） | 与主线**互补**：可独立成片发布，也可作片段进 Remotion 与真人/口播片段汇合；与 Wan2.2 **互补**（几何精确拆解 vs 生成画面） | 客户产品的「爆炸拆解」展示片：给一张产品图或名字就出 9:16 成片 |
| librosa | **新增「卡点分析」环节**：剪辑的上游 | 与 ACE-Step **上下游**（ACE-Step 生成 BGM → librosa 抓鼓点时间戳 → 喂剪辑/合成按拍切）；与 PySceneDetect **互补**（一个按声音拍点、一个按画面切点，两个切点表合并用） | 卡点类短视频（多镜头卡点是提示词库里最大品类）先跑 librosa 出拍点表，再让 Remotion 按拍点排片段 |
| Openverse | **新增「免费素材源」环节**：素材层 | 与 Wan2.2 生成素材、MMAudio 生成音效**互补**（真实素材 vs 生成素材）；图片/音频素材分别喂出片和音效环节 | B-roll、环境底图、真实音效先来这里搜（逐条核 CC：只用 CC0/BY，商用避开 NC），搜不到再花算力生成 |
| whisperX | 字幕环节（已有成员） | 与 faster-whisper **互补**（词级对齐+说话人分离更细，正式成片用它、草稿用 faster-whisper）；字幕文件经 pysubs2 整理后进 Remotion 烧录 | 本次无新增动作，管线里继续用 |
| FFmpeg | 全线底座（已有） | 与 Remotion/Manim/anatomy-reveal 都是**上下游**（它们最终都落到 FFmpeg 编码/转码） | 本次无新增动作，继续当地基 |

### 拼图结论（这批到底补了哪几块）

1. **合成包装从「手工业」变「模板业」**：以前成片靠 produce.py + ffmpeg 命令硬拼，Remotion 落地后，片头、字幕条、商品卡、套版批量出片全走模板——这是对现有管线改动最大的一块。
2. **科普线有了精确表达工具**：Manim（抽象原理）+ anatomy-reveal（实物拆解）让科普/带货讲解不再只能靠 AI 生成画面猜，外星人奶茶续集和客户产品片都有正解。
3. **动效有了「法则→引擎→格式」完整链**：motion-design-skill 定法则，GSAP/Motion 二选一做引擎，Lottie 沉淀可复用动效素材。
4. **3D 从无到有，但分工清楚**：Blender 管离线高质量（排期生产），Three.js 全家桶管 Web 实时（快速出片），互不替代；tweakpane 只做调参、不进成片链。
5. **剪辑有了耳朵**：librosa 的拍点表 + PySceneDetect 的画面切点表合并，卡点视频第一次能全自动对拍。
6. **素材多了一条免费腿**：Openverse 先搜真实素材、搜不到再生成，省算力；但 CC 逐条核是铁律，尤其避开 NC。

### 落地顺序建议（未开工）

1. 先 librosa + Remotion：给 .venv-stack 装 librosa 出拍点表，再用 Remotion 重做 produce.py 的合成段（模板化片头/字幕/商品卡）。
2. 再 Manim：给外星人奶茶第三集做一段血管示意动画，验证科普支线。
3. 然后 Openverse：写个搜索小脚本（免 Key API），接进素材准备环节，许可过滤只留 CC0/BY。
4. 最后 3D 层：等家用机（4080 SUPER）就位，先跑 anatomy-reveal 的官方示例（咖啡机拆解）验链路，再碰 Blender/Three.js 模板。
