"""Score every meeting (fills the cache) and print the sanity check.

Run from the project folder:  python -m scripts.build_all
"""
import os

from dotenv import load_dotenv

from src.market import sign_agreement
from src.pipeline import build_timeline


def main():
    load_dotenv()
    timeline = build_timeline(os.getenv("MISTRAL_API_KEY", ""), allow_llm=True, refresh=True)
    print(timeline.to_string(index=False))

    result = sign_agreement(timeline["net_score"], timeline["move_bp"])
    print(f"\nScored meetings: {timeline['net_score'].notna().sum()} of {len(timeline)}")
    if result["total"]:
        print(f"Sign of net score matched sign of 2y move: {result['hits']} of {result['total']} "
              f"({result['rate']:.0%})")

    before = sign_agreement(timeline["net_score"], timeline["move_since_last_bp"])
    print(f"Sign of net score matched sign of 2y move since the previous meeting: "
          f"{before['hits']} of {before['total']} ({before['rate']:.0%})")

    moves = timeline["move_bp"].dropna()
    moves = moves[moves != 0]
    print(f"Baseline: 2y yield fell on {(moves < 0).mean():.0%} of statement days with a move")


if __name__ == "__main__":
    main()
