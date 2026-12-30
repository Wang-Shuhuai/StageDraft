"""Shared prompt structure and stage-caption validation."""

ORDER = ("initial", "process", "terminal")
SUFFIX = (
    "Film a continuous live-action shot with natural surface textures, highlights and contact shadows. "
    "Follow the positions and timing in <Video 1>. Recreate the scene with real objects and materials. "
    "Hold the whole interaction in frame."
)


def check_metadata(meta):
    for s in [meta["original"], *(meta["stages"][k] for k in ORDER)]:
        if not isinstance(s, str) or not s.strip() or any(v in s for v in ("\n", "\r", "<Video 1>")):
            raise ValueError("Expected nonempty single-line English text without a video marker")
