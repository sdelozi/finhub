import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getCategoryRules, deleteCategoryRule, type CategoryRule } from "../api/client";

export default function Settings() {
  const queryClient = useQueryClient();

  const { data: rules, isLoading } = useQuery({
    queryKey: ["category-rules"],
    queryFn: getCategoryRules,
  });

  const handleDelete = async (id: number) => {
    await deleteCategoryRule(id);
    queryClient.invalidateQueries({ queryKey: ["category-rules"] });
  };

  return (
    <div className="space-y-8 max-w-3xl">
      <h1 className="text-xl font-semibold">Settings</h1>

      {/* Google Sheets setup info */}
      <section className="bg-white rounded-lg shadow p-4 space-y-2">
        <h2 className="font-medium text-gray-800">Google Sheets Export</h2>
        <ol className="list-decimal list-inside text-sm text-gray-600 space-y-1">
          <li>Go to <span className="font-mono text-xs">console.cloud.google.com</span></li>
          <li>Enable the Google Sheets API</li>
          <li>Create OAuth 2.0 credentials (Desktop app)</li>
          <li>Download <span className="font-mono text-xs">credentials.json</span> and place it in <span className="font-mono text-xs">backend/</span></li>
          <li>On first export, a browser window will open for authorization</li>
        </ol>
      </section>

      {/* Custom category rules */}
      <section className="bg-white rounded-lg shadow p-4">
        <h2 className="font-medium text-gray-800 mb-3">Custom Category Rules</h2>
        <p className="text-xs text-gray-500 mb-3">
          When you change a transaction's category, a rule is saved so future imports auto-categorize that merchant the same way.
        </p>

        {isLoading && <p className="text-sm text-gray-400">Loading…</p>}

        {rules && rules.length === 0 && (
          <p className="text-sm text-gray-400">No custom rules yet.</p>
        )}

        {rules && rules.length > 0 && (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-500">
                <th className="pb-2">Merchant Pattern</th>
                <th className="pb-2">Category</th>
                <th className="pb-2">Created</th>
                <th className="pb-2"></th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {rules.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 font-mono text-xs">{r.merchant_pattern}</td>
                  <td className="py-2">{r.category}</td>
                  <td className="py-2 text-gray-400">{new Date(r.created_at).toLocaleDateString()}</td>
                  <td className="py-2">
                    <button
                      onClick={() => handleDelete(r.id)}
                      className="text-red-500 hover:text-red-700 text-xs"
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
