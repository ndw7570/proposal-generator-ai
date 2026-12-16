import type { AnalysisReport, CheckResponse, FetchResult, NoticeDetail, NoticeList, Review } from '../types';
import { mockChecks, mockNotices, mockReport, mockReviewModels, mockTotal } from './fixtures';

const saved = new Set(mockNotices.filter((n) => n.저장됨).map((n) => n.공고ID));
const results = new Map<string, AnalysisReport>([['PBLN_MOCK_0001', mockReport]]);

function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener('abort', () => {
      clearTimeout(timer);
      reject(new DOMException('aborted', 'AbortError'));
    });
  });
}

function savedFiles(id: string): string[] {
  const found = mockNotices.find((n) => n.공고ID === id);
  return saved.has(id) && found ? found.파일.map((f) => f.이름) : [];
}

function route(method: string, url: URL): unknown {
  const path = url.pathname;
  const parts = path.split('/').filter(Boolean);

  if (method === 'GET' && path === '/api/notices') {
    const q = url.searchParams.get('q') ?? '';
    const field = url.searchParams.get('field') ?? '';
    const shown = mockNotices
      .filter((n) => !q || n.공고명.includes(q) || n.소관기관.includes(q))
      .filter((n) => !field || n.중분류 === field)
      .map((n) => ({ ...n, 저장됨: saved.has(n.공고ID) }));
    return { 전체: mockTotal, 공고: shown } satisfies NoticeList;
  }

  if (method === 'GET' && path === '/api/review-models') return { 모델: mockReviewModels };

  if (parts[0] === 'api' && parts[1] === 'notices' && parts[2]) {
    const id = decodeURIComponent(parts[2]);
    const action = parts[3];
    if (method === 'GET' && !action) {
      const found = mockNotices.find((n) => n.공고ID === id) ?? null;
      return { 공고: found, 저장파일: savedFiles(id), 결과: results.get(id) ?? null } satisfies NoticeDetail;
    }
    if (method === 'POST' && action === 'fetch') {
      saved.add(id);
      return { 저장: savedFiles(id), 실패: [] } satisfies FetchResult;
    }
    if (method === 'POST' && action === 'analyze') {
      if (!saved.has(id)) throw new Error('저장된 공고문이 없습니다. 먼저 [가져오기]를 눌러 주세요');
      results.set(id, mockReport);
      return mockReport;
    }
    if (method === 'POST' && action === 'check') {
      if (!results.has(id)) throw new Error('검토할 채점표가 없습니다. 먼저 [채점표 분석하기]를 눌러 주세요');
      return { 검토: mockChecks, 초: 4.2 } satisfies CheckResponse;
    }
    if (method === 'POST' && action === 'review') {
      const index = Number(url.searchParams.get('index'));
      const model = url.searchParams.get('model') ?? mockReviewModels[0];
      const review: Review =
        index === 0
          ? { 판정: '일치', 문제: [], 모델: model, 초: 11.3 }
          : { 판정: '불일치', 문제: ['「실증 목표의 타당성」 배점 40점이 원문 35점과 다릅니다'], 모델: model, 초: 12.8 };
      return review;
    }
  }

  if (method === 'POST' && path === '/api/analyze') return mockReport;
  if (method === 'POST' && path === '/api/check') return { 검토: mockChecks, 초: 3.9 } satisfies CheckResponse;

  throw new Error(`예시 데이터가 없는 요청입니다: ${method} ${path}`);
}

export async function mockRequest<T>(method: string, path: string, _body?: BodyInit, signal?: AbortSignal): Promise<T> {
  await delay(method === 'POST' ? 700 : 250, signal);
  return route(method, new URL(path, 'http://mock.local')) as T;
}
