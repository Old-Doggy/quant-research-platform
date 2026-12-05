from __future__ import annotations

import argparse
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from portfolio_app.data_catalog import (
    build_dataset_manifest,
    build_quality_summary,
    generate_seeded_baseline,
    write_dataset_manifest,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the deterministic local quant-workbench baseline.")
    parser.add_argument("--output", type=Path, default=Path("data/demo_baseline.csv"))
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--sessions", type=int, default=520)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    frame = generate_seeded_baseline(sessions=args.sessions, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(args.output, index=False)
    manifest_path = args.manifest or args.output.with_suffix(".manifest.json")
    manifest = build_dataset_manifest(
        frame,
        dataset_id="seeded.demo.baseline.v1",
        display_name="Seeded multi-symbol research baseline",
        source_kind="seeded_demo",
        license_note="Generated locally for demonstration; not market data.",
        price_mode="raw",
    )
    write_dataset_manifest(manifest_path, manifest, build_quality_summary(frame))
    print(f"Wrote {len(frame):,} rows to {args.output}")
    print(f"Wrote manifest to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
