"""The Excel file with an opening's candidates."""
import io


def workbook(cands):
    """The contents of the file. cands: candidates as the API returns them, best first."""
    from openpyxl import Workbook  # only loaded when it's needed: it's large
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    cols = ["Rank", "Name", "Email", "Phone", "Branch", "CGPA", "Stage", "Final Score", "AI Fit", "Skills",
            "Projects/Exp", "Education", "Semantic", "Matched Skills", "Missing Skills", "Summary", "Strengths",
            "Concerns", "Resume Link", "Source File", "Scored By", "Status", "Notes"]

    def row(c):
        return [c["rank"], c["name"], c["email"], c["phone"], c["branch"], c["cgpa"], c["stage"], c["final_score"],
                c["llm_score"], c["skills_score"], c["projects_score"], c["education_score"], c["semantic_score"],
                ", ".join(c["matched_skills"]), ", ".join(c["missing_skills"]), c["summary"], c["strengths"],
                c["concerns"], c["resume_link"], c["source_file"], c["scored_by"], c["status"], c["notes"]]

    def sheet(ws, rows):
        ws.append(cols)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1E2A5A")
        for c in rows:
            ws.append(row(c))
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    ws = wb.active
    ws.title = "Ranked"
    sheet(ws, [c for c in cands if c["final_score"] is not None])
    sheet(wb.create_sheet("All Candidates"), cands)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
