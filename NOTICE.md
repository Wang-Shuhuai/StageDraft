# Sources and scope

The code repository includes planning instructions, a sketch renderer, a video generation client and evaluation tools.

## SigLIP

The online pipeline uses [google/siglip-so400m-patch14-384](https://huggingface.co/google/siglip-so400m-patch14-384) with a linear head trained on synthetic drawing and caption pairs. The head is included. The encoder weights are external.

## Benchmarks

- [VBench 2.0](https://github.com/Vchitect/VBench/tree/fd18b3d055cb0fc6f066ca90fe2c3c8cbb698490/VBench-2.0) supplies Mechanics, Thermotics and Material. The [bundled code](evaluation/VBench-2.0/vbench2/) contains the three unmodified judge modules and their Python support files under the [upstream Apache 2.0 license](evaluation/VBench-2.0/LICENSE). The downloader selects these dimensions from the upstream JSON and preserves all 157 prompts and their auxiliary questions. StageDraft supplies one generated video per prompt to these modules.
- [PhyGenBench](https://github.com/PhyGenBench/PhyGenBench/tree/6afd52f9060bb232cfab1668459010f13bb3de0d) supplies the prompts and evaluation protocol for Force, Heat, Light and Materials.

The [download instructions](README.md#2-download-the-benchmark-prompts) link to both source files. Benchmark data is downloaded separately.

Generation uses [MiniMax-H3](https://huggingface.co/MiniMaxAI/MiniMax-H3). See [Video-Coder](https://github.com/CYWang735/Video-Coder) for the related server setup. The [model inventory](weights/README.md) documents the local files for generation. Large checkpoints and the PhyGenBench evaluator are external.

See the [evaluation guide](evaluation/README.md) for the scoring rules and file formats.

Third-party materials retain their own terms. Check those terms before redistribution. This notice does not set a license for StageDraft.
