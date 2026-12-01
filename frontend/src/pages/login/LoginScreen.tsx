// Экран входа: одна кнопка, вход через корпоративный SSO.
import { LogInIcon, SirenIcon } from "lucide-react";

import type { ConsoleSession } from "../../auth/session";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";

export function LoginScreen({ session }: { session: ConsoleSession }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-muted/40 p-6">
      <Card className="w-full max-w-sm">
        <CardContent className="flex flex-col items-center gap-4 py-10 text-center">
          <span className="flex size-12 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <SirenIcon className="size-6" />
          </span>
          <div>
            <h1 className="text-xl font-semibold">Alert Hub</h1>
            <p className="mt-1 text-sm text-muted-foreground">Контроль событий рейса</p>
          </div>
          <Button className="w-full" onClick={() => void session.signIn()}>
            <LogInIcon /> Войти
          </Button>
          <p className="text-xs text-muted-foreground">Вход через корпоративную учётную запись</p>
        </CardContent>
      </Card>
    </main>
  );
}
