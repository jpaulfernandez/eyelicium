"""Cache and verify the pinned semantic model required by the live V5 review."""

from __future__ import annotations

import argparse
import os


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare the pinned semantic model used by the V5 report."
    )
    parser.add_argument(
        "--allow-download",
        action="store_true",
        help="Download the pinned model when it is not already cached.",
    )
    args = parser.parse_args()

    if args.allow_download:
        os.environ["THUMBNAIL_SIGNAL_ALLOW_MODEL_DOWNLOAD"] = "1"

    # Import after setting the download policy because the encoder captures it
    # when it is constructed.
    from thumbnail_signal.v4.semantics import FrozenClipEncoder

    encoder = FrozenClipEncoder()
    reason = encoder.reason
    status = {
        "available": reason is None,
        "model_id": encoder.model_id,
        "revision": encoder.model_revision,
        "reason": reason,
    }
    if not status["available"]:
        raise SystemExit(
            f"V5 semantic model is unavailable: {status['reason']} "
            "Run this command again with --allow-download."
        )
    print(
        "V5 semantic model is ready: "
        f"{status['model_id']} at revision {status['revision']}."
    )


if __name__ == "__main__":
    main()
