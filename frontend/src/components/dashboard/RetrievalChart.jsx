import { useState } from "react";
import { ChevronDown } from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { getRetrievalSeries } from "../../utils/retrievalActivity";
import { exampleRetrievalCounts } from "./exampleData";

const number = new Intl.NumberFormat();

export default function RetrievalChart({ scope, sample }) {
  const [days, setDays] = useState(7);
  const series = getRetrievalSeries(scope, days).map((point, index) => ({
    ...point,
    count: sample ? exampleRetrievalCounts[exampleRetrievalCounts.length - days + index] : point.count,
  }));
  const total = series.reduce((sum, point) => sum + point.count, 0);
  const scale = Math.max(4, Math.ceil(Math.max(...series.map((point) => point.count)) / 4) * 4);

  return (
    <section className="echo-card overview-panel overview-retrieval">
      <div className="overview-panel-header">
        <div>
          <h2>Knowledge retrieval activity</h2>
          <p>{sample ? "AI queries across your workspace" : "Completed AI queries recorded in this browser"}</p>
        </div>
        <label className="overview-range">
          <span className="sr-only">Retrieval activity date range</span>
          <select value={days} onChange={(event) => setDays(Number(event.target.value))}>
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
          </select>
          <ChevronDown size={14} />
        </label>
      </div>
      <div className="overview-chart-total"><strong>{number.format(total)}</strong><span>queries</span></div>
      <div className="overview-chart" role="img" aria-label={`${total} completed AI queries in the last ${days} days`}>
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <AreaChart data={series} margin={{ top: 7, right: 18, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="#E8EBED" strokeDasharray="3 4" />
            <XAxis dataKey="label" tickLine={false} axisLine={false} tickMargin={8} minTickGap={14}
              tick={{ fill: "#616E7D", fontSize: 10 }} />
            <YAxis width={27} axisLine={false} tickLine={false} ticks={[0, scale / 4, scale / 2, scale * 0.75, scale]}
              domain={[0, scale]} tick={{ fill: "#616E7D", fontSize: 10 }} />
            <Tooltip contentStyle={{ border: "1px solid #E0E2E5", borderRadius: 8, fontSize: 12 }}
              cursor={{ stroke: "#91AEC9", strokeDasharray: "3 3" }} />
            <Area type="monotone" dataKey="count" name="Queries" stroke="#2F5375" strokeWidth={2.25}
              fill="#DCEAF7" fillOpacity={0.74} activeDot={{ r: 5, fill: "#1B3048" }} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
