import { deleteJson, getJson, sendJson } from './client';
import type { CriteriaRequirement } from './types';

export interface CardState {
  고친칸: string[];
  충돌: Record<string, unknown>;
}

export interface LinkedCase {
  id: string;
  추정: boolean;
}

export interface CaseCardView {
  id: string;
  편집: CardState;
  종류: '실적' | '사례';
  주장: string;
  출처: string;
  효과수치: string;
  연도: number | null;
  상태: string;
  고객: string;
  실명허락: '예' | '아니오' | '모름';
  산업: string;
  공정: string[];
  문제유형: string[];
  확인상태: string;
  확인사유: string[];
  초안문장: string;
  초안효과: string;
}

export interface ProductCardView {
  id: string;
  편집: CardState;
  대표이름: string;
  한줄설명: string;
  출처: string;
  문제유형: string[];
  출시: string;
  제품수치: string;
  연결사례: LinkedCase[];
  확인상태: string;
  구분명: string;
}

export interface EvidenceCards {
  cases: CaseCardView[];
  products: ProductCardView[];
}

export interface EvidenceProject {
  고객: string;
  산업: string;
  공정: string[];
}

export interface RequirementSetting {
  근거없음: boolean;
  문제유형: string[];
}

export interface EvidencePin {
  R: string;
  card_id: string;
  가리기: boolean;
}

export interface EvidenceRequirement {
  요구: CriteriaRequirement;
  설정: RequirementSetting;
  고정: EvidencePin[];
}

export interface EvidenceCandidate {
  id: string;
  kind: '사례' | '실적' | '제품';
  score: number;
  reasons: string[];
}

export interface EvidenceCandidates {
  추천: EvidenceCandidate[];
  전체: EvidenceCandidate[];
}

function base(noticeId: string, scope: string): string {
  return `/api/evidence/${encodeURIComponent(noticeId)}/${encodeURIComponent(scope)}`;
}

export function fetchEvidenceCards(): Promise<EvidenceCards> {
  return getJson<EvidenceCards>('/api/evidence/cards');
}

export function fetchProject(noticeId: string, scope: string): Promise<EvidenceProject> {
  return getJson<EvidenceProject>(`${base(noticeId, scope)}/project`);
}

export function saveProject(noticeId: string, scope: string, project: EvidenceProject): Promise<EvidenceProject> {
  return sendJson<EvidenceProject>('PUT', `${base(noticeId, scope)}/project`, project);
}

export function fetchEvidenceRequirements(noticeId: string, scope: string): Promise<EvidenceRequirement[]> {
  return getJson<EvidenceRequirement[]>(`${base(noticeId, scope)}/requirements`);
}

export function saveRequirementSetting(noticeId: string, scope: string, R: string, setting: RequirementSetting): Promise<RequirementSetting> {
  return sendJson<RequirementSetting>('PUT', `${base(noticeId, scope)}/requirements/${encodeURIComponent(R)}`, setting);
}

export function fetchCandidates(noticeId: string, scope: string, R: string): Promise<EvidenceCandidates> {
  return getJson<EvidenceCandidates>(`${base(noticeId, scope)}/candidates?R=${encodeURIComponent(R)}`);
}

export function pinCard(noticeId: string, scope: string, R: string, cardId: string): Promise<EvidencePin[]> {
  return sendJson<EvidencePin[]>('POST', `${base(noticeId, scope)}/pins`, { R, card_id: cardId });
}

export function unpinCard(noticeId: string, scope: string, R: string, cardId: string): Promise<EvidencePin[]> {
  return deleteJson<EvidencePin[]>(`${base(noticeId, scope)}/pins?R=${encodeURIComponent(R)}&card_id=${encodeURIComponent(cardId)}`);
}

export function fetchEvidenceExit(noticeId: string, scope: string): Promise<string[]> {
  return getJson<string[]>(`${base(noticeId, scope)}/exit`);
}

export function editCard(cardId: string, changes: Record<string, unknown>): Promise<CardState> {
  return sendJson<CardState>('PATCH', `/api/evidence/cards/${encodeURIComponent(cardId)}`, changes);
}

export function resolveConflict(cardId: string, field: string, takeNew: boolean): Promise<CardState> {
  return sendJson<CardState>('POST', `/api/evidence/cards/${encodeURIComponent(cardId)}/conflicts/${encodeURIComponent(field)}`, { take_new: takeNew });
}
