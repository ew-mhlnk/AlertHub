// Значок состояния зависимости: «работает» или «недоступна». Без бизнес-логики.
interface StatusBadgeProps {
  label: string;
  healthy: boolean;
}

export function StatusBadge({ label, healthy }: StatusBadgeProps) {
  return (
    <li className={healthy ? "status status-ok" : "status status-fail"}>
      <span>{label}</span>: <strong>{healthy ? "работает" : "недоступна"}</strong>
    </li>
  );
}
