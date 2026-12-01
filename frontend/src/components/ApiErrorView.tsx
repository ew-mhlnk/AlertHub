// Ошибка API для администратора: текст и, если есть, список проблем (например, записи справочника).
import type { ApiFailure } from "../api/http";

export function ApiErrorView({ error }: { error: ApiFailure | null }) {
  if (error === null) {
    return null;
  }
  return (
    <div role="alert">
      <p>{error.message}</p>
      {error.problems && error.problems.length > 0 && (
        <ul>
          {error.problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
