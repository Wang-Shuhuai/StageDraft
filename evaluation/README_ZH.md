# 评测本次生成的视频

<p align="center"><a href="README.md">English</a> · <strong>中文版</strong></p>

在仓库根目录运行命令，将 `run01` 换成生成时的运行名。程序会核对 `handoff.json` 和 `final/` 中的题号、原题、任务与成片。缺片、重复视频或缺失评分会中止汇总。

## VBench-2.0 三个物理维度

### 运行

按 [VBench-2.0 安装说明](https://github.com/Vchitect/VBench/blob/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0/README.md#hammer-installation)配置单独的 CUDA 评测环境，使用上游指定的 [LLaVA-NeXT](https://github.com/LLaVA-VL/LLaVA-NeXT/tree/79ef45a6d8b89b92d7a8525f077c3a3a9894a87d) 和 [LLaVA-Video-7B-Qwen2](https://huggingface.co/lmms-lab/LLaVA-Video-7B-Qwen2/tree/013210b3aff822f1558b166d39c1046dd109520f)。在评测环境里回到 StageDraft 根目录，指定本地模型目录。

```bash
python scripts/run.py evaluate --dataset vbench2 --run-id run01 --llava-dir /path/to/LLaVA-Video-7B-Qwen2
```

已在 Hugging Face 本地缓存中下载上述版本时，可省略 `--llava-dir`。请先按[题库下载说明](../README_ZH.md#2-下载题库)获取原题和辅助问题。[官方评分模块](VBench-2.0/vbench2/)使用按类别和原题匹配的辅助问题。生成器只读取原题。

### 判定与汇总

[力学](VBench-2.0/vbench2/mechanics.py) 57 题、[热学](VBench-2.0/vbench2/thermotics.py) 50 题、[材料](VBench-2.0/vbench2/material.py) 50 题，每题生成一条视频，全部 157 条参与评测。

- 只有一个辅助问题时，答案决定通过（`1`）或未通过（`0`）。
- 有多个辅助问题时，首问检查场景条件。首个回答转为小写后不含 `yes`，官方代码将该视频标记为 `-1`。首问满足条件时，第二问决定通过或未通过。
- 仅 `-1` 从该类分母中排除。`0` 计入有效题。每类通过率为通过数除以有效数，宏平均取三类未舍入通过率的算术平均。任何一类没有有效视频时停止汇总。

终端显示本次有效数、排除数和宏平均。分类统计和本次排除题号保存在本地 `runs/online/run01/vbench2/evaluation/summary.json`。再次从头生成时请换一个运行名。此处每题一条视频，仅覆盖上述三个维度，与包含多视角一致性的[完整 Physics Score](https://github.com/Vchitect/VBench/blob/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0/scripts/constant.py#L90-L95)范围不同。

## PhyGenBench

生成全部 160 条视频后导出本批次清单。

```bash
python scripts/run.py evaluate --dataset phygenbench --run-id run01 --prepare-only
```

将 `runs/online/run01/phygenbench/evaluation_input/manifest.json` 及对应成片交给 [PhyGenBench open 评测器](https://github.com/PhyGenBench/PhyGenBench/blob/6afd52f9060bb232cfab1668459010f13bb3de0d/PhyGenEval/overall.py#L196-L226)。将本次的 open 整数原始分整理为 UTF-8 CSV，表头为 `id,score`，每个题号一行，分值为 0 到 3。

```bash
python scripts/run.py evaluate --dataset phygenbench --run-id run01 --scores my_phygen_scores.csv
```

程序将每题得分除以 3，按下载时生成的 `evaluation/phygenbench.json` 计算 Force、Heat、Light 和 Materials 各自的均分，再取四类的算术平均。Materials 合并物理属性和化学属性。结果写入本地 `runs/online/run01/phygenbench/evaluation/summary.json`。
