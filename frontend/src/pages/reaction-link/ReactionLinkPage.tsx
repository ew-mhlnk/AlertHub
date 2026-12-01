// Страница реакции по одноразовой ссылке из письма или Viber: /r/{token} (FR-33, FR-34; AGENTS 4, п. 17).
// Открытие страницы только показывает карточку; реакция фиксируется нажатием кнопки (POST).
// Какие кнопки показать, решает API (allowed_reactions): бизнес-логики переходов здесь нет.
// Каждый токен — одна реакция; если впереди следующий шаг (принял → решено), API выдаёт новый токен (next_token).
import { SirenIcon } from "lucide-react";
import { useEffect, useState } from "react";

import { Loading } from "../../components/ListState";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import type { LinkResponse, ReactionKind, ReactionLinkCard, ReactionLinkResult } from "../../api/client";

export interface ReactionLinkApi {
  loadCard: (token: string) => Promise<LinkResponse<ReactionLinkCard>>;
  react: (token: string, reaction: ReactionKind) => Promise<LinkResponse<ReactionLinkResult>>;
}

interface ReactionLinkPageProps {
  token: string;
  api: ReactionLinkApi;
}

const REACTION_LABELS: Record<ReactionKind, string> = {
  acknowledged: "Принял",
  in_progress: "В работе",
  resolved: "Решено",
  reassigned: "Переназначить",
  rejected: "Отклонить",
  help_requested: "Нужна помощь",
};

const SEVERITY_LABELS: Record<string, string> = {
  low: "низкая",
  medium: "средняя",
  high: "высокая",
  critical: "критическая",
};

type PageState =
  | { step: "loading" }
  | { step: "card"; card: ReactionLinkCard; error?: string | undefined }
  | { step: "sending"; card: ReactionLinkCard }
  | { step: "done"; reaction: ReactionKind; nextToken: string | null }
  | { step: "gone" }
  | { step: "not_found" }
  | { step: "failed"; message: string };

export function ReactionLinkPage({ token, api }: ReactionLinkPageProps) {
  const [state, setState] = useState<PageState>({ step: "loading" });

  useEffect(() => {
    api.loadCard(token).then(
      (result) => setState(fromCard(result)),
      () => setState({ step: "failed", message: "Сервис недоступен, попробуйте позже" }),
    );
  }, [api, token]);

  const react = (card: ReactionLinkCard, reaction: ReactionKind) => {
    setState({ step: "sending", card });
    api.react(token, reaction).then(
      (result) => setState(afterReaction(result, card, reaction)),
      () => setState({ step: "card", card, error: "Сервис недоступен, попробуйте ещё раз" }),
    );
  };

  return (
    <main className="flex min-h-screen justify-center bg-muted/40 px-4 py-10">
      <div className="w-full max-w-md">
        <h1 className="mb-4 flex items-center gap-2 text-base font-semibold">
          <span className="flex size-7 items-center justify-center rounded-md bg-primary text-primary-foreground">
            <SirenIcon className="size-4" />
          </span>
          Alert Hub
        </h1>
        <Card>
          <CardContent className="py-6">
            <ReactionLinkBody state={state} onReact={react} />
          </CardContent>
        </Card>
      </div>
    </main>
  );
}

function fromCard(result: LinkResponse<ReactionLinkCard>): PageState {
  if (result.kind === "ok") {
    return { step: "card", card: result.data };
  }
  if (result.kind === "error") {
    return { step: "failed", message: result.message };
  }
  return { step: result.kind };
}

function afterReaction(
  result: LinkResponse<ReactionLinkResult>,
  card: ReactionLinkCard,
  reaction: ReactionKind,
): PageState {
  if (result.kind === "ok") {
    return { step: "done", reaction, nextToken: result.data.next_token ?? null };
  }
  if (result.kind === "error") {
    return { step: "card", card, error: result.message };
  }
  return { step: result.kind };
}

interface BodyProps {
  state: PageState;
  onReact: (card: ReactionLinkCard, reaction: ReactionKind) => void;
}

function ReactionLinkBody({ state, onReact }: BodyProps) {
  switch (state.step) {
    case "loading":
      return <Loading />;
    case "gone":
      return <p role="status">Ссылка уже использована или срок её действия истёк.</p>;
    case "not_found":
      return <p role="status">Ссылка не найдена. Проверьте адрес из уведомления.</p>;
    case "failed":
      return (
        <p role="alert" className="text-destructive">
          {state.message}
        </p>
      );
    case "done":
      return (
        <>
          <p role="status" className="font-medium text-success">
            Реакция «{REACTION_LABELS[state.reaction]}» принята. Спасибо!
          </p>
          {state.nextToken && (
            <Button asChild className="mt-4 w-full">
              <a href={`/r/${encodeURIComponent(state.nextToken)}`}>Следующий шаг по алерту</a>
            </Button>
          )}
        </>
      );
    default: {
      const error = state.step === "card" ? state.error : undefined;
      return <AlertCard card={state.card} busy={state.step === "sending"} onReact={onReact} error={error} />;
    }
  }
}

interface AlertCardProps {
  card: ReactionLinkCard;
  busy: boolean;
  error?: string | undefined;
  onReact: (card: ReactionLinkCard, reaction: ReactionKind) => void;
}

function AlertCard({ card, busy, error, onReact }: AlertCardProps) {
  return (
    <section aria-label="Алерт">
      <h2 data-testid="alert-title" className="text-lg font-semibold">
        {card.alert_title}
      </h2>
      <dl className="my-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        <dt className="text-muted-foreground">Критичность</dt>
        <dd>{SEVERITY_LABELS[card.severity] ?? card.severity}</dd>
        <dt className="text-muted-foreground">Рейс</dt>
        <dd>{card.tms_trip_id ?? "—"}</dd>
        <dt className="text-muted-foreground">Время</dt>
        <dd>{new Date(card.triggered_at).toLocaleString("ru-RU")}</dd>
      </dl>
      {card.allowed_reactions.length === 0 && <p role="status">Алерт уже закрыт или вы уже ответили.</p>}
      <div className="grid gap-2">
        {card.allowed_reactions.map((reaction, index) => (
          <Button
            key={reaction}
            size="lg"
            variant={index === 0 ? "default" : "outline"}
            disabled={busy}
            onClick={() => onReact(card, reaction)}
          >
            {REACTION_LABELS[reaction]}
          </Button>
        ))}
      </div>
      {error && (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {error}
        </p>
      )}
    </section>
  );
}
