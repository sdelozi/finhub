import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from "recharts";
import type { TrendPoint } from "../api/client";

interface Props {
  data: TrendPoint[];
}

export default function TrendChart({ data }: Props) {
  return (
    <div className="bg-white rounded-lg shadow p-4">
      <h3 className="text-sm font-semibold text-gray-700 mb-3">6-Month Trend</h3>
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={data} margin={{ top: 5, right: 20, left: 10, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="label" tick={{ fontSize: 12 }} />
          <YAxis tick={{ fontSize: 12 }} />
          <Tooltip
            formatter={(value: number) =>
              value.toLocaleString("en-US", { style: "currency", currency: "USD" })
            }
          />
          <Legend />
          <Line
            type="monotone"
            dataKey="total_spent"
            name="Spending"
            stroke="#ef4444"
            strokeWidth={2}
            dot={{ r: 4 }}
          />
          <Line
            type="monotone"
            dataKey="total_income"
            name="Income"
            stroke="#22c55e"
            strokeWidth={2}
            dot={{ r: 4 }}
          />
          {data.some((d) => d.ending_balance !== null) && (
            <Line
              type="monotone"
              dataKey="ending_balance"
              name="Bank Balance"
              stroke="#6366f1"
              strokeWidth={2}
              strokeDasharray="5 5"
              dot={{ r: 4 }}
            />
          )}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
