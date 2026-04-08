import { useState, useRef } from "react";
import { uploadFiles, type UploadResult } from "../api/client";

export default function Upload() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [results, setResults] = useState<UploadResult[]>([]);
  const [error, setError] = useState<string | null>(null);

  const handleUpload = async (files: FileList | File[]) => {
    if (!files.length) return;
    setUploading(true);
    setError(null);
    setResults([]);
    try {
      const res = await uploadFiles(files);
      setResults(res);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files.length) handleUpload(e.dataTransfer.files);
  };

  return (
    <div className="space-y-6 max-w-2xl mx-auto">
      <h1 className="text-xl font-semibold">Upload Statements</h1>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => fileRef.current?.click()}
        className={`border-2 border-dashed rounded-lg p-12 text-center cursor-pointer transition-colors ${
          dragging ? "border-indigo-500 bg-indigo-50" : "border-gray-300 hover:border-gray-400"
        }`}
      >
        <p className="text-gray-600">
          {uploading ? "Uploading…" : "Drag & drop statement files here, or click to browse"}
        </p>
        <p className="text-xs text-gray-400 mt-2">
          Supports CSV, OFX, QFX from Chase, Discover, Apple Card, Capital One, Citi, 1st MidAmerica CU
        </p>
        <input
          ref={fileRef}
          type="file"
          multiple
          accept=".csv,.ofx,.qfx"
          className="hidden"
          onChange={(e) => e.target.files && handleUpload(e.target.files)}
        />
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {results.length > 0 && (
        <div className="space-y-3">
          {results.map((r, i) => (
            <div key={i} className="bg-green-50 border border-green-200 rounded-lg p-4 text-sm">
              <p className="font-medium text-green-800">{r.account}</p>
              <p className="text-green-700">
                {r.imported} transaction{r.imported !== 1 ? "s" : ""} imported
                {r.skipped_duplicates > 0 && <>, {r.skipped_duplicates} duplicate{r.skipped_duplicates !== 1 ? "s" : ""} skipped</>}
                {" "}— {r.month}/{r.year}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
