import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

/**
 * The refresh token is kept in the iOS Keychain / Android Keystore via SecureStore.
 * The short-lived access token lives only in memory. On web (not a target platform)
 * tokens are kept in memory only — never in plain-text localStorage.
 */
const REFRESH_KEY = 'smartrecipe.refresh';
let memoryRefresh: string | null = null;
let accessToken: string | null = null;

const secure = Platform.OS !== 'web';

export const tokenStorage = {
  getAccess: () => accessToken,
  setAccess: (token: string | null) => {
    accessToken = token;
  },
  async getRefresh(): Promise<string | null> {
    if (!secure) return memoryRefresh;
    return SecureStore.getItemAsync(REFRESH_KEY);
  },
  async setRefresh(token: string | null): Promise<void> {
    if (!secure) {
      memoryRefresh = token;
      return;
    }
    if (token) {
      await SecureStore.setItemAsync(REFRESH_KEY, token, { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK });
    } else {
      await SecureStore.deleteItemAsync(REFRESH_KEY);
    }
  },
  async clear(): Promise<void> {
    accessToken = null;
    await this.setRefresh(null);
  },
};
