"""Command-line demo: cast votes, mine blocks, tally, tamper, detect.

Usage:  python cli.py demo
"""

import argparse
import json

from blockchain_voting import Blockchain, DuplicateVoteError


def run_demo(difficulty: int = 3) -> None:
    chain = Blockchain(["Alice", "Bob", "Carol"], difficulty=difficulty)
    print(f"Genesis block mined: {chain.latest_block.hash}")

    for voter, candidate in [
        ("voter-001", "Alice"),
        ("voter-002", "Bob"),
        ("voter-003", "Alice"),
    ]:
        chain.cast_vote(voter, candidate)
    block = chain.mine_pending_votes()
    print(f"Block {block.index} mined (nonce={block.nonce}): {block.hash}")

    try:
        chain.cast_vote("voter-001", "Bob")
    except DuplicateVoteError as exc:
        print(f"Double vote correctly rejected: {exc}")

    chain.cast_vote("voter-004", "Carol")
    chain.cast_vote("voter-005", "Alice")
    block = chain.mine_pending_votes()
    print(f"Block {block.index} mined (nonce={block.nonce}): {block.hash}")

    print("Results:", json.dumps(chain.tally()))
    valid, reason = chain.validate_chain()
    print(f"Validation before tampering: valid={valid} ({reason})")

    # Simulate an attacker quietly rewriting a recorded vote.
    chain.chain[1].votes[0]["candidate"] = "Bob"
    valid, reason = chain.validate_chain()
    print(f"Validation after tampering:  valid={valid} ({reason})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Blockchain voting demo")
    parser.add_argument("command", choices=["demo"], help="run the scripted demo")
    parser.add_argument("--difficulty", type=int, default=3)
    args = parser.parse_args()
    run_demo(difficulty=args.difficulty)
