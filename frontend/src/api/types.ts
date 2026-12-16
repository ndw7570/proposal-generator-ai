export interface RemoteFile {
  이름: string;
  주소: string;
  구분: '공고문' | '첨부';
}

export interface Notice {
  공고ID: string;
  공고명: string;
  대분류: string;
  중분류: string;
  대상: string;
  소관기관: string;
  수행기관: string;
  신청기간: string;
  등록일: string;
  상세링크: string;
  요약: string;
  파일: RemoteFile[];
}

export interface ListedNotice extends Notice {
  저장됨: boolean;
}

export interface NoticeList {
  전체: number;
  공고: ListedNotice[];
}

export type RubricType = 'A' | 'B' | 'C' | 'D' | 'E' | '판정실패';

export interface RubricDetail {
  내용: string;
  배점: number | null;
  척도: string;
  분량비율: number | null;
}

export interface RubricItem {
  대항목: string;
  배점: number | null;
  방식: string;
  표준분류: string;
  분량비율: number | null;
  세부: RubricDetail[];
}

export interface Rubric {
  유형: RubricType;
  평가단계: string;
  총점: number | null;
  항목: RubricItem[];
  척도: string;
  정량기준: string[];
  가점: string[];
  감점: string[];
  출처: { 파일: string; 근거: string };
}

export interface FileStatus {
  파일: string;
  상태: string;
  후보수: number;
}

export interface RubricResult {
  채점표: Rubric;
  경고: string[];
}

export interface AnalysisReport {
  파일들: FileStatus[];
  결과: RubricResult[];
}

export interface NoticeDetail {
  공고: Notice | null;
  저장파일: string[];
  결과: AnalysisReport | null;
}

export interface FetchResult {
  저장: string[];
  실패: [string, string][];
}

export interface ItemCheck {
  대항목: string;
  배점: number | null;
  확률: number;
  의심: boolean;
}

export interface Check {
  판정: '확인' | '의심' | '판정실패';
  항목: ItemCheck[];
  문제: string[];
}

export interface CheckResponse {
  검토: Check[];
  초: number;
}

export interface Review {
  판정: '일치' | '불일치' | '판정실패';
  문제: string[];
  모델: string;
  초: number;
}

export type AnalyzeMode = 'rule' | 'llm';
