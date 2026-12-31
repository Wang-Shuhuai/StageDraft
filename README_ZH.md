<p align="center"><img src="assets/StageDraft-wordmark.svg" alt="StageDraft" width="345"></p>

<h1 align="center">StageDraft · 以阶段规划引导二维草稿绘制的物理视频生成框架</h1>

<p align="center"><a href="README.md">English</a> · <strong>中文版</strong></p>

<p align="center">Shuhuai Wang<sup>1,2</sup> · Jingtong Zhao<sup>1,2</sup> · Jiang Liu<sup>1,3</sup> · Han Fang<sup>1</sup> · Zhiyu Lin<sup>1</sup> · Ruizhi Chen<sup>1,∗</sup> · Hao Sun<sup>1,∗</sup></p>
<p align="center">
  <sup>1</sup> Xingchen AGI Lab, China Telecom Artificial Intelligence Technology (Beijing) Co., Ltd.<br>
  <sup>2</sup> Beijing University of Posts and Telecommunications &nbsp; · &nbsp; <sup>3</sup> Xi’an Jiaotong University<br>
  <sup>∗</sup> 通讯作者
</p>

<p align="center"><a href="#生成效果展示">生成效果展示</a> · <a href="#研究动机">研究动机</a> · <a href="#模型框架">模型框架</a> · <a href="#快速开始">快速开始</a> · <a href="evaluation/README_ZH.md">评测说明</a></p>

StageDraft turns a text prompt into a 2D sketch and three stage captions. A frozen SigLIP encoder and a small matching head guide contour detail and filming cues. MiniMax-H3 then generates the video from the sketch and text.

StageDraft 把英文描述转成二维草稿和初态、过程、终态三段文字。冻结的 SigLIP 编码器与匹配头对照草稿和描述，按需补充拍摄提示并调整逐帧轮廓细节。MiniMax-H3 使用草稿和提示词生成视频。

## 生成效果展示

<p align="center"><strong><a href="https://wang-shuhuai.github.io/StageDraft/zh.html#demo">观看全部 12 组演示</a></strong> · <a href="https://wang-shuhuai.github.io/StageDraft/zh.html#results">查看实验结果</a></p>

**失重下的花生酱。** 左侧是二维草稿，右侧是由草稿引导生成的视频。随着罐盖抬起，花生酱逐渐拉伸、分离，漂向四周。

https://github.com/user-attachments/assets/7c0c843e-7148-4a23-bd3b-354dca097bef

<p align="center"><a href="https://wang-shuhuai.github.io/StageDraft/zh.html?clip=V4#demo">互动对比</a> · <a href="https://wang-shuhuai.github.io/StageDraft/videos/V4.mp4">生成视频（MP4）</a></p>

## 研究动机

<p align="center">
  <a href="assets/motivation.png"><img src="assets/motivation.png" width="100%" alt="从不同角度观察开罐瞬间，与固定视角下花生酱从密封到拉伸再到分散的连续画面对比"></a>
</p>

**图 1 · 取景如何影响物理过程的可见性。** 俯视时，罐盖挡住了花生酱。侧面取景太近，抬起的罐盖又会移出画面。StageDraft 先在二维草稿中安排罐口和罐盖的位置，让两者始终同框，便于观察花生酱如何拉伸、分离并漂散。

## 模型框架

<p align="center">
  <a href="assets/framework.png"><img src="assets/framework.png" width="100%" alt="StageDraft 联合规划画面布局和事件阶段，调整草稿轮廓并补充拍摄提示，再由 MiniMax-H3 生成视频"></a>
</p>

**图 2 · StageDraft 的生成流程。** 以开罐为例，二维草稿确定罐盖和罐口在画面中的位置，三段文字分别描述密封、拉伸和漂散。两者共同引导视频生成。

1. [规划器](src/stagedraft/online/planner.py)将[绘图指令](instructions/stagedraft.en.txt)与原题交给语言模型，生成符合[格式要求](instructions/plan.schema.json)的绘图程序和三段描述。
2. [渲染器](src/stagedraft/online/render.py)绘制 120 帧草稿。[SigLIP](src/stagedraft/online/siglip.py)从中选取 13 帧，比较画面与各阶段描述。
3. [条件生成模块](src/stagedraft/online/adaptive_constraints.py)根据匹配分数补充拍摄提示，在保持整段平均轮廓权重的前提下分配逐帧权重。
4. [MiniMax 客户端](src/stagedraft/minimax.py)按[生成配置](configs/minimax_h3.json)提交草稿和提示词，每题生成一条视频。

## 快速开始

仓库包含[匹配头](weights/siglip_head.json)、生成代码、VBench 三个物理维度的官方评测代码及 PhyGenBench 汇总工具。题库和大型模型单独下载。每次实验从原题生成视频，再评测本次成片。

### 1. 安装环境

在仓库根目录使用 Python 3.10 或更高版本，安装依赖并运行离线测试。

```bash
python -m pip install -e ".[online]"
python scripts/run.py --help
python scripts/test.py
```

### 2. 下载题库

在仓库根目录运行以下命令，从两个基准的官方仓库下载固定版本的题库并生成本地输入文件。这一步只需要 Python 标准库。

```bash
python scripts/run.py download
```

| 基准 | 官方文件 | 仅下载该基准 |
| --- | --- | --- |
| VBench-2.0 | [VBench2_full_info.json](https://raw.githubusercontent.com/Vchitect/VBench/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0/vbench2/VBench2_full_info.json) | `python scripts/run.py download --dataset vbench2` |
| PhyGenBench | [prompts.json](https://raw.githubusercontent.com/PhyGenBench/PhyGenBench/6afd52f9060bb232cfab1668459010f13bb3de0d/PhyGenBench/prompts.json) | `python scripts/run.py download --dataset phygenbench` |

VBench 取力学、热学、材料全部 157 题和对应的 290 个辅助问题。PhyGenBench 取全部 160 题。程序将原题写到 `data/prompts/`，分类和评测用辅助问题写到 `evaluation/` 下。这些文件均已排除在 Git 和发布包之外。

离线使用时，点击上表链接下载所需 JSON，保留原文件名并放入同一目录。运行 `python scripts/run.py download --from-dir /path/to/json` 导入。只准备了一个文件时，加上对应的 `--dataset` 参数。

### 3. 准备 SigLIP 与绘图环境

下载 [Google SigLIP](https://huggingface.co/google/siglip-so400m-patch14-384) 并构建隔离执行绘图程序的 Docker 镜像。

```bash
python experiments/linear_head/fetch_siglip.py
docker build -t stagedraft-renderer:local src/stagedraft/online
```

已有编码器可跳过下载，通过 `STAGEDRAFT_SIGLIP_DIR` 或 `--siglip-dir` 指定目录。匹配头可直接使用，训练方法见[线性头训练](experiments/README_ZH.md)。

### 4. 准备草稿与提示词

复制 [.env.example](.env.example) 为本地 `.env`，填写 `PLANNER_BASE_URL`、`PLANNER_API_KEY` 和 `PLANNER_MODEL`。规划服务须支持 Chat Completions 和 JSON Schema 输出。程序会在基础地址后追加 `/chat/completions`。请勿提交密钥。

以下命令对 VBench 三个物理维度的 157 条原题调用规划服务、渲染草稿并运行 SigLIP，完成后停在提交 MiniMax 之前。处理 PhyGenBench 的 160 条原题时，将数据集改为 `phygenbench`。

```bash
python scripts/run.py online --dataset vbench2 --run-id run01 --prepare-only
```

每题只保存提交给 MiniMax-H3 的草稿 `draft.mp4` 和提示词 `prompt.txt`，位于 `runs/online/run01/vbench2/conditions/<题号>/`。绘图程序、匹配分数和逐帧权重仅在内存中计算。

### 5. 生成视频

按[部署说明](weights/README_ZH.md)启动 MiniMax-H3 Ref2VA 服务。服务端和客户端必须能读取相同的草稿绝对路径。默认地址为 `http://127.0.0.1:30011`，也可在准备草稿前设置 `STAGEDRAFT_SERVER`。

```bash
python scripts/run.py online --dataset vbench2 --run-id run01 --resume
```

`--resume` 根据本批次的 `run.json` 复用已有草稿并继续生成。该文件只保存续跑需要的配置、文件大小与修改时间、当前任务状态和任务编号。请保持模型、配置和服务地址一致，续跑前不要改动输入文件。成片保存在 `final/`，完整批次生成后会写出 `handoff.json`。

如果服务已经就绪，可在新运行中直接执行第 4 步命令并省略 `--prepare-only`，一次完成全部流程。

### 6. 评测本次成片

按[评测说明](evaluation/README_ZH.md)配置 VBench 环境，指定本地 LLaVA-Video 模型目录。

```bash
python scripts/run.py evaluate --dataset vbench2 --run-id run01 --llava-dir /path/to/LLaVA-Video-7B-Qwen2
```

全部 157 条成片都交给官方评测器。每类有效题数由本次评测决定，程序汇总三类通过率的宏平均。PhyGenBench 的 160 条成片使用外部评测器的 open 分数，操作见[评测说明](evaluation/README_ZH.md)。数据及代码来源见[来源说明](NOTICE.md)。

## 打包

运行 `python scripts/package.py --out ../StageDraft-GitHub.zip` 可将源码、配置、文档、两张论文插图、测试和匹配头打包到一个新文件。
