# Training the SigLIP linear matching head

<p align="center"><strong>English</strong> · <a href="README_ZH.md">中文版</a></p>

StageDraft uses the [bundled matching head](../weights/siglip_head.json) for video generation. To train your own head, run these commands from the repository root to install the dependencies, download the SigLIP encoder, and start training.

```bash
python -m pip install -r experiments/linear_head/requirements.txt
python experiments/linear_head/fetch_siglip.py
python experiments/linear_head/train_head.py --siglip weights/siglip-so400m-patch14-384 --device cpu --out runs/head.json
```

The [training script](linear_head/train_head.py) keeps the SigLIP encoder frozen. It creates 512 training pairs from 256 synthetic images and 192 validation pairs from 96 separate synthetic images. Each image has two captions. One describes the image correctly, and the other gives the wrong color, shape, or both.

The linear head takes three features for each image–caption pair.

1. The cosine similarity between the image and the caption.
2. That similarity minus the mean similarity between the image and the background captions.
3. That similarity minus the highest similarity between the image and any background caption.

The output file contains the feature normalization parameters, linear weights, bias, and validation metrics. Choose a new file path for `--out`. The training script will not overwrite an existing matching head.

The synthetic validation set measures how well the head matches colors and shapes. To assess the physical consistency of generated videos, follow the [benchmark evaluation guide](../evaluation/README.md).
