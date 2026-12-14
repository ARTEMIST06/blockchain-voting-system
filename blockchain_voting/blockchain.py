"""Core blockchain voting logic.

Educational demo only -- NOT suitable for real elections.

Design summary
--------------
* Every block contains a list of votes, the hash of the previous block,
  a timestamp and a nonce.
* A block's hash is SHA-256 over a canonical JSON encoding of its contents.
  Changing any vote after the fact changes the recomputed hash, which no
  longer matches the stored hash (and breaks the next block's link), so
  tampering is detectable by :meth:`Blockchain.validate_chain`.
* Blocks are "mined" with proof-of-work: the nonce is incremented until
  the hash starts with ``difficulty`` zero characters.  Difficulty is
  adjustable; higher difficulty = more work to (re)create a block.
* Voter IDs are never stored in plain text.  Only ``sha256(voter_id)``
  is recorded, and that hash is what one-vote-per-voter enforcement
  checks against both pending votes and already-mined blocks.

Honest scope: this is a single-node, in-memory demo.  There is no
peer-to-peer network, no consensus between independent nodes, no
identity verification of voters, and no ballot secrecy beyond hashing
the voter ID.  See README.md ("Limitations") for details.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any


class VotingError(Exception):
    """Base class for voting errors."""


class DuplicateVoteError(VotingError):
    """Raised when a voter ID tries to vote more than once."""


class InvalidCandidateError(VotingError):
    """Raised when a vote names a candidate who is not on the ballot."""


class EmptyBlockError(VotingError):
    """Raised when mining is requested with no pending votes."""


def hash_voter_id(voter_id: str) -> str:
    """Return the SHA-256 hex digest of a voter ID (never store the raw ID)."""
    if not voter_id or not str(voter_id).strip():
        raise VotingError("voter_id must be a non-empty string")
    return hashlib.sha256(str(voter_id).strip().encode("utf-8")).hexdigest()


@dataclass
class Block:
    index: int
    timestamp: float
    votes: list[dict[str, str]]  # [{"voter": <sha256 hex>, "candidate": str}]
    previous_hash: str
    nonce: int = 0
    hash: str = field(default="")

    def compute_hash(self) -> str:
        """Hash the block contents canonically (sorted keys, stable encoding)."""
        payload = {
            "index": self.index,
            "timestamp": self.timestamp,
            "votes": self.votes,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(encoded).hexdigest()

    def mine(self, difficulty: int) -> str:
        """Proof-of-work: find a nonce whose hash has `difficulty` leading zeros."""
        target = "0" * difficulty
        self.nonce = 0
        self.hash = self.compute_hash()
        while not self.hash.startswith(target):
            self.nonce += 1
            self.hash = self.compute_hash()
        return self.hash

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "votes": self.votes,
            "previous_hash": self.previous_hash,
            "nonce": self.nonce,
            "hash": self.hash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Block":
        return cls(
            index=data["index"],
            timestamp=data["timestamp"],
            votes=data["votes"],
            previous_hash=data["previous_hash"],
            nonce=data["nonce"],
            hash=data["hash"],
        )


class Blockchain:
    """A hash-chained, proof-of-work chain of vote blocks."""

    def __init__(self, candidates: list[str], difficulty: int = 2):
        if not candidates:
            raise ValueError("at least one candidate is required")
        if difficulty < 0:
            raise ValueError("difficulty must be >= 0")
        self.candidates = list(candidates)
        self.difficulty = difficulty
        self.pending_votes: list[dict[str, str]] = []
        self.chain: list[Block] = [self._create_genesis_block()]

    # -- chain construction -------------------------------------------------
    def _create_genesis_block(self) -> Block:
        genesis = Block(
            index=0,
            timestamp=time.time(),
            votes=[],
            previous_hash="0" * 64,
        )
        genesis.mine(self.difficulty)
        return genesis

    @property
    def latest_block(self) -> Block:
        return self.chain[-1]

    # -- voting -------------------------------------------------------------
    def _voter_hashes_seen(self) -> set[str]:
        seen = {v["voter"] for v in self.pending_votes}
        for block in self.chain:
            seen.update(v["voter"] for v in block.votes)
        return seen

    def cast_vote(self, voter_id: str, candidate: str) -> dict[str, str]:
        """Queue a vote. Rejects unknown candidates and repeat voters."""
        if candidate not in self.candidates:
            raise InvalidCandidateError(
                f"unknown candidate {candidate!r}; choices: {self.candidates}"
            )
        voter_hash = hash_voter_id(voter_id)
        if voter_hash in self._voter_hashes_seen():
            raise DuplicateVoteError("this voter has already cast a vote")
        vote = {"voter": voter_hash, "candidate": candidate}
        self.pending_votes.append(vote)
        return vote

    def mine_pending_votes(self) -> Block:
        """Mine all pending votes into a new block appended to the chain."""
        if not self.pending_votes:
            raise EmptyBlockError("no pending votes to mine")
        block = Block(
            index=len(self.chain),
            timestamp=time.time(),
            votes=list(self.pending_votes),
            previous_hash=self.latest_block.hash,
        )
        block.mine(self.difficulty)
        self.chain.append(block)
        self.pending_votes = []
        return block

    # -- results & validation ----------------------------------------------
    def tally(self) -> dict[str, int]:
        """Count mined votes per candidate (pending votes are not counted)."""
        results = {c: 0 for c in self.candidates}
        for block in self.chain:
            for vote in block.votes:
                if vote["candidate"] in results:
                    results[vote["candidate"]] += 1
        return results

    def validate_chain(self) -> tuple[bool, str]:
        """Verify hash linkage, stored hashes, proof-of-work and vote rules.

        Returns ``(True, "chain is valid")`` or ``(False, <reason>)``.
        """
        target = "0" * self.difficulty
        seen_voters: set[str] = set()
        for i, block in enumerate(self.chain):
            if block.index != i:
                return False, f"block {i}: index mismatch (stored {block.index})"
            if i == 0:
                if block.previous_hash != "0" * 64:
                    return False, "genesis block: previous_hash must be all zeros"
            elif block.previous_hash != self.chain[i - 1].hash:
                return False, f"block {i}: previous_hash does not match block {i-1}"
            if block.compute_hash() != block.hash:
                return False, f"block {i}: stored hash does not match contents (tampered?)"
            if not block.hash.startswith(target):
                return False, f"block {i}: hash does not satisfy difficulty {self.difficulty}"
            for vote in block.votes:
                if vote["candidate"] not in self.candidates:
                    return False, f"block {i}: vote for unknown candidate {vote['candidate']!r}"
                if vote["voter"] in seen_voters:
                    return False, f"block {i}: duplicate vote from same voter"
                seen_voters.add(vote["voter"])
        return True, "chain is valid"

    # -- serialisation ------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "candidates": self.candidates,
            "difficulty": self.difficulty,
            "chain": [b.to_dict() for b in self.chain],
            "pending_votes": self.pending_votes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Blockchain":
        obj = cls.__new__(cls)
        obj.candidates = list(data["candidates"])
        obj.difficulty = data["difficulty"]
        obj.chain = [Block.from_dict(b) for b in data["chain"]]
        obj.pending_votes = list(data.get("pending_votes", []))
        return obj
