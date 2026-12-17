/** Where to open someone's resume, or null. Links come from uploaded sheets, so only real web addresses are allowed. */
export function resumeUrl(candidate) {
  if (candidate.has_resume) return `/api/candidates/${candidate.id}/resume`;
  return /^https?:\/\//i.test(candidate.resume_link ?? "") ? candidate.resume_link : null;
}
