// Ключ или секрет, который показывается один раз: крупно, с кнопкой «Скопировать».
import { CheckIcon, CopyIcon, ShieldAlertIcon } from "lucide-react";
import { useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "./ui/alert";
import { Button } from "./ui/button";

interface SecretOnceProps {
  title: string;
  hint: string;
  value: string;
  testId: string;
}

export function SecretOnce({ title, hint, value, testId }: SecretOnceProps) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    void navigator.clipboard?.writeText(value).then(() => setCopied(true));
  };
  return (
    <Alert variant="warning" role="status" className="mb-6">
      <ShieldAlertIcon />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>
        <p>{hint}</p>
        <div className="mt-2 flex items-center gap-2">
          <code data-testid={testId} className="flex-1 truncate rounded-md border bg-background px-3 py-2 font-mono text-xs">
            {value}
          </code>
          <Button variant="outline" size="sm" onClick={copy}>
            {copied ? <CheckIcon /> : <CopyIcon />} {copied ? "Скопировано" : "Скопировать"}
          </Button>
        </div>
      </AlertDescription>
    </Alert>
  );
}
