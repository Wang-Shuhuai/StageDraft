# Evaluating generated videos

<p align="center"><strong>English</strong> · <a href="README_ZH.md">中文版</a></p>

Run all commands from the repository root. Replace `run01` with the run ID you used to generate the videos.

StageDraft verifies the prompt IDs and original prompts in `handoff.json`, checks that each job ID is unique, and validates the videos in `final/`. Missing or duplicate videos and missing scores prevent StageDraft from computing a summary.

## VBench-2.0 physics evaluation

### Setup and evaluation

Follow the [VBench-2.0 installation guide](https://github.com/Vchitect/VBench/blob/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0/README.md#hammer-installation) to set up a separate CUDA environment with the specified versions of [LLaVA-NeXT](https://github.com/LLaVA-VL/LLaVA-NeXT/tree/79ef45a6d8b89b92d7a8525f077c3a3a9894a87d) and [LLaVA-Video-7B-Qwen2](https://huggingface.co/lmms-lab/LLaVA-Video-7B-Qwen2/tree/013210b3aff822f1558b166d39c1046dd109520f).

[Download the benchmark prompts](../README.md#2-download-the-benchmark-prompts) and auxiliary questions before running the evaluation. The [official scoring modules](VBench-2.0/vbench2/) match auxiliary questions to each video by category and original prompt. The generator reads only the original prompts.

Activate the evaluation environment, return to the StageDraft repository root, and specify the local model directory. You can omit `--llava-dir` if your local Hugging Face cache already contains the model revision linked above.

```bash
python scripts/run.py evaluate --dataset vbench2 --run-id run01 --llava-dir /path/to/LLaVA-Video-7B-Qwen2
```

### Scoring and aggregation

StageDraft evaluates all 157 videos, one per prompt, across three dimensions. [Mechanics](VBench-2.0/vbench2/mechanics.py) has 57 prompts, [Thermotics](VBench-2.0/vbench2/thermotics.py) has 50, and [Material](VBench-2.0/vbench2/material.py) has 50.

- **One auxiliary question.** The answer determines whether the video passes (`1`) or fails (`0`).
- **Multiple auxiliary questions.** The first question checks whether the scene meets the required conditions. The evaluator converts the first answer to lowercase. If it contains `yes`, the second answer determines whether the video passes. Otherwise, the evaluator assigns `-1` to the video.

Only videos scored `-1` are excluded. Videos scored `0` count toward the denominator. For each dimension, StageDraft divides the number of passes by the number of valid videos. The macro-average is the arithmetic mean of the three unrounded pass rates. If any dimension has no valid videos, StageDraft stops without computing the summary.

The terminal shows the counts of valid and excluded videos and the macro-average. StageDraft saves the per-dimension statistics and excluded prompt IDs to `runs/online/run01/vbench2/evaluation/summary.json`. Use a new run ID if you regenerate the videos from scratch.

This evaluation covers only the three dimensions above, with one video per prompt. The [full VBench-2.0 Physics Score](https://github.com/Vchitect/VBench/blob/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0/scripts/constant.py#L90-L95) also includes multi-view consistency.

## PhyGenBench

After generating all 160 videos, export the manifest for this run.

```bash
python scripts/run.py evaluate --dataset phygenbench --run-id run01 --prepare-only
```

Pass `runs/online/run01/phygenbench/evaluation_input/manifest.json` and the corresponding videos to the [PhyGenBench open evaluator](https://github.com/PhyGenBench/PhyGenBench/blob/6afd52f9060bb232cfab1668459010f13bb3de0d/PhyGenEval/overall.py#L196-L226). Save the raw `open` scores for this run in a UTF-8 CSV file with the header `id,score`. Include one row per prompt ID, with an integer score from 0 to 3.

```bash
python scripts/run.py evaluate --dataset phygenbench --run-id run01 --scores my_phygen_scores.csv
```

StageDraft divides each score by 3 and averages the normalized scores within each category. The benchmark downloader writes the category labels to `evaluation/phygenbench.json`. The four categories are Force, Heat, Light, and Materials. Materials combines physical and chemical properties.

The overall score is the arithmetic mean of the four category means. StageDraft saves the results to `runs/online/run01/phygenbench/evaluation/summary.json`.
