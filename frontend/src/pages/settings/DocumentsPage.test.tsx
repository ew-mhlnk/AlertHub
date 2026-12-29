import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import type { AdminApi } from "../../api/admin";
import { DocumentsPage } from "./DocumentsPage";

const EMPTY = { driver: [], tractor: [], trailer: [] };
const TYPES = [
  { subject_kind: "driver", document_type: "Польская виза D" },
  { subject_kind: "tractor", document_type: "Авто-каско" },
  { subject_kind: "trailer", document_type: "Авто-каско" },
];

function fakeApi(value: object, listDocumentTypes: () => Promise<unknown>) {
  const items = [{ key: "documents_unchecked_types", value, description: "Документы" }];
  const replaceDirectory = vi.fn(() => Promise.resolve({ kind: "ok" }));
  const getDirectory = () => Promise.resolve({ kind: "ok", etag: '"3"', data: { revision: 3, items } });
  return { api: { getDirectory, replaceDirectory, listDocumentTypes } as unknown as AdminApi, replaceDirectory };
}

const answered = () => Promise.resolve({ kind: "ok", etag: null, data: { items: TYPES } });

describe("DocumentsPage", () => {
  it("выключает документ только у выбранного владельца", async () => {
    const { api, replaceDirectory } = fakeApi(EMPTY, answered);
    render(<DocumentsPage api={api} canEdit />);
    const [, trailer] = await screen.findAllByRole("switch", { name: "Авто-каско" });
    fireEvent.click(trailer as HTMLElement);
    fireEvent.change(screen.getByLabelText("Причина изменения"), { target: { value: "каско ведёт лизинг" } });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
    await waitFor(() =>
      expect(replaceDirectory).toHaveBeenCalledWith("parameters", '"3"', "каско ведёт лизинг", [
        { key: "documents_unchecked_types", value: { ...EMPTY, trailer: ["Авто-каско"] }, description: "Документы" },
      ]),
    );
  });

  it("если TMS не отвечает, выключенный документ всё равно можно включить", async () => {
    const failed = () => Promise.resolve({ kind: "error", status: 503, code: "documents_unavailable", message: "TmsBridge не ответил" });
    render(<DocumentsPage api={fakeApi({ driver: ["Польская виза D"] }, failed).api} canEdit />);
    expect(await screen.findByRole("switch", { name: "Польская виза D" })).toBeEnabled();
    expect(screen.getByText(/TmsBridge не ответил/)).toBeInTheDocument();
  });
});
