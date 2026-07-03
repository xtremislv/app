import axios from "axios";

const API_TIMEOUT_MS = 3 * 60 * 1000; // 3 minutes — vision + optional video download can take a while

const BACKEND = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND}/api`;

export const api = axios.create({
  baseURL: API,
  timeout: API_TIMEOUT_MS,
  headers: { "Content-Type": "application/json" },
});

export async function analyze(payload) {
  const { data } = await api.post("/analyze", payload);
  return data;
}

export async function listAnalyses() {
  const { data } = await api.get("/analyses");
  return data;
}

export async function getAnalysis(id) {
  const { data } = await api.get(`/analyses/${id}`);
  return data;
}

export async function deleteAnalysis(id) {
  const { data } = await api.delete(`/analyses/${id}`);
  return data;
}

export async function detectRegion() {
  try {
    const { data } = await api.get("/health/region");
    return data.region || "GLOBAL";
  } catch {
    return "GLOBAL";
  }
}

export async function getKeySettings() {
  const { data } = await api.get("/settings/keys");
  return data;
}

export async function setKey(provider, key) {
  const { data } = await api.post("/settings/keys", { provider, key });
  return data;
}

// Convert a File to base64 (stripped prefix)
export function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const s = reader.result;
      const idx = s.indexOf(",");
      resolve(idx >= 0 ? s.slice(idx + 1) : s);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
