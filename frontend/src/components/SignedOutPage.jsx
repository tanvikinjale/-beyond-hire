import { Card, Logo } from "./ui.jsx";

/** The card in the middle of the pages you can see without signing in. */
export default function SignedOutPage({ tab, title, text, children }) {
  return (
    <main className="grid min-h-screen place-items-center p-6">
      <title>{`${tab} · Beyond Hire`}</title>
      <Card className="w-[min(420px,100%)] px-8 pb-7 pt-[34px]">
        <div className="text-center"><Logo className="text-[26px]" /></div>
        <h1 className="mb-1 mt-[18px] text-center text-[22px] font-semibold tracking-[-.035em]">{title}</h1>
        <p className="mb-[26px] text-center text-ink-3">{text}</p>
        {children}
      </Card>
    </main>
  );
}
