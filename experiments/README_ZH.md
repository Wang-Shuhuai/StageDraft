# 训练 SigLIP 线性匹配头

<p align="center"><a href="README.md">English</a> · <strong>中文版</strong></p>

生成视频时直接使用[随仓库提供的匹配头](../weights/siglip_head.json)。如需自行训练，先在仓库根目录准备依赖和 SigLIP 编码器。

```bash
python -m pip install -r experiments/linear_head/requirements.txt
python experiments/linear_head/fetch_siglip.py
python experiments/linear_head/train_head.py --siglip weights/siglip-so400m-patch14-384 --device cpu --out runs/head.json
```

[训练脚本](linear_head/train_head.py)冻结 SigLIP 编码器，在 256 张合成图上构造 512 对图文训练样本，另用 96 张合成图构造 192 对验证样本。每张图配有一条正确描述和一条颜色或形状不匹配的描述。线性头的三个输入分别是图文余弦相似度、与背景描述平均相似度的差值、与背景描述最高相似度的差值。

输出文件包括特征归一化参数、线性权重、偏置和合成验证集指标。验证集评估颜色与形状匹配能力。视频的物理一致性另按[基准评测流程](../evaluation/README_ZH.md)测量。输出路径需指向新文件，训练不会覆盖已有匹配头。
