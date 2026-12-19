import Link from "next/link";

export default function Header() {
  return (
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-3xl items-center justify-between px-4 py-4">
        <Link href="/" className="text-xl font-bold text-blue-700">
          CivicPulse
        </Link>
        <nav className="text-sm text-slate-600">
          <Link href="/report" className="hover:text-blue-700">
            Report a problem
          </Link>
        </nav>
      </div>
    </header>
  );
}