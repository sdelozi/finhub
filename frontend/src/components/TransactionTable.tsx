import CategoryPill from "./CategoryPill";
import type { Transaction } from "../api/client";

interface Props {
  transactions: Transaction[];
  onRefresh: () => void;
}

function fmtAmt(val: number): string {
  return val.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export default function TransactionTable({ transactions, onRefresh }: Props) {
  if (transactions.length === 0) {
    return <p className="text-gray-500 text-sm py-8 text-center">No transactions found.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="min-w-full divide-y divide-gray-200 text-sm">
        <thead className="bg-gray-50">
          <tr>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Date</th>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Account</th>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Merchant</th>
            <th className="px-3 py-2 text-right font-medium text-gray-500">Amount</th>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Category</th>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Notes</th>
          </tr>
        </thead>
        <tbody className="bg-white divide-y divide-gray-100">
          {transactions.map((t) => (
            <tr key={t.id} className={t.is_excluded ? "opacity-40" : ""}>
              <td className="px-3 py-2 whitespace-nowrap">{t.date}</td>
              <td className="px-3 py-2 whitespace-nowrap text-gray-600">{t.account_name}</td>
              <td className="px-3 py-2">{t.display_name}</td>
              <td className={`px-3 py-2 text-right whitespace-nowrap font-medium ${t.amount >= 0 ? "text-green-600" : "text-red-600"}`}>
                {fmtAmt(t.amount)}
              </td>
              <td className="px-3 py-2">
                <CategoryPill txnId={t.id} current={t.category} onUpdated={onRefresh} />
              </td>
              <td className="px-3 py-2 text-gray-500 max-w-[200px] truncate">{t.notes || ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
