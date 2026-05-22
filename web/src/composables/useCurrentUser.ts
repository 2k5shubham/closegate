/**
 * useCurrentUser — reactive identity from /api/auth/me.
 *
 * Returns the closegate actor identity for the current browser session.
 * In dev mode with the default `header-trust` backend, this resolves to
 * `human:demo-user`. In OIDC mode it returns the IdP-issued claim set.
 *
 * The header widget calls this once on mount; the api.ts 401 handler
 * sends the user to /api/auth/login if a real auth backend is wired.
 */
import { onMounted, ref } from 'vue';
import { getCurrentUser, signOut as apiSignOut } from '../api';
import type { CurrentUser } from '../types';

const user = ref<CurrentUser>({ authenticated: false });
const loaded = ref(false);

async function refresh() {
  try {
    user.value = await getCurrentUser();
  } finally {
    loaded.value = true;
  }
}

export function useCurrentUser() {
  onMounted(() => {
    if (!loaded.value) void refresh();
  });

  async function signOut() {
    await apiSignOut();
    // After signing out, navigate to the login flow. In header-trust mode
    // this is a no-op; in OIDC the agent end-session URL clears the IdP
    // session too.
    window.location.href = '/api/auth/login';
  }

  return { user, loaded, refresh, signOut };
}
