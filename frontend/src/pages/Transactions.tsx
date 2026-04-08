import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  getTransactions,
  getAccounts,
  getCategories,
  type TransactionPage,
} from "../api/client";
import MonthSelector from "../components/MonthSelector";
import TransactionTable from "../components/TransactionTable";

export default function Transactions() {
  const now = new Date();
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [year, setYear] = useState(now.getFullYear());
  const [accountId, setAccountId] = useState<number | undefined>();
  const [category, setCategory] = useState<string | undefined>();
  const [search, setSearch] = useState("");
  const [showExcluded, setShowExcluded] = useState(false);
  const [page, setPage] = useState(1);

  const { data: accounts } = useQuery({
    queryKey: ["accounts"],
    queryFn: getAccounts,
    staleTime: 60_000,
  });

  const { data: categories } = useQuery({
    queryKey: ["categories"],
    queryFn: getCategories,
    staleTime: Infinity,
  });

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["transactions", month, year, accountId, category, search, showExcluded, page],
    queryFn: () =>
      getTransactions({
        month,
        year,
        account_id: accountId,
        category,
        search: search || undefined,
        show_excluded: showExcluded,
        page,
        page_size: 50,
      }),
  });

  return (
    <div className="space-y-4">
      <MonthSelector month={month} year={year} onChange={(m, y) => { setMonth(m); setYear(y); setPage(1); }} />

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <select
          value={accountId ?? ""}
          onChange={(e) => { setAccountId(e.target.value ? Number(e.target.value) : undefined); setPage(1); }}
          className="border rounded px-2 py-1 text-sm"
        >
          <option value="">All Accounts</option>
          {(accounts || []).map((a) => (
            <option key={a.id} value={a.id}>{a.name}</option>
          ))}
        </select>

        <select
          value={category ?? ""}
          onChange={(e) => { setCategory(e.target.value || undefined); setPage(1); }}
          className="border rounded px-2 py-1 text-sm"
        >
          <option value="">All Categories</option>
          {(categories || []).map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>

        <input
          type="text"
          placeholder="Search…"
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          className="border rounded px-2 py-1 text-sm w-48"
        />

        <label className="flex items-center gap-1 text-sm text-gray-600">
          <input
            type="checkbox"
            checked={showExcluded}
            onChange={(e) => { setShowExcluded(e.target.checked); setPage(1); }}
          />
          Show excluded
        </label>
      </div>

      {isLoading && <p className="text-gray-400 text-sm">Loading…</p>}

      {data && (
        <>
          <p className="text-xs text-gray-500">{data.total} transaction{data.total !== 1 ? "s" : ""}</p>
          <TransactionTable transactions={data.items} onRefresh={() => refetch()} />

          {/* Pagination */}
          {data.pages > 1 && (
            <div className="flex items-center justify-center gap-2 pt-2">
              <button
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="px-3 py-1 text-sm rounded bg-gray-200 hover:bg-gray-300 disabled:opacity-40"
              >
                Prev
              </button>
              <span className="text-sm text-gray-600">
                Page {data.page} of {data.pages}
              </span>
              <button
                disabled={page >= data.pages}
                onClick={() => setPage((p) => p + 1)}
                className="px-3 py-1 text-sm rounded bg-gray-200 hover:bg-gray-300 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
