import { Link } from "react-router";

import { Card } from "../components/ui.jsx";

export default function NotFound() {
  return (
    <Card className="mt-[18px] px-5 py-14 text-center text-ink-3">
      <title>Page not found · Beyond Hire</title>
      <h1 className="mb-1.5 text-base font-semibold text-ink">Page not found</h1>
      <Link to="/" className="text-link hover:underline">Go to all openings</Link>
    </Card>
  );
}
