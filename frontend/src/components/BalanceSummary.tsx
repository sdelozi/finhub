interface Props {
  startingBalance: number | null;
  endingBalance: number | null;
}

function fmt(val: number | null): string {
  if (val === null || val === undefined) return "—";
  return val.toLocaleString("en-US", { style: "currency", currency: "USD" });
}

export default function BalanceSummary({ startingBalance, endingBalance }: Props) {
  const net =
    startingBalance !== null && endingBalance !== null
      ? endingBalance - startingBalance
      : null;

  return (
    <div className="grid grid-cols-3 gap-4">
      <div className="bg-white rounded-lg shadow p-4">
        <p className="text-xs text-gray-500 uppercase">Starting Balance</p>
        <p className="text-xl font-semibold">{fmt(startingBalance)}</p>
      </div>
      <div className="bg-white rounded-lg shadow p-4">
        <p className="text-xs text-gray-500 uppercase">Ending Balance</p>
        <p className="text-xl font-semibold">{fmt(endingBalance)}</p>
      </div>
      <div className="bg-white rounded-lg shadow p-4">
        <p className="text-xs text-gray-500 uppercase">Net Change</p>
        <p className={`text-xl font-semibold ${net !== null && net >= 0 ? "text-green-600" : "text-red-600"}`}>
          {fmt(net)}
        </p>
      </div>
    </div>
  );
}
