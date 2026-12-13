import Constants from 'expo-constants';

/**
 * Backend base URL. Set EXPO_PUBLIC_API_URL in mobile/.env, e.g.
 *   EXPO_PUBLIC_API_URL=http://192.168.1.23:8000/api
 * so a physical iPhone on the same Wi-Fi can reach Django.
 * In development, if it is not set, we fall back to the LAN IP of the Metro bundler host.
 */
function resolveApiUrl(): string {
  const fromEnv = process.env.EXPO_PUBLIC_API_URL;
  if (fromEnv) return fromEnv.replace(/\/+$/, '');
  const hostUri = Constants.expoConfig?.hostUri; // e.g. "192.168.1.23:8081"
  if (__DEV__ && hostUri) {
    const host = hostUri.split(':')[0];
    console.warn(`[SmartRecipe] EXPO_PUBLIC_API_URL не задано — використовую http://${host}:8000/api`);
    return `http://${host}:8000/api`;
  }
  throw new Error('EXPO_PUBLIC_API_URL is not configured');
}

export const API_URL = resolveApiUrl();
