import { Platform } from "react-native";

export const API_URL = process.env.EXPO_PUBLIC_API_URL as string;

export const usesNativeTabs = Platform.OS === "ios" && parseInt(String(Platform.Version), 10) >= 26;
