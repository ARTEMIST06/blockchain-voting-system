import copy

import pytest

from blockchain_voting import (
    Blockchain,
    DuplicateVoteError,
    EmptyBlockError,
    InvalidCandidateError,
)


@pytest.fixture
def chain():
    # Difficulty 1 keeps tests fast while still exercising proof-of-work.
    return Blockchain(["Alice", "Bob"], difficulty=1)


def test_genesis_block(chain):
    genesis = chain.chain[0]
    assert genesis.index == 0
    assert genesis.previous_hash == "0" * 64
    assert genesis.votes == []
    assert chain.validate_chain() == (True, "chain is valid")


def test_mining_satisfies_difficulty():
    chain = Blockchain(["Alice"], difficulty=3)
    chain.cast_vote("v1", "Alice")
    block = chain.mine_pending_votes()
    assert block.hash.startswith("000")
    assert block.previous_hash == chain.chain[0].hash


def test_cast_mine_and_tally(chain):
    chain.cast_vote("v1", "Alice")
    chain.cast_vote("v2", "Bob")
    chain.cast_vote("v3", "Alice")
    # Pending votes are not counted until mined.
    assert chain.tally() == {"Alice": 0, "Bob": 0}
    chain.mine_pending_votes()
    assert chain.tally() == {"Alice": 2, "Bob": 1}
    assert chain.validate_chain()[0] is True


def test_double_vote_rejected_while_pending(chain):
    chain.cast_vote("v1", "Alice")
    with pytest.raises(DuplicateVoteError):
        chain.cast_vote("v1", "Bob")


def test_double_vote_rejected_after_mining(chain):
    chain.cast_vote("v1", "Alice")
    chain.mine_pending_votes()
    with pytest.raises(DuplicateVoteError):
        chain.cast_vote("v1", "Alice")


def test_invalid_candidate_rejected(chain):
    with pytest.raises(InvalidCandidateError):
        chain.cast_vote("v1", "Nobody")


def test_mining_empty_block_rejected(chain):
    with pytest.raises(EmptyBlockError):
        chain.mine_pending_votes()


def test_voter_id_not_stored_in_plain_text(chain):
    vote = chain.cast_vote("secret-voter-id", "Alice")
    assert vote["voter"] != "secret-voter-id"
    assert len(vote["voter"]) == 64  # sha256 hex


def test_tampered_vote_is_detected(chain):
    chain.cast_vote("v1", "Alice")
    chain.cast_vote("v2", "Bob")
    chain.mine_pending_votes()
    assert chain.validate_chain()[0] is True
    # Attacker rewrites a recorded vote without re-mining.
    chain.chain[1].votes[0]["candidate"] = "Bob"
    valid, reason = chain.validate_chain()
    assert valid is False
    assert "tampered" in reason


def test_tampered_previous_hash_is_detected(chain):
    chain.cast_vote("v1", "Alice")
    chain.mine_pending_votes()
    chain.chain[1].previous_hash = "f" * 64
    valid, _ = chain.validate_chain()
    assert valid is False


def test_remined_tamper_breaks_next_link(chain):
    chain.cast_vote("v1", "Alice")
    chain.mine_pending_votes()
    chain.cast_vote("v2", "Bob")
    chain.mine_pending_votes()
    # Even if the attacker re-mines the altered block, the following
    # block still points at the old hash, so the chain fails validation.
    chain.chain[1].votes[0]["candidate"] = "Bob"
    chain.chain[1].mine(chain.difficulty)
    valid, reason = chain.validate_chain()
    assert valid is False
    assert "previous_hash" in reason


def test_serialisation_round_trip(chain):
    chain.cast_vote("v1", "Alice")
    chain.mine_pending_votes()
    restored = Blockchain.from_dict(copy.deepcopy(chain.to_dict()))
    assert restored.tally() == chain.tally()
    assert restored.validate_chain()[0] is True
    with pytest.raises(DuplicateVoteError):
        restored.cast_vote("v1", "Bob")
