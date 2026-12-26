"""Put a made-up suggestion in the approval inbox, to try it out.

    python -m scripts.add_test_action        uses the newest candidate who still has a next stage
    python -m scripts.add_test_action 12     uses candidate 12

It only adds a suggestion. The candidate doesn't move unless you approve it.
"""
import argparse

from sqlalchemy import select

from app.agents import proposals
from app.core.database import check_ready, session_scope
from app.core.models import Candidate

NEXT = {"New": "Shortlisted", "Shortlisted": "Interview", "Interview": "Offer", "Offer": "Hired"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candidate_id", nargs="?", type=int)
    wanted = ap.parse_args().candidate_id
    check_ready()
    with session_scope() as s:
        find = select(Candidate).where(Candidate.stage.in_(NEXT)).order_by(Candidate.id.desc()).limit(1)
        c = s.scalar(find.where(Candidate.id == wanted) if wanted else find)
        if not c:
            raise SystemExit("No candidate found with a next stage to move to")
        a = proposals.propose(s, agent="Test agent", action_type="change_stage", candidate=c,
                            payload={"stage": NEXT[c.stage]}, reason="This is a test suggestion.")
        print(f"Suggestion {a.id} added: move {c.name} from {c.stage} to {NEXT[c.stage]}")


if __name__ == "__main__":
    main()
