import { useQuery } from "@tanstack/react-query";
import { getCategories, updateTransaction } from "../api/client";

interface Props {
  txnId: number;
  current: string;
  onUpdated: () => void;
}

const COLORS: Record<string, string> = {
  Grocery: "bg-green-100 text-green-800",
  Restaurants: "bg-orange-100 text-orange-800",
  Retail: "bg-purple-100 text-purple-800",
  Pharmacy: "bg-red-100 text-red-800",
  Gas: "bg-yellow-100 text-yellow-800",
  Utilities: "bg-blue-100 text-blue-800",
  Rent: "bg-pink-100 text-pink-800",
  Subscriptions: "bg-indigo-100 text-indigo-800",
  "Apple / iCloud": "bg-gray-200 text-gray-800",
  Insurance: "bg-teal-100 text-teal-800",
  Walmart: "bg-blue-200 text-blue-900",
  Target: "bg-red-200 text-red-900",
  Amazon: "bg-amber-100 text-amber-900",
  "Sam's Club": "bg-cyan-100 text-cyan-800",
  "Extra Income": "bg-emerald-100 text-emerald-800",
  "Internal Transfer": "bg-gray-300 text-gray-700",
  Misc: "bg-gray-100 text-gray-600",
};

export default function CategoryPill({ txnId, current, onUpdated }: Props) {
  const { data: categories } = useQuery({
    queryKey: ["categories"],
    queryFn: getCategories,
    staleTime: Infinity,
  });

  const colorClass = COLORS[current] || COLORS.Misc;

  const handleChange = async (e: React.ChangeEvent<HTMLSelectElement>) => {
    const newCat = e.target.value;
    if (newCat === current) return;
    await updateTransaction(txnId, { category: newCat });
    onUpdated();
  };

  return (
    <select
      value={current}
      onChange={handleChange}
      className={`text-xs font-medium rounded-full px-2.5 py-0.5 border-0 cursor-pointer ${colorClass}`}
    >
      {(categories || [current]).map((c) => (
        <option key={c} value={c}>{c}</option>
      ))}
    </select>
  );
}
