"""Flask API for the blockchain voting demo.

Endpoints
---------
GET  /health     -> {"status": "ok"}
GET  /candidates -> {"candidates": [...]}
POST /vote       {"voter_id": "...", "candidate": "..."} -> 201 queued vote
                 400 unknown candidate / bad body, 409 duplicate vote
POST /mine       -> mine pending votes into a block (400 if none pending)
GET  /results    -> {"results": {candidate: count}, "pending_votes": n}
GET  /chain      -> full chain as JSON
GET  /validate   -> {"valid": bool, "reason": str}
"""

from __future__ import annotations

from flask import Flask, jsonify, request

from .blockchain import (
    Blockchain,
    DuplicateVoteError,
    EmptyBlockError,
    InvalidCandidateError,
    VotingError,
)

DEFAULT_CANDIDATES = ["Alice", "Bob", "Carol"]


def create_app(candidates=None, difficulty: int = 2) -> Flask:
    app = Flask(__name__)
    chain = Blockchain(candidates or DEFAULT_CANDIDATES, difficulty=difficulty)
    app.config["BLOCKCHAIN"] = chain

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/candidates")
    def candidates_route():
        return jsonify(candidates=chain.candidates)

    @app.post("/vote")
    def vote():
        body = request.get_json(silent=True) or {}
        voter_id = body.get("voter_id")
        candidate = body.get("candidate")
        if not voter_id or not candidate:
            return jsonify(error="voter_id and candidate are required"), 400
        try:
            queued = chain.cast_vote(str(voter_id), str(candidate))
        except DuplicateVoteError as exc:
            return jsonify(error=str(exc)), 409
        except (InvalidCandidateError, VotingError) as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(message="vote queued; mine a block to record it", vote=queued), 201

    @app.post("/mine")
    def mine():
        try:
            block = chain.mine_pending_votes()
        except EmptyBlockError as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(message="block mined", block=block.to_dict())

    @app.get("/results")
    def results():
        return jsonify(results=chain.tally(), pending_votes=len(chain.pending_votes))

    @app.get("/chain")
    def chain_route():
        return jsonify(chain.to_dict())

    @app.get("/validate")
    def validate():
        valid, reason = chain.validate_chain()
        return jsonify(valid=valid, reason=reason)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
