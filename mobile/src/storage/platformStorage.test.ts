import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

import {
  clearAuthToken,
  getAuthToken,
  getPreference,
  setAuthToken,
  setPreference,
} from "./platformStorage";

const originalPlatform = Platform.OS;
const preferenceKey = "talkshield.settings.theme";
const tokenKey = "talkshield.auth.access_token";

function setPlatform(platform: "ios" | "web") {
  Object.defineProperty(Platform, "OS", { configurable: true, value: platform });
}

function installLocalStorage(storage: Storage) {
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    value: storage,
  });
}

function createLocalStorage(): Storage {
  const values = new Map<string, string>();
  return {
    get length() {
      return values.size;
    },
    clear: () => values.clear(),
    getItem: (key) => values.get(key) ?? null,
    key: (index) => Array.from(values.keys())[index] ?? null,
    removeItem: (key) => values.delete(key),
    setItem: (key, value) => values.set(key, String(value)),
  };
}

describe("platform storage", () => {
  beforeEach(async () => {
    setPlatform("web");
    await clearAuthToken(tokenKey);
    jest.clearAllMocks();
  });

  afterEach(() => {
    Object.defineProperty(Platform, "OS", { configurable: true, value: originalPlatform });
    Reflect.deleteProperty(globalThis, "localStorage");
  });

  it("uses browser localStorage for web preferences", async () => {
    const storage = createLocalStorage();
    installLocalStorage(storage);

    await setPreference(preferenceKey, "dark");

    await expect(getPreference(preferenceKey)).resolves.toBe("dark");
    expect(SecureStore.getItemAsync).not.toHaveBeenCalled();
    expect(SecureStore.setItemAsync).not.toHaveBeenCalled();
  });

  it("keeps web authentication tokens in memory only", async () => {
    const storage = createLocalStorage();
    installLocalStorage(storage);

    await setAuthToken(tokenKey, "prototype-token");

    await expect(getAuthToken(tokenKey)).resolves.toBe("prototype-token");
    expect(storage.getItem(tokenKey)).toBeNull();
    expect(SecureStore.setItemAsync).not.toHaveBeenCalled();

    await clearAuthToken(tokenKey);

    await expect(getAuthToken(tokenKey)).resolves.toBeNull();
  });

  it("retains SecureStore for native authentication and preferences", async () => {
    setPlatform("ios");

    await setAuthToken(tokenKey, "native-token");
    await getAuthToken(tokenKey);
    await clearAuthToken(tokenKey);
    await setPreference(preferenceKey, "light");
    await getPreference(preferenceKey);

    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(tokenKey, "native-token");
    expect(SecureStore.getItemAsync).toHaveBeenCalledWith(tokenKey);
    expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith(tokenKey);
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(preferenceKey, "light");
    expect(SecureStore.getItemAsync).toHaveBeenCalledWith(preferenceKey);
  });

  it("does not fail when browser preference storage throws", async () => {
    const storage = createLocalStorage();
    storage.getItem = () => {
      throw new Error("storage unavailable");
    };
    storage.setItem = () => {
      throw new Error("storage unavailable");
    };
    installLocalStorage(storage);
    const warning = jest.spyOn(console, "warn").mockImplementation(() => undefined);

    await expect(getPreference(preferenceKey)).resolves.toBeNull();
    await expect(setPreference(preferenceKey, "dark")).resolves.toBeUndefined();
    expect(warning).toHaveBeenCalledTimes(2);
    warning.mockRestore();
  });

  it("does not fail when browser preference storage is unavailable", async () => {
    const warning = jest.spyOn(console, "warn").mockImplementation(() => undefined);

    await expect(getPreference(preferenceKey)).resolves.toBeNull();
    await expect(setPreference(preferenceKey, "dark")).resolves.toBeUndefined();
    expect(warning).toHaveBeenCalledTimes(2);
    warning.mockRestore();
  });
});
