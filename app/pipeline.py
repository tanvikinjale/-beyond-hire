"""Moving candidates through the hiring stages. Every move goes through here: by hand, from the inbox, or by the ranker."""
from .agents import interview_kit
from .database import add_event, run_after_commit


def move(s, candidate, stage, actor, note=""):
    """Change the stage and log it. A newly shortlisted candidate also gets an interview kit, in the background."""
    add_event(s, candidate.id, "stage", candidate.stage, stage, actor, note)
    candidate.stage = stage
    if stage == "Shortlisted":
        candidate_id = candidate.id
        run_after_commit(s, lambda: interview_kit.create_in_background(candidate_id))
