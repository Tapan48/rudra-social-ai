"use client";

import { format, parseISO } from "date-fns";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

// Categorical slots 1 & 2 of the validated reference palette (CVD ΔE 26.6, normal ΔE 35.2).
// Orange is < 3:1 on white, so a legend + table view are always available.
const SERIES = [
  { key: "facebook", label: "Facebook", color: "#257de0" },
  { key: "instagram", label: "Instagram", color: "#f47230" },
] as const;

type Row = { date: string; facebook: number; instagram: number };

export function PublishTrend({ data }: { data: Row[] }) {
  const [table, setTable] = useState(false);
  const rows = data.map((d) => ({ ...d, day: format(parseISO(d.date), "EEE d") }));
  const total = data.reduce((n, d) => n + d.facebook + d.instagram, 0);

  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <p className="text-xs text-slate-500">{total} publications in the last 7 days</p>
        <button className="text-xs font-medium text-brand-600 hover:underline" onClick={() => setTable((t) => !t)}>
          {table ? "View chart" : "View as table"}
        </button>
      </div>
      {table ? (
        <table className="w-full text-sm">
          <thead className="text-left text-xs text-slate-500">
            <tr>
              <th className="py-1.5 font-medium">Day</th>
              {SERIES.map((s) => (
                <th key={s.key} className="py-1.5 text-right font-medium">
                  {s.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {rows.map((r) => (
              <tr key={r.date}>
                <td className="py-1.5">{r.day}</td>
                <td className="py-1.5 text-right">{r.facebook}</td>
                <td className="py-1.5 text-right">{r.instagram}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="h-56" role="img" aria-label={`Publications per day by platform, last 7 days: ${total} total`}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} barGap={2} barCategoryGap="28%" margin={{ top: 8, right: 4, left: -24, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="#eef0f3" />
              <XAxis dataKey="day" tickLine={false} axisLine={{ stroke: "#e2e8f0" }} tick={{ fontSize: 11, fill: "#64748b" }} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 11, fill: "#64748b" }} />
              <Tooltip
                cursor={{ fill: "#f1f5f9" }}
                contentStyle={{ borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12, color: "#0f172a" }}
                itemStyle={{ color: "#0f172a" }}
              />
              <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: "#334155" }} />
              {SERIES.map((s) => (
                <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={22} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
