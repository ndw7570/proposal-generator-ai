import { getJson, sendJson } from './client';
import type { Criteria, CriteriaExit } from './types';

function scopePath(noticeId: string, scope: string): string {
  return `/api/criteria/${encodeURIComponent(noticeId)}/${encodeURIComponent(scope)}`;
}

export async function fetchScopes(noticeId: string): Promise<string[]> {
  const result = await getJson<{ 범위들: string[] }>(`/api/criteria/${encodeURIComponent(noticeId)}`);
  return result.범위들;
}

export function draftCriteria(noticeId: string, scope: string, overwrite: boolean): Promise<Criteria> {
  return sendJson<Criteria>('POST', '/api/criteria/draft', { 공고ID: noticeId, 범위: scope, overwrite });
}

export function fetchCriteria(noticeId: string, scope: string): Promise<Criteria> {
  return getJson<Criteria>(scopePath(noticeId, scope));
}

export function saveCriteria(criteria: Criteria): Promise<Criteria> {
  return sendJson<Criteria>('PUT', scopePath(criteria.공고ID, criteria.범위), criteria);
}

export function confirmCriteria(noticeId: string, scope: string, confirmer: string, confirmedOn: string): Promise<Criteria> {
  return sendJson<Criteria>('POST', `${scopePath(noticeId, scope)}/confirm`, { 확정자: confirmer, 확정일: confirmedOn });
}

export async function fetchExit(noticeId: string, scope: string): Promise<string[]> {
  const result = await getJson<CriteriaExit>(`${scopePath(noticeId, scope)}/exit`);
  return result.failures;
}
