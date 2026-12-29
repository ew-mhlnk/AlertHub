// Консоль администрирования: сотрудники, каналы, доступ, инструменты webhooks (этапы 3–6 консоли).
import { sortParams, type Sort } from "../components/sorting";
import type { components, operations } from "./schema";

import type { ApiResult } from "./alerts";
import { apiRequest, asPage, query, type AccessToken, type ApiResponse } from "./http";

type Schemas = components["schemas"];
export type Employee = Schemas["Employee"];
export type EmployeePage = Schemas["EmployeePage"];
export type Channel = Schemas["Channel"];
export type IdentitySystem = Schemas["IdentitySystem"];
export type ConsoleRole = Schemas["ConsoleRole"];
export type ConsoleProfile = Schemas["ConsoleProfile"];
export type ConsoleUser = Schemas["ConsoleUser"];
export type ChannelStatus = Schemas["ChannelStatus"];
export type Position = Schemas["Position"];
export type TestResult = Schemas["TestResult"];
export type MessengerLink = Schemas["MessengerLink"];
export type WebhookDelivery = Schemas["WebhookDelivery"];
export type WebhookDeliveryPage = Schemas["WebhookDeliveryPage"];

export interface EmployeeSearch {
  query: string;
  ids?: string[];
  cursor: string | null;
  sort?: Sort<EmployeeSortField> | null;
}

export type EmployeeSortField = NonNullable<NonNullable<operations["listEmployees"]["parameters"]["query"]>["sort"]>;
export type DeliverySortField = NonNullable<
  NonNullable<operations["listWebhookDeliveries"]["parameters"]["query"]>["sort"]
>;

export interface ConsoleApi {
  listEmployees(search: EmployeeSearch): Promise<ApiResult<EmployeePage>>;
  /** Должности TMS, на которых сейчас кто-то работает. */
  listPositions(): Promise<ApiResponse<{ items: Position[] }>>;
  setEmployeeNotifications(id: string, muted: Channel[], reason: string): Promise<ApiResponse<Employee>>;
  linkIdentity(id: string, system: IdentitySystem, externalId: string): Promise<ApiResponse<Employee>>;
  unlinkIdentity(id: string, system: IdentitySystem, externalId: string): Promise<ApiResponse<Employee>>;
  createMessengerLink(id: string): Promise<ApiResponse<MessengerLink>>;
  getConsoleProfile(): Promise<ApiResponse<ConsoleProfile>>;
  listConsoleUsers(): Promise<ApiResponse<{ items: ConsoleUser[] }>>;
  setConsoleUserRoles(
    subject: string,
    roles: ConsoleRole[],
    reason: string,
    displayName?: string,
  ): Promise<ApiResponse<ConsoleUser>>;
  listChannels(): Promise<ApiResponse<{ items: ChannelStatus[] }>>;
  sendTestNotification(channel: Channel, employeeId: string): Promise<ApiResponse<TestResult>>;
  listWebhookDeliveries(
    id: string,
    cursor: string | null,
    sort?: Sort<DeliverySortField> | null,
  ): Promise<ApiResult<WebhookDeliveryPage>>;
  testWebhook(id: string): Promise<ApiResponse<TestResult>>;
}

const PAGE_SIZE = "50";

export function createConsoleApi(accessToken: AccessToken): ConsoleApi {
  const id = encodeURIComponent;
  const webhook = (subscriptionId: string) => `/api/v1/webhooks/subscriptions/${id(subscriptionId)}`;
  return {
    ...employeesApi(accessToken),
    getConsoleProfile: () => apiRequest(accessToken, "/api/v1/console/me"),
    listPositions: () => apiRequest(accessToken, "/api/v1/positions"),
    listConsoleUsers: () => apiRequest(accessToken, "/api/v1/console-users"),
    setConsoleUserRoles: (subject, roles, reason, displayName) =>
      apiRequest(accessToken, `/api/v1/console-users/${id(subject)}`, {
        method: "PUT",
        body: { roles, reason, display_name: displayName ?? null },
      }),
    listChannels: () => apiRequest(accessToken, "/api/v1/channels"),
    sendTestNotification: (channel, employeeId) =>
      apiRequest(accessToken, `/api/v1/channels/${id(channel)}/test`, {
        method: "POST",
        body: { employee_id: employeeId },
      }),
    listWebhookDeliveries: async (subscriptionId, cursor, sort) =>
      asPage(
        await apiRequest(
          accessToken,
          `${webhook(subscriptionId)}/deliveries?${query({ cursor, ...sortParams(sort), limit: PAGE_SIZE })}`,
        ),
      ),
    testWebhook: (subscriptionId) =>
      apiRequest(accessToken, `${webhook(subscriptionId)}/test`, {
        method: "POST",
      }),
  };
}

type EmployeesApi = Pick<
  ConsoleApi,
  "listEmployees" | "setEmployeeNotifications" | "linkIdentity" | "unlinkIdentity" | "createMessengerLink"
>;

function employeesApi(accessToken: AccessToken): EmployeesApi {
  const employee = (employeeId: string) => `/api/v1/employees/${encodeURIComponent(employeeId)}`;
  return {
    listEmployees: async ({ query: q, ids, cursor, sort }) => {
      const params = query({
        q,
        ids: ids?.join(",") ?? "",
        cursor,
        ...sortParams(sort),
        limit: PAGE_SIZE,
      });
      return asPage(await apiRequest(accessToken, `/api/v1/employees?${params}`));
    },
    setEmployeeNotifications: (employeeId, muted, reason) =>
      apiRequest(accessToken, `${employee(employeeId)}/notifications`, {
        method: "PUT",
        body: { muted_channels: muted, reason },
      }),
    linkIdentity: (employeeId, system, externalId) =>
      apiRequest(accessToken, `${employee(employeeId)}/identities`, {
        method: "POST",
        body: { system, external_id: externalId },
      }),
    unlinkIdentity: (employeeId, system, externalId) =>
      apiRequest(
        accessToken,
        `${employee(employeeId)}/identities/${encodeURIComponent(system)}?${query({ external_id: externalId })}`,
        { method: "DELETE" },
      ),
    createMessengerLink: (employeeId) =>
      apiRequest(accessToken, `${employee(employeeId)}/messenger-links`, {
        method: "POST",
        body: { system: "telegram" },
      }),
  };
}
