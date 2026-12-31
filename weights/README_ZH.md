# 模型与服务

<p align="center"><a href="README.md">English</a> · <strong>中文版</strong></p>

## SigLIP 图文匹配

StageDraft 使用冻结的 [Google SigLIP SO400M Patch14 384](https://huggingface.co/google/siglip-so400m-patch14-384) 和[三特征线性头](siglip_head.json)。安装在线依赖后，在仓库根目录获取编码器。

```bash
python experiments/linear_head/fetch_siglip.py
```

脚本将模型和配置下载到 `weights/siglip-so400m-patch14-384/`。已有本地快照时，可设置 `STAGEDRAFT_SIGLIP_DIR` 或使用 `--siglip-dir PATH` 指向包含 `config.json`、`tokenizer.json` 和 `model.safetensors` 的目录。推理只读取本地模型。默认优先使用 CUDA，设置 `KD_SIGLIP_DEVICE=cpu` 可使用 CPU。

[匹配头训练说明](../experiments/README_ZH.md)给出了合成数据与训练命令。如需测试本地模型，可在准备好编码器后设置 `KD_TEST_SIGLIP=1` 并运行 `python scripts/test.py`。

## MiniMax-H3 视频生成

从 [MiniMax-H3](https://huggingface.co/MiniMaxAI/MiniMax-H3) 准备模型根目录下的 `model_index.json` 和完整的 `Ref2VA/`。默认模型目录是 `weights/MiniMax-H3/`。使用其他存储位置时，将 `MODEL_PATH` 指向以 `MiniMax-H3` 结尾的目录。

在已配置 SGLang 的 Linux 环境中启动四卡服务。部署环境可参考 [Video-Coder 的 MiniMax-H3 服务](https://github.com/CYWang735/Video-Coder/tree/main/Minimax-H3-server)。

```bash
bash scripts/serve_minimax.sh
```

服务默认监听 `127.0.0.1:30011`，可用 `PORT` 修改端口。客户端使用 `STAGEDRAFT_SERVER` 或 `--server` 设置服务地址。服务端和客户端都要能读取同一绝对路径下的草稿。仅准备草稿时无需启动 MiniMax-H3。
