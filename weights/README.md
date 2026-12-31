# Models and services

<p align="center"><strong>English</strong> · <a href="README_ZH.md">中文版</a></p>

## SigLIP image–text matching

StageDraft uses a frozen [Google SigLIP SO400M Patch14 384](https://huggingface.co/google/siglip-so400m-patch14-384) encoder and a [three-feature linear head](siglip_head.json). After installing the dependencies for online generation, run this command from the repository root to download the encoder.

```bash
python experiments/linear_head/fetch_siglip.py
```

The script saves the model and configuration to `weights/siglip-so400m-patch14-384/`. If you already have a local snapshot, set `STAGEDRAFT_SIGLIP_DIR` or use `--siglip-dir PATH` to point to the directory containing `config.json`, `tokenizer.json`, and `model.safetensors`.

Inference uses only local model files. StageDraft uses CUDA when available. Set `KD_SIGLIP_DEVICE=cpu` to run on the CPU.

The [matching head training guide](../experiments/README.md) describes the synthetic dataset and training commands. To test the local model after downloading the encoder, set `KD_TEST_SIGLIP=1` and run `python scripts/test.py`.

## MiniMax-H3 video generation

Download `model_index.json` and the entire `Ref2VA/` directory from the root of the [MiniMax-H3 model repository](https://huggingface.co/MiniMaxAI/MiniMax-H3). The default model directory is `weights/MiniMax-H3/`. If you store the model elsewhere, set `MODEL_PATH` to a directory named `MiniMax-H3`.

On a Linux host with SGLang installed, start the server on four GPUs. See the [Video-Coder MiniMax-H3 server guide](https://github.com/CYWang735/Video-Coder/tree/main/Minimax-H3-server) for environment setup.

```bash
bash scripts/serve_minimax.sh
```

The server listens on `127.0.0.1:30011` by default. Set `PORT` to change the port. On the client, set `STAGEDRAFT_SERVER` or use `--server` to specify the server URL.

The client and server must both be able to read each sketch at the same absolute path. You can prepare sketches without starting MiniMax-H3.
