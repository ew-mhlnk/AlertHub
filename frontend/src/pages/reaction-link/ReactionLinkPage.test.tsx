import { fireEvent, render, screen } from "@testing-library/react";

import type { LinkResponse, ReactionLinkCard, ReactionLinkResult } from "../../api/client";
import { ReactionLinkPage, type ReactionLinkApi } from "./ReactionLinkPage";

const card: ReactionLinkCard = {
  alert_type_code: "FR-1",
  alert_title: "Температура в камере вне диапазона",
  severity: "medium",
  tms_trip_id: "T-100",
  triggered_at: "2026-11-30T09:00:00Z",
  allowed_reactions: ["acknowledged", "rejected", "help_requested"],
  expires_at: "2026-12-01T09:00:00Z",
};

const accepted: ReactionLinkResult = {
  alert_id: "00000000-0000-4000-8000-000000000001",
  assignment_id: "00000000-0000-4000-8000-000000000002",
  assignment_status: "acknowledged",
  alert_status: "acknowledged",
  next_token: "next-step-token-0123456789",
};

function fakeApi(cardResult: LinkResponse<ReactionLinkCard>, reactResult: LinkResponse<ReactionLinkResult>) {
  const api: ReactionLinkApi = {
    loadCard: vi.fn(() => Promise.resolve(cardResult)),
    react: vi.fn(() => Promise.resolve(reactResult)),
  };
  return api;
}

describe("ReactionLinkPage", () => {
  it("открытие ссылки показывает карточку и ничего не отправляет", async () => {
    const api = fakeApi({ kind: "ok", data: card }, { kind: "ok", data: accepted });
    render(<ReactionLinkPage token="abc" api={api} />);
    expect(await screen.findByTestId("alert-title")).toHaveTextContent("Температура в камере вне диапазона");
    expect(screen.getByRole("button", { name: "Принял" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Нужна помощь" })).toBeInTheDocument();
    expect(api.react).not.toHaveBeenCalled();
  });

  it("реакция фиксируется только нажатием кнопки", async () => {
    const api = fakeApi({ kind: "ok", data: card }, { kind: "ok", data: accepted });
    render(<ReactionLinkPage token="abc" api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Принял" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Реакция «Принял» принята");
    expect(api.react).toHaveBeenCalledWith("abc", "acknowledged");
  });

  it("после «Принял» предлагает следующий шаг по новой одноразовой ссылке", async () => {
    const api = fakeApi({ kind: "ok", data: card }, { kind: "ok", data: accepted });
    render(<ReactionLinkPage token="abc" api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Принял" }));
    const next = await screen.findByRole("link", { name: "Следующий шаг по алерту" });
    expect(next).toHaveAttribute("href", "/r/next-step-token-0123456789");
  });

  it("после конечной реакции следующего шага нет", async () => {
    const api = fakeApi({ kind: "ok", data: card }, { kind: "ok", data: { ...accepted, next_token: null } });
    render(<ReactionLinkPage token="abc" api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Отклонить" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Реакция «Отклонить» принята");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("использованная ссылка — понятное сообщение", async () => {
    const api = fakeApi({ kind: "gone" }, { kind: "gone" });
    render(<ReactionLinkPage token="abc" api={api} />);
    expect(await screen.findByRole("status")).toHaveTextContent("уже использована");
  });

  it("ошибка реакции оставляет карточку и показывает причину", async () => {
    const api = fakeApi({ kind: "ok", data: card }, { kind: "error", message: "Алерт уже закрыт" });
    render(<ReactionLinkPage token="abc" api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "Отклонить" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Алерт уже закрыт");
    expect(screen.getByTestId("alert-title")).toBeInTheDocument();
  });
});
