import { useState } from "react";

interface Props {
  month: number;
  year: number;
  onChange: (month: number, year: number) => void;
}

const MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

export default function MonthSelector({ month, year, onChange }: Props) {
  const prev = () => {
    if (month === 1) onChange(12, year - 1);
    else onChange(month - 1, year);
  };
  const next = () => {
    if (month === 12) onChange(1, year + 1);
    else onChange(month + 1, year);
  };

  return (
    <div className="flex items-center gap-3">
      <button onClick={prev} className="px-2 py-1 rounded bg-gray-200 hover:bg-gray-300 text-sm">&larr;</button>
      <span className="text-lg font-semibold min-w-[160px] text-center">
        {MONTHS[month - 1]} {year}
      </span>
      <button onClick={next} className="px-2 py-1 rounded bg-gray-200 hover:bg-gray-300 text-sm">&rarr;</button>
    </div>
  );
}
