import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

let webAuthToken: string | null = null;

function getBrowserStorage(): Storage | null {
  try {
    const storage = globalThis.localStorage;
    if (storage === undefined) {
      console.warn("Browser preference storage is unavailable.");
      return null;
    }
    return storage;
  } catch (error) {
    console.warn("Unable to access browser preference storage.", error);
    return null;
  }
}

export async function getPreference(key: string): Promise<string | null> {
  if (Platform.OS !== "web") return SecureStore.getItemAsync(key);

  const storage = getBrowserStorage();
  if (!storage) return null;
  try {
    return storage.getItem(key);
  } catch (error) {
    console.warn("Unable to read browser preference storage.", error);
    return null;
  }
}

export async function setPreference(key: string, value: string): Promise<void> {
  if (Platform.OS !== "web") {
    await SecureStore.setItemAsync(key, value);
    return;
  }

  const storage = getBrowserStorage();
  if (!storage) return;
  try {
    storage.setItem(key, value);
  } catch (error) {
    console.warn("Unable to write browser preference storage.", error);
  }
}

export async function getAuthToken(key: string): Promise<string | null> {
  if (Platform.OS === "web") return webAuthToken;
  return SecureStore.getItemAsync(key);
}

export async function setAuthToken(key: string, token: string): Promise<void> {
  if (Platform.OS === "web") {
    webAuthToken = token;
    return;
  }
  await SecureStore.setItemAsync(key, token);
}

export async function clearAuthToken(key: string): Promise<void> {
  if (Platform.OS === "web") {
    webAuthToken = null;
    return;
  }
  await SecureStore.deleteItemAsync(key);
}
