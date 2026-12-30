"""Download the Google SigLIP files used by StageDraft."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "siglip-so400m-patch14-384"
REVISION = "9fdffc58afc957d1a03a25b10dba0329ab15c2a3"
FILES = [
    "config.json", "model.safetensors", "preprocessor_config.json",
    "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json",
]


if __name__ == "__main__":
    from huggingface_hub import snapshot_download

    dest = ROOT / "weights" / NAME
    snapshot_download(repo_id="google/" + NAME, revision=REVISION,
                      local_dir=str(dest), allow_patterns=FILES)
    print(dest.relative_to(ROOT))
