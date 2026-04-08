import { exportToSheets } from "../api/client";
import { useState } from "react";

interface Props {
  month: number;
  year: number;
}

export default function ExportButton({ month, year }: Props) {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleExport = async () => {
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await exportToSheets(month, year);
      setResult(res.spreadsheet_url);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <button
        onClick={handleExport}
        disabled={loading}
        className="bg-green-600 text-white text-sm px-4 py-2 rounded hover:bg-green-700 disabled:opacity-50"
      >
        {loading ? "Exporting…" : "Export to Google Sheets"}
      </button>
      {result && (
        <p className="text-sm text-green-700 mt-1">
          Exported!{" "}
          <a href={result} target="_blank" rel="noreferrer" className="underline">
            Open Sheet
          </a>
        </p>
      )}
      {error && <p className="text-sm text-red-600 mt-1">{error}</p>}
    </div>
  );
}
