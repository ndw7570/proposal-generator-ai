import { deleteJson, getJson, postForm, postJson, sendJson } from './client';

export type ItemCode = 'S1' | 'S2' | 'S3' | 'S4' | 'S5' | 'S6' | 'S7' | 'S8' | 'S9';
export type LedgerKind = '현황' | '계획' | '목표';
export type LedgerStatus = '확인됨' | 'AI 추출 · 미확인' | 'NEEDS DATA' | '충돌';

export interface WritingProject {
  공고ID: string;
  범위: string;
  기준표상태: string;
  목차상태: string;
}

export interface Section {
  번호: string;
  제목: string;
  주S: ItemCode;
  부S: ItemCode[];
  요구: string[];
  쪽수: number | null;
  필수요소: string[];
}

export interface Toc {
  공고ID: string;
  범위: string;
  기준표판: number;
  섹션: Section[];
  자리없는요구봤음: boolean;
  상태: '초안' | '확정';
  확정자: string;
  확정일: string;
}

export interface TocView {
  목차: Toc;
  저장됨: boolean;
  자리없는요구: string[];
  실패: string[];
  다시확인: boolean;
}

export interface LedgerRow {
  id: string;
  종류: LedgerKind;
  구분: string;
  이름: string;
  값: string;
  단위: string;
  뜻: string;
  수행기관: string;
  연차: string;
  섹션: string;
  출처: string;
  원문: string;
  상태: LedgerStatus;
  확인자: string;
  확인일: string;
}

export interface LedgerView {
  줄: LedgerRow[];
  실패: string[];
}

export interface SectionDraft {
  섹션: string;
  본문: string;
  잠금: boolean;
  고친사람: string;
  생성시각: string;
  제외: Record<string, string>;
  다시확인: boolean;
}

export interface DraftsView {
  섹션: { 섹션: Section; 초안: SectionDraft | null }[];
  열림실패: string[];
}

export interface ReviewItem {
  섹션: string;
  code: string;
  line: number;
  message: string;
}

export interface PreviewSection {
  섹션: string;
  제목: string;
  본문: string;
  NEEDS_DATA: number;
  미확인값: number;
  AI기본값: number;
}

export interface Preview {
  만든시각: string;
  상태: '진행 중' | '완료' | '실패';
  오류: string;
  전체섹션: number;
  섹션: PreviewSection[];
  표시: '미확인 초안';
}

const base = (noticeId: string, scope: string) => `/api/writing/${encodeURIComponent(noticeId)}/${encodeURIComponent(scope)}`;

export const fetchWritingProjects = () => getJson<WritingProject[]>('/api/writing/projects');
export const fetchToc = (n: string, s: string) => getJson<TocView>(`${base(n, s)}/toc`);
export const saveToc = (n: string, s: string, toc: Toc) => sendJson<TocView>('POST', `${base(n, s)}/toc`, toc);
export const confirmToc = (n: string, s: string, 이름: string) => sendJson<TocView>('POST', `${base(n, s)}/toc/confirm`, { 이름 });
export const fetchLedger = (n: string, s: string) => getJson<LedgerView>(`${base(n, s)}/ledger`);

export function uploadLedgerFiles(n: string, s: string, 종류: '현황' | '계획', files: File[]): Promise<LedgerView> {
  const form = new FormData();
  for (const file of files) form.append('files', file);
  return postForm<LedgerView>(`${base(n, s)}/ledger/files?종류=${encodeURIComponent(종류)}`, form);
}

export const addLedgerRow = (n: string, s: string, row: Partial<LedgerRow> & { 입력자: string }) =>
  sendJson<LedgerView>('POST', `${base(n, s)}/ledger/rows`, row);
export const deleteLedgerRow = (n: string, s: string, id: string) => deleteJson<LedgerView>(`${base(n, s)}/ledger/rows/${encodeURIComponent(id)}`);
export const confirmLedgerRow = (n: string, s: string, id: string, 이름: string) =>
  sendJson<LedgerView>('POST', `${base(n, s)}/ledger/rows/${encodeURIComponent(id)}/confirm`, { 이름 });
export const fetchDrafts = (n: string, s: string) => getJson<DraftsView>(`${base(n, s)}/drafts`);
export const generateDraft = (n: string, s: string, section: string) => postJson<SectionDraft>(`${base(n, s)}/drafts/${encodeURIComponent(section)}/generate`);
export const saveDraft = (n: string, s: string, section: string, 본문: string, 고친사람: string) =>
  sendJson<SectionDraft>('PUT', `${base(n, s)}/drafts/${encodeURIComponent(section)}`, { 본문, 고친사람 });
export const unlockDraft = (n: string, s: string, section: string) => postJson<SectionDraft>(`${base(n, s)}/drafts/${encodeURIComponent(section)}/unlock`);
export const fetchReview = (n: string, s: string) => getJson<ReviewItem[]>(`${base(n, s)}/review`);
export const exportUrl = (n: string, s: string) => `${base(n, s)}/export.md`;
export const startPreview = (n: string, s: string) => postJson<Preview>(`${base(n, s)}/preview`);
export const fetchPreview = (n: string, s: string) => getJson<Preview>(`${base(n, s)}/preview`);
