// Ошибка API для администратора: текст и, если есть, список проблем (например, записи справочника).
import { CircleAlertIcon } from "lucide-react";

import type { ApiFailure } from "../api/http";
import { Alert, AlertDescription, AlertTitle } from "./ui/alert";

export function ApiErrorView({ error }: { error: ApiFailure | { message: string } | null }) {
  if (error === null) {
    return null;
  }
  const problems = "problems" in error ? error.problems : undefined;
  return (
    <Alert variant="destructive" role="alert" className="my-4">
      <CircleAlertIcon />
      <AlertTitle>{error.message}</AlertTitle>
      {problems && problems.length > 0 && (
        <AlertDescription>
          <ul className="list-disc pl-4">
            {problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        </AlertDescription>
      )}
    </Alert>
  );
}
