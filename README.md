# Blockchain Voting System

A small, working **educational demo** of how a blockchain can record votes:
hash-chained blocks, proof-of-work mining with adjustable difficulty,
one-vote-per-voter enforcement, a results tally, and tamper detection —
exposed through both a Flask REST API and a scripted CLI demo.

> ⚠️ **Not for real elections.** This is a single-node teaching project.
> It has no voter identity verification, no peer-to-peer consensus, and no
> real ballot secrecy. See [Limitations](#limitations) — they are stated
> honestly and in detail.

## Features

- **Hash-chained blocks** — each block stores the SHA-256 hash of the
  previous block, so altering history breaks the chain.
- **Proof-of-work mining** — a block is only accepted once its hash starts
  with `difficulty` zero characters; difficulty is configurable.
- **One vote per voter ID** — enforced against both pending votes and
  already-mined blocks; repeat votes are rejected (`409` over HTTP).
- **Voter IDs hashed at rest** — only `sha256(voter_id)` is recorded,
  never the raw ID.
- **Candidate validation** — votes for anyone not on the ballot are rejected.
- **Tally + validation** — count mined votes; verify the whole chain
  (linkage, stored hashes, proof-of-work, duplicate voters, candidates).
- **Flask API + CLI demo** — same core logic behind both interfaces.
- **Serialisation** — the chain round-trips to/from plain JSON-compatible dicts.

## Architecture

```
┌────────────┐   POST /vote    ┌──────────────────┐
│  Client /  │ ───────────────▶│  Flask API       │
│  CLI demo  │   POST /mine    │  (app.py)        │
└────────────┘   GET /results  └────────┬─────────┘
               GET /validate            │ calls
                               ┌────────▼─────────┐
                               │  Blockchain      │
                               │  (blockchain.py) │
                               │  · pending votes │
                               │  · chain[Block]  │
                               │  · tally/validate│
                               └──────────────────┘
```

The core (`blockchain_voting/blockchain.py`) has **zero third-party
dependencies** — only `hashlib`, `json`, `time`, `dataclasses` from the
standard library. Flask is only a thin HTTP layer on top, so the voting
logic can be tested (and explained) without any web framework.

### Project structure

```
blockchain-voting-system/
├── blockchain_voting/
│   ├── __init__.py      # public exports
│   ├── blockchain.py    # Block, Blockchain, errors (core logic)
│   └── app.py           # Flask API (create_app factory)
├── cli.py               # scripted end-to-end demo incl. tamper detection
├── tests/
│   ├── test_blockchain.py
│   └── test_api.py
├── requirements.txt     # Flask (runtime)
├── requirements-dev.txt # + pytest
└── README.md
```

## How it works

### 1. Blocks and hashing

A `Block` contains `index`, `timestamp`, `votes`, `previous_hash`,
`nonce`, and `hash`. The hash is SHA-256 over a **canonical JSON**
encoding (sorted keys, fixed separators) of everything except the hash
itself. Canonical encoding matters: the same contents must always produce
byte-identical input, or verification would be unreliable.

### 2. Proof-of-work mining

`Block.mine(difficulty)` increments `nonce` from 0 until
`hash.startswith("0" * difficulty)`. Each extra difficulty digit makes
mining ~16× harder on average (one hex digit). Difficulty 2–3 mines in
well under a second here; it exists to demonstrate the concept — making
history expensive to rewrite — not to secure a real network.

### 3. Casting and recording votes

`cast_vote(voter_id, candidate)`:

1. rejects candidates not on the ballot (`InvalidCandidateError`),
2. hashes the voter ID with SHA-256,
3. rejects the vote if that hash already appears in pending votes or any
   mined block (`DuplicateVoteError`) — this is the one-vote rule,
4. otherwise queues the vote as *pending*.

Pending votes are **not** counted. `mine_pending_votes()` bundles them
into a new block linked to the latest block's hash, mines it, appends it,
and clears the pending pool. Only then does `tally()` count them.

### 4. Validation and tamper detection

`validate_chain()` walks the chain and checks, per block: index sequence,
genesis `previous_hash` is all zeros, each `previous_hash` equals the
previous block's hash, the stored hash equals the recomputed hash of the
contents, the hash satisfies the difficulty, every candidate is valid,
and no voter hash appears twice. It returns `(False, reason)` at the
first failure.

So if someone edits a recorded vote, the recomputed hash no longer
matches the stored hash → detected. Even if they re-mine that block, its
hash changes, so the *next* block's `previous_hash` no longer matches →
still detected (both cases are covered by tests). Rewriting history
undetectably would require re-mining every subsequent block — trivial on
one demo node, which is exactly why real blockchains need many
independent nodes agreeing (consensus), something this demo does not have.

### 5. The genesis block

Block 0 is created at startup with no votes and `previous_hash = "0"*64`,
then mined like any other block. Every later block chains onto it.

## Setup and run

Requires Python 3.10+.

```bash
git clone https://github.com/ARTEMIST06/blockchain-voting-system.git
cd blockchain-voting-system
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### CLI demo (no server needed)

```bash
python cli.py demo                 # add --difficulty 4 to feel the mining cost
```

This casts votes, mines two blocks, shows a double vote being rejected,
prints the tally, then tampers with a recorded vote and shows validation
catching it.

### Flask API

```bash
python -m blockchain_voting.app    # http://127.0.0.1:5000
```

```bash
curl localhost:5000/candidates
curl -X POST localhost:5000/vote -H 'Content-Type: application/json' \
     -d '{"voter_id": "voter-001", "candidate": "Alice"}'     # 201
curl -X POST localhost:5000/vote -H 'Content-Type: application/json' \
     -d '{"voter_id": "voter-001", "candidate": "Bob"}'       # 409 double vote
curl -X POST localhost:5000/mine
curl localhost:5000/results        # {"results": {"Alice": 1, ...}, ...}
curl localhost:5000/validate       # {"valid": true, "reason": "chain is valid"}
curl localhost:5000/chain          # full chain as JSON
```

| Endpoint | Method | Description |
|---|---|---|
| `/health` | GET | Liveness check |
| `/candidates` | GET | Ballot candidates |
| `/vote` | POST | Queue a vote (`voter_id`, `candidate`); 400 invalid, 409 duplicate |
| `/mine` | POST | Mine pending votes into a block; 400 if none pending |
| `/results` | GET | Tally of mined votes + pending count |
| `/chain` | GET | Full chain JSON |
| `/validate` | GET | Chain validation result with reason |

### Tests

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

Tests cover: genesis block, mining difficulty, cast→mine→tally,
double-vote rejection (pending and after mining), invalid candidates,
empty-block mining, voter-ID hashing, **tampered-vote detection**,
tampered `previous_hash`, re-mined tamper breaking the next link,
serialisation round-trip, and the full HTTP flow including 400/409 cases.

## Limitations

Stated plainly, because they matter for any voting system:

- **No identity verification.** Anyone can invent a voter ID; the system
  only guarantees one vote *per ID string*, not per real person. Real
  elections need a verified voter roll — the hardest part, entirely out
  of scope here.
- **No ballot secrecy.** Votes are stored in plain text next to a hashed
  voter ID. Hashing an ID is pseudonymity, not anonymity: if IDs are
  guessable (e.g. sequential), hashes can be reversed by brute force, and
  timing/order can leak information. Real systems need cryptographic
  ballot secrecy (e.g. homomorphic encryption / mixnets / zero-knowledge
  proofs).
- **Single node, no consensus.** One process holds the chain in memory.
  Whoever controls that process can rewrite and re-mine the whole chain;
  proof-of-work only helps when many independent parties hold copies and
  agree on the longest/heaviest chain.
- **In-memory only.** Restarting the server resets the election. The
  `to_dict`/`from_dict` serialisation exists, but there is no database,
  replication, or crash recovery.
- **No signatures.** Votes are not cryptographically signed by voters, so
  the operator could forge votes for unused IDs. Signed votes (each voter
  signs with a private key) would be the natural next step.
- **Not audited, not production software.** Educational demo only.

## Possible extensions

- ECDSA/Ed25519 signed votes with per-voter key pairs.
- Persist the chain to disk / a database; load and re-validate on startup.
- Multiple nodes gossiping blocks with a longest-chain rule.
- Commit–reveal voting so choices stay hidden until polls close.

## License

MIT — see `LICENSE` if present; otherwise treat as MIT for learning use.
