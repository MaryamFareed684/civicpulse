import { OfficerPanel } from "../../components/OfficerPanel";

export default function OfficerPage() {
  return (
    <main className="mx-auto w-full max-w-2xl p-6">
      <h1 className="mb-1 text-2xl font-semibold">Officer panel</h1>
      <p className="mb-6 text-sm text-zinc-600 dark:text-zinc-400">
        Demo with one mock case. Every button calls the real API, which checks your role.
      </p>
      <OfficerPanel />
    </main>
  );
}
