import { mockRequest } from './mock/server';

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export const isMock = import.meta.env.VITE_MOCK === '1';

async function readError(path: string, response: Response): Promise<ApiError> {
  const text = await response.text();
  let detail = text;
  try {
    const parsed = JSON.parse(text) as { detail?: unknown };
    if (typeof parsed.detail === 'string') detail = parsed.detail;
  } catch {
    detail = text;
  }
  return new ApiError(response.status, detail || `${path} 요청 실패 (${response.status})`);
}

async function request<T>(method: 'GET' | 'POST', path: string, body?: BodyInit, signal?: AbortSignal): Promise<T> {
  if (isMock) return mockRequest<T>(method, path, body, signal);
  const response = await fetch(path, { method, body, signal, headers: { Accept: 'application/json' } });
  if (!response.ok) throw await readError(path, response);
  return (await response.json()) as T;
}

export function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>('GET', path, undefined, signal);
}

export function postJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>('POST', path, undefined, signal);
}

export function postForm<T>(path: string, form: FormData, signal?: AbortSignal): Promise<T> {
  return request<T>('POST', path, form, signal);
}

export function errorMessage(reason: unknown): string {
  return reason instanceof Error ? reason.message : String(reason);
}
