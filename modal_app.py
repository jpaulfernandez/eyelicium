"""Modal deployment for the Eyelicium FastAPI inference service.

Deploy from the repository root:

    python3 -m modal deploy modal_app.py
"""

from pathlib import Path

import modal

APP_NAME = "eyelicium-api"
SECRET_NAME = "eyelicium-api"
REMOTE_ROOT = Path("/root")
PROJECT_ROOT = Path(__file__).resolve().parent

# This is the production runtime contract documented in DEPLOY.md. Keep the
# research workspace and private collection outputs out of the serving image.
RUNTIME_DIRECTORIES = (
    "artifacts/detectors",
    "artifacts/models",
    "artifacts/v5",
)
RUNTIME_FILES = (
    "artifacts/attention/first-look-general-v1.json",
    "artifacts/data/training_set.json",
    "artifacts/diagnostics/channel-segments.json",
    "artifacts/diagnostics/structural-cache.npz",
    "artifacts/diagnostics/structural.json",
    "artifacts/reports/dataset-shape.json",
    "artifacts/reports/gate-results.json",
    "artifacts/v4/inference-bundle.json",
    "artifacts/v4/niche-rubric-reference.json",
    "artifacts/v4/ocr-reference.npz",
    "artifacts/v4/release.json",
    "artifacts/v4/semantic-reference.npz",
)


def _cache_semantic_model() -> None:
    """Download and verify the exact CLIP revision during the image build."""
    from thumbnail_signal.v4.semantics import FrozenClipEncoder

    encoder = FrozenClipEncoder()
    if encoder.reason is not None:
        raise RuntimeError(encoder.reason)


runtime_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgomp1")
    .uv_sync(extra_options="--no-dev")
    .add_local_dir(
        PROJECT_ROOT / "src" / "thumbnail_signal",
        remote_path=str(REMOTE_ROOT / "thumbnail_signal"),
        copy=True,
    )
    .add_local_dir(
        PROJECT_ROOT / "config",
        remote_path=str(REMOTE_ROOT / "config"),
        copy=True,
    )
    .env(
        {
            "HF_HOME": str(REMOTE_ROOT / ".cache" / "huggingface"),
            "THUMBNAIL_SIGNAL_ROOT": str(REMOTE_ROOT),
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "VECLIB_MAXIMUM_THREADS": "1",
        }
    )
    .run_function(
        _cache_semantic_model,
        env={"THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD": "1"},
        timeout=1800,
    )
    .env(
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD": "0",
        }
    )
)

for directory in RUNTIME_DIRECTORIES:
    runtime_image = runtime_image.add_local_dir(
        PROJECT_ROOT / directory,
        remote_path=str(REMOTE_ROOT / directory),
        copy=True,
    )

for file_path in RUNTIME_FILES:
    runtime_image = runtime_image.add_local_file(
        PROJECT_ROOT / file_path,
        remote_path=str(REMOTE_ROOT / file_path),
        copy=True,
    )

app = modal.App(APP_NAME)
api_secret = modal.Secret.from_name(SECRET_NAME)


@app.function(
    image=runtime_image,
    secrets=[api_secret],
    cpu=4,
    memory=8192,
    max_containers=1,
    scaledown_window=300,
    startup_timeout=300,
    timeout=300,
)
@modal.asgi_app()
def fastapi_app():
    """Expose the existing service without changing its HTTP contract."""
    from thumbnail_signal.service.main import app as web_app

    return web_app
