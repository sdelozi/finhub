import { exportToCsv } from "../api/client";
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
      const blob = await exportToCsv(month, year);
      const filename = `finhub_${year}-${String(month).padStart(2, "0")}.csv`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setResult(filename);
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
        {loading ? "Exporting\u2026" : "Export to CSV"}
      </button>
      {result && (
        <p className="text-sm text-green-700 mt-1">
          Saved as {result}
        </p>
      )}
      {error && <p className="text-sm text-red-600 mt-1">{error}</p>}
    </div>
  );
}
