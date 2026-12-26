// The hiring pipeline, in order, with the colour used for each stage. Same names as STAGES in app/core/models.py.
export const STAGE_COLORS = {
  New: "#64748b",
  Shortlisted: "#436ee5",
  Interview: "#8b5cf6",
  Offer: "#f59e0b",
  Hired: "#2dd4bf",
  Rejected: "#f43f5e",
};
export const STAGES = Object.keys(STAGE_COLORS);

// The normal path. Rejected can happen at any point, so it isn't a step.
export const FLOW = STAGES.filter((stage) => stage !== "Rejected");
