import { useLocation } from "react-router";

import { Card } from "../components/ui.jsx";

/** Temporary (Phase 0e): stands in for pages that still live in the old static/ frontend. */
export default function NotMovedYet({ name }) {
  const { pathname, search } = useLocation();
  return (
    <Card className="mt-[18px] px-5 py-14 text-center text-ink-3">
      <title>{`${name} · Beyond Hire`}</title>
      <h1 className="mb-1.5 text-base font-semibold text-ink">{name} hasn't moved to React yet</h1>
      <p>You can still use the <a href={`http://localhost:8000${pathname}${search}`} className="text-link hover:underline">current version of this page</a>.</p>
    </Card>
  );
}
