import { getJson, postForm, postJson } from './client';
import type {
  AnalysisReport,
  AnalyzeMode,
  CheckResponse,
  FetchResult,
  NoticeDetail,
  NoticeList,
  Review,
} from './types';

export interface NoticeQuery {
  q: string;
  field: string;
  excludeFinance: boolean;
  refresh?: boolean;
}

export function fetchNotices(query: NoticeQuery, signal?: AbortSignal): Promise<NoticeList> {
  const params = new URLSearchParams({
    q: query.q,
    field: query.field,
    exclude_finance: String(query.excludeFinance),
    refresh: String(query.refresh ?? false),
  });
  return getJson<NoticeList>(`/api/notices?${params}`, signal);
}

export function fetchNoticeDetail(id: string, signal?: AbortSignal): Promise<NoticeDetail> {
  return getJson<NoticeDetail>(`/api/notices/${encodeURIComponent(id)}`, signal);
}

export function savedFileUrl(id: string, name: string, download = false): string {
  const params = download ? '?download=true' : '';
  return `/api/notices/${encodeURIComponent(id)}/files/${encodeURIComponent(name)}${params}`;
}

export function fetchNoticeFiles(id: string): Promise<FetchResult> {
  return postJson<FetchResult>(`/api/notices/${encodeURIComponent(id)}/fetch`);
}

function modeParams(mode: AnalyzeMode, model: string | null): string {
  const params = new URLSearchParams({ mode });
  if (mode === 'llm' && model) params.set('model', model);
  return params.toString();
}

export function analyzeNotice(id: string, mode: AnalyzeMode, model: string | null): Promise<AnalysisReport> {
  return postJson<AnalysisReport>(`/api/notices/${encodeURIComponent(id)}/analyze?${modeParams(mode, model)}`);
}

export function checkNotice(id: string): Promise<CheckResponse> {
  return postJson<CheckResponse>(`/api/notices/${encodeURIComponent(id)}/check`);
}

export function reviewRubric(id: string, index: number, model: string): Promise<Review> {
  const params = new URLSearchParams({ index: String(index), model });
  return postJson<Review>(`/api/notices/${encodeURIComponent(id)}/review?${params}`);
}

export async function fetchReviewModels(): Promise<string[]> {
  const result = await getJson<{ 모델: string[] }>('/api/review-models');
  return result.모델;
}

export function analyzeUpload(files: File[], mode: AnalyzeMode, model: string | null): Promise<AnalysisReport> {
  const form = new FormData();
  for (const file of files) form.append('files', file);
  return postForm<AnalysisReport>(`/api/analyze?${modeParams(mode, model)}`, form);
}

export function checkUpload(files: File[], report: AnalysisReport): Promise<CheckResponse> {
  const form = new FormData();
  for (const file of files) form.append('files', file);
  form.append('report', JSON.stringify(report));
  return postForm<CheckResponse>('/api/check', form);
}
