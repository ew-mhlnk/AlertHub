// Те же данные самописца таблицей: для чтения с клавиатуры и экранного диктора, новые часы сверху.
import { SEVERITY_LABELS, SEVERITY_ORDER } from "../../components/alertLabels";
import { hourLabel, type HourBucket } from "./alertStrip";

export function HourTable({ buckets }: { buckets: HourBucket[] }) {
  return (
    <div className="max-h-64 overflow-y-auto rounded-lg border">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-muted text-xs text-muted-foreground">
          <tr>
            <th className="px-3 py-2 text-left font-medium">Час</th>
            {[...SEVERITY_ORDER].reverse().map((severity) => (
              <th key={severity} className="px-3 py-2 text-right font-medium">
                {SEVERITY_LABELS[severity]}
              </th>
            ))}
            <th className="px-3 py-2 text-right font-medium">Всего</th>
          </tr>
        </thead>
        <tbody>
          {[...buckets].reverse().map((bucket) => (
            <tr key={bucket.start} className="border-t">
              <td className="px-3 py-1.5">{hourLabel(bucket.start)}</td>
              {[...SEVERITY_ORDER].reverse().map((severity) => (
                <td key={severity} className="px-3 py-1.5 text-right">
                  {bucket.counts[severity] || ""}
                </td>
              ))}
              <td className="px-3 py-1.5 text-right font-medium">{bucket.total}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
