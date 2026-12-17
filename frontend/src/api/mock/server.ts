import type { AnalysisReport, CheckResponse, Criteria, FetchResult, NoticeDetail, NoticeList, Review } from '../types';
import {
  MOCK_CRITERIA_NOTICE_ID,
  MOCK_CRITERIA_SCOPE,
  buildMockCriteria,
  mockChecks,
  mockNotices,
  mockReport,
  mockReviewModels,
  mockTotal,
} from './fixtures';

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

const criteriaVersions = new Map<string, Criteria[]>([
  [`${MOCK_CRITERIA_NOTICE_ID}|${MOCK_CRITERIA_SCOPE}`, [buildMockCriteria(MOCK_CRITERIA_NOTICE_ID, MOCK_CRITERIA_SCOPE, 1)]],
]);

function criteriaKey(id: string, scope: string): string {
  return `${id}|${scope}`;
}

function latestCriteria(id: string, scope: string): Criteria {
  const versions = criteriaVersions.get(criteriaKey(id, scope));
  if (!versions?.length) throw new Error('저장된 기준표가 없습니다');
  return versions[versions.length - 1];
}

const highestUsed = new Map<string, number>();

function numberValue(번호: string): number {
  if (!/^R(\d{2}|[1-9]\d{2,})$/.test(번호)) throw new Error(`요구 문장 번호 형식이 틀렸다(R01, R100 형식): '${번호}'`);
  return Number(번호.slice(1));
}

function formatNumber(n: number): string {
  return `R${String(n).padStart(2, '0')}`;
}

function highestOf(key: string): number {
  const stored = (criteriaVersions.get(key) ?? []).flatMap((v) => v.요구.map((r) => numberValue(r.번호)));
  return Math.max(highestUsed.get(key) ?? 0, 0, ...stored);
}

function reserve(key: string, c: Criteria) {
  highestUsed.set(key, Math.max(highestOf(key), 0, ...c.요구.map((r) => numberValue(r.번호))));
}

function checkNumbers(previous: Criteria | undefined, incoming: Criteria, highest: number) {
  const numbers = incoming.요구.map((r) => r.번호);
  numbers.forEach(numberValue);
  const duplicated = [...new Set(numbers.filter((n, i) => numbers.indexOf(n) !== i))].sort();
  if (duplicated.length) throw new Error(`요구 문장 번호가 겹친다: ${duplicated.join(', ')}`);
  const old = previous?.요구.map((r) => r.번호) ?? [];
  const missing = old.filter((n) => !numbers.includes(n));
  if (missing.length) throw new Error(`이전 판의 요구 문장 번호가 빠졌다(지우려면 삭제 표시): ${missing.join(', ')}`);
  if (numbers.filter((n) => old.includes(n)).join() !== old.join()) throw new Error('이전 요구 문장 번호의 순서가 바뀌었다');
  const reused = numbers.filter((n) => !old.includes(n) && numberValue(n) <= highest);
  if (reused.length) throw new Error(`새 요구 문장 번호는 ${formatNumber(highest)} 보다 커야 한다: ${reused.join(', ')}`);
}

function checkScope(scope: string): string {
  const stripped = scope.trim();
  if (!stripped) throw new Error('신청 범위가 비어 있습니다');
  if (stripped === '.' || stripped === '..') throw new Error('신청 범위로 . 이나 .. 은 쓸 수 없습니다');
  if (stripped.includes('/')) throw new Error('신청 범위에는 / 를 쓸 수 없습니다');
  return stripped;
}

function isDate(text: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const parsed = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === text;
}

function exitFailures(c: Criteria): string[] {
  const failures: string[] = [];
  if (!c.범위.trim()) failures.push('신청 범위가 비어 있다');
  if (!c.유형) failures.push('공고 유형이 비어 있다');
  const total = c.항목.reduce((sum, i) => sum + (i.배점 ?? 0), 0);
  if (Math.abs(total - 100) > 0.05) failures.push(`배점 합계가 100이 아니다 (${total})`);
  const live = c.요구.filter((r) => !r.삭제);
  const noOwner = live.filter((r) => r.담당 === '기타').map((r) => r.번호);
  if (noOwner.length) failures.push(`담당 항목이 없는 요구 문장: ${noOwner.join(', ')}`);
  const noSource = live.filter((r) => !r.출처.trim()).map((r) => r.번호);
  if (noSource.length) failures.push(`출처가 없는 요구 문장: ${noSource.join(', ')}`);
  const noGateSource = c.관문.filter((g) => !g.출처.trim()).map((g) => g.id);
  if (noGateSource.length) failures.push(`출처가 없는 관문: ${noGateSource.join(', ')}`);
  const names = ['분량한도', '지원한도', '부담비율', '사업기간'] as const;
  const emptyLimits = names.filter((n) => c.한도[n].값 === null && !c.한도[n].공고에없음);
  if (emptyLimits.length) failures.push(`값이 없는 한도: ${emptyLimits.join(', ')}`);
  const unsourcedLimits = names.filter((n) => c.한도[n].값 !== null && !c.한도[n].출처.trim());
  if (unsourcedLimits.length) failures.push(`출처가 없는 한도 값: ${unsourcedLimits.join(', ')}`);
  return failures;
}

function readBody<T>(body?: BodyInit): T {
  if (typeof body !== 'string') throw new Error('요청 본문이 없습니다');
  return JSON.parse(body) as T;
}

function criteriaRoute(method: string, parts: string[], body?: BodyInit): unknown {
  const id = decodeURIComponent(parts[2] ?? '');
  const scope = parts[3] ? decodeURIComponent(parts[3]) : '';
  const action = parts[4];

  if (method === 'POST' && parts[2] === 'draft') {
    const request = readBody<{ 공고ID: string; 범위: string; overwrite?: boolean }>(body);
    const target = checkScope(request.범위);
    const key = criteriaKey(request.공고ID, target);
    const versions = criteriaVersions.get(key) ?? [];
    const latest = versions[versions.length - 1];
    if (latest && !request.overwrite) throw new Error('이미 기준표가 있습니다. 덮어쓰려면 overwrite=true');
    const start = highestOf(key);
    const built = buildMockCriteria(request.공고ID, target, 1);
    const drafted: Criteria = { ...built, 요구: built.요구.map((r, i) => ({ ...r, 번호: formatNumber(start + i + 1) })) };
    const created: Criteria =
      latest === undefined ? drafted : { ...drafted, 판: latest.상태 === '확정' ? latest.판 + 1 : latest.판 };
    criteriaVersions.set(key, latest?.상태 === '초안' ? [...versions.slice(0, -1), created] : [...versions, created]);
    reserve(key, created);
    return created;
  }
  if (method === 'GET' && !scope) {
    const scopes = [...criteriaVersions.keys()].filter((k) => k.startsWith(`${id}|`)).map((k) => k.slice(id.length + 1));
    return { 범위들: scopes };
  }
  if (method === 'GET' && !action) return latestCriteria(id, scope);
  if (method === 'GET' && action === 'exit') return { failures: exitFailures(latestCriteria(id, scope)) };
  if (method === 'PUT' && !action) {
    const incoming = readBody<Criteria>(body);
    if (checkScope(scope) !== scope) throw new Error('신청 범위 앞뒤에 공백을 둘 수 없습니다');
    if (incoming.공고ID !== id || incoming.범위 !== scope) throw new Error('경로와 본문의 공고ID · 범위가 다릅니다');
    const gateIds = incoming.관문.map((g) => g.id);
    if (new Set(gateIds).size !== gateIds.length) throw new Error('관문 id 가 겹친다');
    const key = criteriaKey(id, scope);
    const versions = criteriaVersions.get(key) ?? [];
    const latest = versions[versions.length - 1];
    checkNumbers(latest, incoming, highestOf(key));
    if (latest?.상태 === '확정') {
      const next: Criteria = { ...incoming, 판: latest.판 + 1, 상태: '초안', 확정일: '', 확정자: '' };
      criteriaVersions.set(key, [...versions, next]);
      reserve(key, next);
      return next;
    }
    const updated: Criteria = { ...incoming, 판: latest?.판 ?? 1, 상태: '초안' };
    criteriaVersions.set(key, [...versions.slice(0, -1), updated]);
    reserve(key, updated);
    return updated;
  }
  if (method === 'POST' && action === 'confirm') {
    const current = latestCriteria(id, scope);
    const request = readBody<{ 확정자: string; 확정일: string }>(body);
    if (current.상태 === '확정') throw new Error('이미 확정된 판이다');
    if (!isDate(request.확정일)) throw new Error('확정일이 YYYY-MM-DD 날짜가 아니다');
    const failures = exitFailures(current);
    if (!request.확정자.trim()) failures.push('확정한 사람이 비어 있다');
    if (failures.length) throw new Error(failures.join(' / '));
    const confirmed: Criteria = { ...current, 상태: '확정', 확정자: request.확정자, 확정일: request.확정일 };
    const versions = criteriaVersions.get(criteriaKey(id, scope)) ?? [];
    criteriaVersions.set(criteriaKey(id, scope), [...versions.slice(0, -1), confirmed]);
    return confirmed;
  }
  throw new Error(`예시 데이터가 없는 요청입니다: ${method} ${parts.join('/')}`);
}

function route(method: string, url: URL, body?: BodyInit): unknown {
  const path = url.pathname;
  const parts = path.split('/').filter(Boolean);

  if (parts[0] === 'api' && parts[1] === 'criteria') return criteriaRoute(method, parts, body);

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

export async function mockRequest<T>(method: string, path: string, body?: BodyInit, signal?: AbortSignal): Promise<T> {
  await delay(method === 'GET' ? 250 : 700, signal);
  return route(method, new URL(path, 'http://mock.local'), body) as T;
}
