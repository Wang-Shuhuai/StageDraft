<p align="center"><img src="assets/StageDraft-wordmark.svg" alt="StageDraft" width="345"></p>

<h1 align="center">StageDraft: A Stage-Wise Planning-Guided 2D Drafting Framework for Physical Video Generation</h1>

<p align="center"><strong>English</strong> · <a href="README_ZH.md">中文版</a></p>

<p align="center">Shuhuai Wang<sup>1,2</sup> · Jingtong Zhao<sup>1,2</sup> · Jiang Liu<sup>1,3</sup> · Han Fang<sup>1</sup> · Zhiyu Lin<sup>1</sup> · Ruizhi Chen<sup>1,∗</sup> · Hao Sun<sup>1,∗</sup></p>
<p align="center">
  <sup>1</sup> Xingchen AGI Lab, China Telecom Artificial Intelligence Technology (Beijing) Co., Ltd.<br>
  <sup>2</sup> Beijing University of Posts and Telecommunications &nbsp; · &nbsp; <sup>3</sup> Xi’an Jiaotong University<br>
  <sup>∗</sup> Corresponding authors
</p>

<p align="center"><a href="#video-showcase">Video Showcase</a> · <a href="#motivation">Motivation</a> · <a href="#how-it-works">How it works</a> · <a href="#quick-start">Quick start</a> · <a href="evaluation/README.md">Evaluation guide</a></p>

StageDraft turns a text prompt into an animated 2D sketch and three captions describing the initial state, the interaction, and the outcome. A frozen SigLIP encoder and a small matching head compare the sketch with the captions. StageDraft uses the scores to adjust contour detail in each frame and add camera directions where needed. MiniMax-H3 then generates a video from the sketch and the text.

## Video Showcase

<p align="center"><strong><a href="https://wang-shuhuai.github.io/StageDraft/#demo">Watch all 12 video demos</a></strong> · <a href="https://wang-shuhuai.github.io/StageDraft/#results">View benchmark results</a></p>

**Peanut butter in space.** The 2D sketch on the left guides the generated video on the right. As the lid lifts, the peanut butter stretches, separates, and floats away.

https://github.com/user-attachments/assets/7c0c843e-7148-4a23-bd3b-354dca097bef

<p align="center"><a href="https://wang-shuhuai.github.io/StageDraft/?clip=V4#demo">Interactive comparison</a> · <a href="https://wang-shuhuai.github.io/StageDraft/videos/V4.mp4">Generated video (MP4)</a></p>

## Motivation

<p align="center">
  <a href="assets/motivation.png"><img src="assets/motivation.png" width="100%" alt="Different camera angles on a jar of peanut butter, compared with a fixed view that shows the jar opening and the peanut butter stretching and drifting apart."></a>
</p>

**Figure 1 · How framing affects what we can see.** From above, the lid hides the peanut butter. In a tight side view, the lid moves out of frame as it rises. StageDraft plans the positions of the lid and jar rim in the 2D sketch so both stay in view as the peanut butter stretches, separates, and drifts apart.

## How it works

<p align="center">
  <a href="assets/framework.png"><img src="assets/framework.png" width="100%" alt="StageDraft plans the scene layout and event stages, refines the sketch contours, and adds camera directions before MiniMax-H3 generates the video."></a>
</p>

**Figure 2 · The StageDraft pipeline.** In the jar example, the sketch places the lid and jar rim in the frame. The three captions describe the sealed jar, the stretching peanut butter, and its dispersal. The sketch and captions guide video generation together.

1. The [planner](src/stagedraft/online/planner.py) sends the original prompt and [drawing instructions](instructions/stagedraft.en.txt) to a language model. The model returns a drawing program and three captions that follow the [JSON schema](instructions/plan.schema.json).
2. The [renderer](src/stagedraft/online/render.py) draws a 120-frame sketch. [SigLIP](src/stagedraft/online/siglip.py) compares 13 sampled frames with the three captions.
3. The [conditioning module](src/stagedraft/online/adaptive_constraints.py) uses the match scores to add camera directions and adjust the contour weights for individual frames while keeping the average weight across the sketch unchanged.
4. The [MiniMax client](src/stagedraft/minimax.py) submits the sketch and text using the [generation settings](configs/minimax_h3.json). MiniMax-H3 generates one video per prompt.

## Quick start

This repository includes the [matching head](weights/siglip_head.json), video generation code, official evaluators for three VBench physics dimensions, and tools for aggregating PhyGenBench scores. Download the benchmark prompts and large model checkpoints separately. Each run generates videos from the original prompts and evaluates the videos from that run.

### 1. Install dependencies

Use Python 3.10 or later. From the repository root, install the dependencies, check the command-line options, and run the offline tests.

```bash
python -m pip install -e ".[online]"
python scripts/run.py --help
python scripts/test.py
```

### 2. Download the benchmark prompts

Run the following command from the repository root to download pinned versions of both benchmarks from their official repositories and prepare the local input files. This step uses only the Python standard library.

```bash
python scripts/run.py download
```

| Benchmark | Official file | Download only this benchmark |
| --- | --- | --- |
| VBench-2.0 | [VBench2_full_info.json](https://raw.githubusercontent.com/Vchitect/VBench/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0/vbench2/VBench2_full_info.json) | `python scripts/run.py download --dataset vbench2` |
| PhyGenBench | [prompts.json](https://raw.githubusercontent.com/PhyGenBench/PhyGenBench/6afd52f9060bb232cfab1668459010f13bb3de0d/PhyGenBench/prompts.json) | `python scripts/run.py download --dataset phygenbench` |

For VBench-2.0, the downloader selects all 157 prompts and 290 auxiliary questions across Mechanics, Thermotics, and Material. For PhyGenBench, it selects all 160 prompts. It writes the original prompts to `data/prompts/` and the category labels and auxiliary questions to `evaluation/`. Git and the release archive exclude these files.

For offline use, download the JSON files from the table and put them in the same directory with their original filenames. Import them with `python scripts/run.py download --from-dir /path/to/json`. If you have only one file, add the corresponding `--dataset` option.

### 3. Set up SigLIP and the renderer

Download [Google SigLIP](https://huggingface.co/google/siglip-so400m-patch14-384) and build the Docker image that runs drawing programs in isolation.

```bash
python experiments/linear_head/fetch_siglip.py
docker build -t stagedraft-renderer:local src/stagedraft/online
```

If you already have the encoder, skip the download and point `STAGEDRAFT_SIGLIP_DIR` or `--siglip-dir` to its directory. The bundled matching head is ready to use. To train your own, see the [linear head training guide](experiments/README.md).

### 4. Prepare the sketches and prompts

Copy [.env.example](.env.example) to a local `.env` file and set `PLANNER_BASE_URL`, `PLANNER_API_KEY`, and `PLANNER_MODEL`. The planner service must support Chat Completions and JSON Schema output. StageDraft appends `/chat/completions` to the base URL. Keep your API key out of version control.

The following command calls the planner, renders sketches, and runs SigLIP for all 157 VBench physics prompts. It stops before sending anything to MiniMax-H3. To process all 160 PhyGenBench prompts, change the dataset to `phygenbench`.

```bash
python scripts/run.py online --dataset vbench2 --run-id run01 --prepare-only
```

For each prompt, StageDraft saves only the two inputs to MiniMax-H3, `draft.mp4` and `prompt.txt`, in `runs/online/run01/vbench2/conditions/<prompt-id>/`. The drawing program, match scores, and per-frame weights stay in memory.

### 5. Generate videos

Follow the [deployment guide](weights/README.md) to start the MiniMax-H3 Ref2VA server. The client and server must both be able to read each sketch at the same absolute path. The default server URL is `http://127.0.0.1:30011`. To use a different URL, set `STAGEDRAFT_SERVER` before preparing the sketches.

```bash
python scripts/run.py online --dataset vbench2 --run-id run01 --resume
```

The `--resume` option uses the batch’s `run.json` to reuse existing sketches and continue generation. This file records only the configuration, file sizes and modification times, task status, and task IDs needed to resume the run. Keep the model, configuration, and server URL the same, and leave the input files unchanged.

StageDraft saves completed videos in `final/` and writes `handoff.json` once the entire batch is complete.

If the server is already running, you can prepare sketches and generate videos in one pass. Start a new run with the command in step 4 and omit `--prepare-only`.

### 6. Evaluate the generated videos

Follow the [evaluation guide](evaluation/README.md) to set up the VBench environment, then specify your local LLaVA-Video model directory.

```bash
python scripts/run.py evaluate --dataset vbench2 --run-id run01 --llava-dir /path/to/LLaVA-Video-7B-Qwen2
```

The official VBench evaluators process all 157 videos. The number of valid results in each dimension depends on the run. StageDraft reports the macro-average of the three pass rates.

For the 160 PhyGenBench videos, use the `open` scores from the external evaluator. The [evaluation guide](evaluation/README.md) explains how to import and aggregate them. See [NOTICE.md](NOTICE.md) for data and code sources.

## Packaging

Run `python scripts/package.py --out ../StageDraft-GitHub.zip` to create a new ZIP archive containing the source code, configuration files, documentation in both languages, both figures from the paper, tests, and matching head.
