// Админ-API для консоли: справочники, DLQ, клиенты API, подписки webhooks (ТЗ 7.2; AGENTS 4, пп. 21, 22, 29).
import { sortParams, type Sort } from "../components/sorting";
import type { components, operations } from "./schema";

import type { ApiResult } from "./alerts";
import { createConsoleApi, type ConsoleApi } from "./console";
import { apiRequest, asPage, query, type AccessToken, type ApiResponse } from "./http";

type Schemas = components["schemas"];
export type DirectoryName = Schemas["DirectoryName"];
export type DirectoryHead = Schemas["DirectoryHead"];
export type Directory = Schemas["Directory"];
export type DlqMessage = Schemas["DlqMessage"];
export type DlqPage = Schemas["DlqPage"];
export type DlqStatus = Schemas["DlqStatus"];
export type ApiClient = Schemas["ApiClient"];
export type ApiClientPage = Schemas["ApiClientPage"];
export type ApiClientCreate = Schemas["ApiClientCreate"];
export type ApiClientCreated = Schemas["ApiClientCreated"];
export type ApiClientScope = Schemas["ApiClientScope"];
export type DocumentType = Schemas["DocumentType"];
export type WebhookSubscription = Schemas["WebhookSubscription"];
export type WebhookPage = Schemas["WebhookSubscriptionPage"];
export type WebhookCreate = Schemas["WebhookSubscriptionCreate"];
export type WebhookCreated = Schemas["WebhookSubscriptionCreated"];
export type WebhookEventType = Schemas["WebhookEventType"];

export type DlqSortField = NonNullable<NonNullable<operations["listDlqMessages"]["parameters"]["query"]>["sort"]>;

/** То, что нужно страницам администрирования. Интерфейс позволяет подменять API в тестах. */
export interface AdminApi extends ConsoleApi {
  listDirectories(): Promise<ApiResponse<{ items: DirectoryHead[] }>>;
  getDirectory(name: DirectoryName): Promise<ApiResponse<Directory>>;
  replaceDirectory(name: DirectoryName, etag: string, reason: string, items: object[]): Promise<ApiResponse<Directory>>;
  listDocumentTypes(): Promise<ApiResponse<{ items: DocumentType[] }>>;
  listDlq(status: DlqStatus | "", cursor: string | null, sort?: Sort<DlqSortField> | null): Promise<ApiResult<DlqPage>>;
  resolveDlq(id: string, action: "replay" | "discard", reason: string): Promise<ApiResponse<DlqMessage>>;
  listApiClients(cursor: string | null): Promise<ApiResult<ApiClientPage>>;
  createApiClient(client: ApiClientCreate): Promise<ApiResponse<ApiClientCreated>>;
  deactivateApiClient(id: string): Promise<ApiResponse<null>>;
  listWebhooks(cursor: string | null): Promise<ApiResult<WebhookPage>>;
  createWebhook(subscription: WebhookCreate): Promise<ApiResponse<WebhookCreated>>;
  deleteWebhook(id: string): Promise<ApiResponse<null>>;
}

const PAGE_SIZE = "50";

export function createAdminApi(accessToken: AccessToken): AdminApi {
  const id = encodeURIComponent;
  return {
    ...createConsoleApi(accessToken),
    listDirectories: () => apiRequest(accessToken, "/api/v1/directories"),
    getDirectory: (name) => apiRequest(accessToken, `/api/v1/directories/${id(name)}`),
    replaceDirectory: (name, etag, reason, items) =>
      apiRequest(accessToken, `/api/v1/directories/${id(name)}`, {
        method: "PUT",
        body: { reason, items },
        headers: { "If-Match": etag },
      }),
    listDocumentTypes: () => apiRequest(accessToken, "/api/v1/document-types"),
    listDlq: async (status, cursor, sort) =>
      asPage(
        await apiRequest(
          accessToken,
          `/api/v1/dlq/messages?${query({ status, cursor, ...sortParams(sort), limit: PAGE_SIZE })}`,
        ),
      ),
    resolveDlq: (messageId, action, reason) =>
      apiRequest(accessToken, `/api/v1/dlq/messages/${id(messageId)}/${action}`, { method: "POST", body: { reason } }),
    listApiClients: async (cursor) =>
      asPage(await apiRequest(accessToken, `/api/v1/api-clients?${query({ cursor, limit: PAGE_SIZE })}`)),
    createApiClient: (client) =>
      apiRequest(accessToken, "/api/v1/api-clients", {
        method: "POST",
        body: client,
      }),
    deactivateApiClient: (clientId) =>
      apiRequest(accessToken, `/api/v1/api-clients/${id(clientId)}`, {
        method: "DELETE",
      }),
    listWebhooks: async (cursor) =>
      asPage(await apiRequest(accessToken, `/api/v1/webhooks/subscriptions?${query({ cursor, limit: PAGE_SIZE })}`)),
    createWebhook: (subscription) =>
      apiRequest(accessToken, "/api/v1/webhooks/subscriptions", {
        method: "POST",
        body: subscription,
      }),
    deleteWebhook: (subscriptionId) =>
      apiRequest(accessToken, `/api/v1/webhooks/subscriptions/${id(subscriptionId)}`, { method: "DELETE" }),
  };
}
