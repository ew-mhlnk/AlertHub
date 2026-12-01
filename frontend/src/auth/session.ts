// Вход в консоль через корпоративный SSO по OIDC: Authorization Code + PKCE (AGENTS 1).
// Локально IdP изображает oidc-mock; какой IdP в production — открытый вопрос (AGENTS 11).
import { UserManager, WebStorageStateStore } from "oidc-client-ts";

import { rolesFromClaims, type ConsoleRole } from "./roles";

export interface ConsoleUser {
  name: string;
  roles: ConsoleRole[];
}

/** То, что нужно страницам от входа. Интерфейс позволяет подменять вход в тестах. */
export interface ConsoleSession {
  currentUser(): Promise<ConsoleUser | null>;
  signIn(): Promise<void>;
  signOut(): Promise<void>;
  completeSignIn(): Promise<void>;
  /** Токен для запросов к API (Authorization: Bearer); null — пользователь не вошёл или вход истёк. */
  accessToken(): Promise<string | null>;
}

export function createOidcSession(): ConsoleSession {
  const origin = window.location.origin;
  const manager = new UserManager({
    authority: import.meta.env.VITE_OIDC_AUTHORITY ?? "http://localhost:8090",
    client_id: import.meta.env.VITE_OIDC_CLIENT_ID ?? "alerthub-console",
    redirect_uri: `${origin}/auth/callback`,
    post_logout_redirect_uri: origin,
    response_type: "code",
    scope: "openid profile",
    // Токен живёт только в этой вкладке: закрыли вкладку — вышли.
    userStore: new WebStorageStateStore({ store: window.sessionStorage }),
  });
  return {
    async currentUser() {
      const user = await manager.getUser();
      if (user === null || user.expired === true) {
        return null;
      }
      const profile = user.profile as Record<string, unknown>;
      return { name: String(profile["name"] ?? profile["sub"]), roles: rolesFromClaims(profile) };
    },
    signIn: () => manager.signinRedirect(),
    signOut: () => manager.signoutRedirect(),
    async completeSignIn() {
      await manager.signinRedirectCallback();
    },
    async accessToken() {
      const user = await manager.getUser();
      return user === null || user.expired === true ? null : user.access_token;
    },
  };
}
