import type { Metadata } from "next";
import ReportForm from "../../components/ReportForm";

export const metadata: Metadata = {
  title: "Report a problem | CivicPulse",
};

export default function ReportPage() {
  return (
    <div>
      <h1 className="text-2xl font-bold">Report a problem</h1>
      <p className="mt-1 mb-6 text-sm text-slate-600">
        Add a photo, write a description, or record a voice note, and share the
        location of the problem. You can write in English, Urdu, Roman Urdu or
        Pashto.
      </p>
      <ReportForm />
    </div>
  );
}