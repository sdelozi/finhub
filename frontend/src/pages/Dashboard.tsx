import { useState, useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import { getSummary, getTrend } from "../api/client";
import MonthSelector from "../components/MonthSelector";
import BalanceSummary from "../components/BalanceSummary";
import TrendChart from "../components/TrendChart";
import ExportButton from "../components/ExportButton";

const BIG_BOX = ["Walmart", "Target", "Amazon", "Sam's Club"];

function fmt(val: number): string {
  return val.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export default function Dashboard() {
  const now = new Date();
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [year, setYear] = useState(now.getFullYear());
  const [bigBoxOpen, setBigBoxOpen] = useState(false);

  const { data: summary, isLoading } = useQuery({
    queryKey: ["summary", month, year],
    queryFn: () => getSummary(month, year),
  });

  const { data: trend } = useQuery({
    queryKey: ["trend"],
    queryFn: () => getTrend(6),
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <MonthSelector month={month} year={year} onChange={(m, y) => { setMonth(m); setYear(y); }} />
        <ExportButton month={month} year={year} />
      </div>

      {isLoading && <p className="text-gray-400">Loading…</p>}

      {summary && (
        <>
          {summary.missing_accounts.length > 0 && (
            <div className="bg-yellow-50 border border-yellow-200 rounded-lg px-4 py-2 text-sm text-yellow-800">
              Missing data for: {summary.missing_accounts.join(", ")}
            </div>
          )}

          <BalanceSummary
            startingBalance={summary.starting_balance}
            endingBalance={summary.ending_balance}
          />

          {/* Spending / Income / Net cards */}
          <div className="grid grid-cols-3 gap-4">
            <div className="bg-white rounded-lg shadow p-4">
              <p className="text-xs text-gray-500 uppercase">Total Spent</p>
              <p className="text-xl font-semibold text-red-600">{fmt(summary.total_spent)}</p>
            </div>
            <div className="bg-white rounded-lg shadow p-4">
              <p className="text-xs text-gray-500 uppercase">Total Income</p>
              <p className="text-xl font-semibold text-green-600">{fmt(summary.total_income)}</p>
            </div>
            <div className="bg-white rounded-lg shadow p-4">
              <p className="text-xs text-gray-500 uppercase">Net</p>
              <p className={`text-xl font-semibold ${summary.net >= 0 ? "text-green-600" : "text-red-600"}`}>
                {fmt(summary.net)}
              </p>
            </div>
          </div>

          {/* Category breakdown */}
          <div className="bg-white rounded-lg shadow p-4">
            <h3 className="text-sm font-semibold text-gray-700 mb-3">Spending by Category</h3>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
              {Object.entries(summary.by_category)
                .filter(([, v]) => v < 0)
                .sort((a, b) => a[1] - b[1])
                .map(([cat, amt]) => (
                  <div key={cat} className="flex justify-between items-center bg-gray-50 rounded px-3 py-2">
                    <span className="text-sm">{cat}</span>
                    <span className="text-sm font-medium text-red-600">{fmt(amt)}</span>
                  </div>
                ))}
            </div>
          </div>

          {/* Big Box Stores */}
          <div className="bg-white rounded-lg shadow p-4">
            <button
              onClick={() => setBigBoxOpen(!bigBoxOpen)}
              className="flex w-full items-center justify-between"
            >
              <h3 className="text-sm font-semibold text-gray-700">Big Box Stores</h3>
              <div className="flex items-center gap-3">
                <span className="text-sm font-medium text-red-600">{fmt(summary.big_box_total)}</span>
                <span className="text-xs text-gray-400">{bigBoxOpen ? "▲" : "▼"}</span>
              </div>
            </button>
            {bigBoxOpen && (
              <div className="mt-3 grid grid-cols-2 gap-2">
                {BIG_BOX.map((cat) => (
                  <div key={cat} className="flex justify-between bg-gray-50 rounded px-3 py-2">
                    <span className="text-sm">{cat}</span>
                    <span className="text-sm font-medium text-red-600">
                      {fmt(summary.by_category[cat] || 0)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Per-account summary */}
          <div className="bg-white rounded-lg shadow p-4">
            <h3 className="text-sm font-semibold text-gray-700 mb-3">Per Account</h3>
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-gray-500">
                  <th className="pb-2">Account</th>
                  <th className="pb-2 text-right">Transactions</th>
                  <th className="pb-2 text-right">Total</th>
                </tr>
              </thead>
              <tbody>
                {summary.accounts.map((a) => (
                  <tr key={a.name}>
                    <td className="py-1">{a.name}</td>
                    <td className="py-1 text-right">{a.transaction_count}</td>
                    <td className={`py-1 text-right font-medium ${a.total >= 0 ? "text-green-600" : "text-red-600"}`}>
                      {fmt(a.total)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {trend && <TrendChart data={trend} />}
    </div>
  );
}
