"""CLI trainer and evaluator for RailMind's isolated Gymnasium RL policy."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings
from app.learning.training import train_rl_policy


def main() -> None:
    settings = get_settings()
    artifact_file = Path(settings.model_dir) / f"linear-q-s{settings.default_seed}-ep40.json"
    meta = train_rl_policy(
        seed=settings.default_seed,
        episodes=40,
        eval_seed=1001,
        lr=0.05,
        eval_episodes=12,
        artifact_path=artifact_file,
    )
    print("Training & evaluation summary:", json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
