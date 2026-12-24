import { useEffect, useState } from 'react';
import { IxAlert, IxBadge, IxButton, IxCardGrid, IxGrid, IxSpinner, type IxGridColumnDef } from '@interx/react-components';
import { exportUrl, fetchReview, type ReviewItem } from '../../api/writing';
import type { StepProps } from './types';

const CHECK_NAMES: Record<string, string> = {
  '7-11': 'NEEDS DATA',
  '7-12': '근거 번호 · 인용',
  '7-19': '사업 구상 밖 실행',
  '7-20': '실행 항목 수행기관',
  '7-23': '내부 표시',
};

export function CheckStep({ noticeId, scope, onError }: StepProps) {
  const [items, setItems] = useState<ReviewItem[] | null>(null);

  useEffect(() => {
    fetchReview(noticeId, scope).then(setItems).catch(onError);
  }, [noticeId, scope, onError]);

  if (!items) return <IxSpinner text="점검 중" />;

  const columns: IxGridColumnDef<ReviewItem & { key: string }>[] = [
    { key: '섹션', title: '섹션', width: '72px', cellTemplate: (row) => row.섹션 || '전체' },
    { key: 'code', title: '점검', width: '200px', cellTemplate: (row) => `${row.code} ${CHECK_NAMES[row.code] ?? ''}` },
    { key: 'line', title: '줄', width: '64px', align: 'right', cellTemplate: (row) => (row.line ? String(row.line) : '-') },
    { key: 'message', property: 'message', title: '내용' },
  ];

  return (
    <div className="app-stack">
      <IxCardGrid
        title="7단계 최소 점검"
        titleContent={<IxBadge color={items.length ? 'warning' : 'success'} text={items.length ? `경고 ${items.length}` : '경고 없음'} />}
        customActions={
          <IxButton variant="primary" size="xsmall" icon="download" text="md 내보내기" onClick={() => window.location.assign(exportUrl(noticeId, scope))} />
        }
        footer={
          <span className="app-text">
            이번 점검은 7-11 · 7-12 · 7-19 · 7-20 · 7-23 다섯 가지이고 모두 경고입니다. 나머지 7단계 점검과 사람 판정 기록은 다음 범위입니다.
          </span>
        }
      >
        <IxGrid caption="점검 결과" items={items.map((item, i) => ({ ...item, key: String(i) }))} rowKey={(row) => row.key} columns={columns} />
      </IxCardGrid>
      <IxAlert variant="warning" message="밖으로 내기 전에 기밀 · 개인정보가 들어 있는지 확인하세요" />
    </div>
  );
}
