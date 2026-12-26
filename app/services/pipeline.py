"""Moving candidates through the hiring stages. Every move goes through here: by hand, from the inbox, or by the ranker."""
from ..agents import interview_kit, outreach, scheduler
from ..core.database import add_event, run_after_commit


def move(s, candidate, stage, actor, note=""):
    """Change the stage and log it. Some stages also start an agent, once the move is saved."""
    add_event(s, candidate.id, "stage", candidate.stage, stage, actor, note)
    candidate.stage = stage
    candidate_id = candidate.id
    if stage == "Shortlisted":  # questions for the interview, written in the background
        run_after_commit(s, lambda: interview_kit.create_in_background(candidate_id))
    if stage in ("Shortlisted", "Rejected"):  # a draft email, in HR's inbox
        kind = outreach.INVITE if stage == "Shortlisted" else outreach.REJECTION
        run_after_commit(s, lambda: outreach.draft_in_background(candidate_id, kind))
    if stage == "Interview":  # three possible times, in HR's inbox
        run_after_commit(s, lambda: scheduler.suggest_quietly(candidate_id))
