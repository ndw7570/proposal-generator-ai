import type { ReactNode } from 'react';
import {
  IxAlert,
  IxBadge,
  IxCard,
  IxDataBar,
  IxDescriptionItem,
  IxDescriptionList,
  IxTree,
  type IxTreeColumnDef,
} from '@interx/react-components';
import type { Check, Review, RubricResult } from '../api/types';
import { VerdictBadge } from './VerdictBadge';

interface RubricRow {
  key: string;
  parentKey: string | null;
  이름: string;
  배점: number | null;
  분량비율: number | null;
  방식: string;
  척도: string;
  검토확률: number | null;
  의심: boolean;
}

function rowsOf(result: RubricResult, check: Check | undefined): RubricRow[] {
  return result.채점표.항목.flatMap((item, i) => {
    const itemCheck = check?.항목.find((c) => c.대항목 === item.대항목);
    const parent: RubricRow = {
      key: `i${i}`,
      parentKey: null,
      이름: item.대항목,
      배점: item.배점,
      분량비율: item.분량비율,
      방식: [item.방식, item.표준분류].filter(Boolean).join(' · '),
      척도: '',
      검토확률: itemCheck?.확률 ?? null,
      의심: itemCheck?.의심 ?? false,
    };
    const children = item.세부.map<RubricRow>((detail, j) => ({
      key: `i${i}d${j}`,
      parentKey: `i${i}`,
      이름: detail.내용,
      배점: detail.배점,
      분량비율: detail.분량비율,
      방식: '',
      척도: detail.척도,
      검토확률: null,
      의심: false,
    }));
    return [parent, ...children];
  });
}

function percent(value: number | null): string {
  return value === null ? '' : `${Math.round(value * 100)}%`;
}

const columns: IxTreeColumnDef<RubricRow>[] = [
  { property: '이름', title: '평가 항목', minWidth: '280px' },
  { property: '배점', title: '배점', width: '72px', align: 'right' },
  {
    key: '분량비율',
    title: '분량 비율',
    width: '160px',
    cellTemplate: (row) =>
      row.분량비율 === null ? null : <IxDataBar value={Math.round(row.분량비율 * 100)} text={percent(row.분량비율)} />,
  },
  { property: '방식', title: '방식 · 분류', width: '120px' },
  { property: '척도', title: '척도', width: '120px' },
  {
    key: '검토',
    title: '검토',
    width: '96px',
    align: 'center',
    cellTemplate: (row) =>
      row.검토확률 === null ? null : (
        <IxBadge color={row.의심 ? 'warning' : 'success'} text={percent(row.검토확률)} />
      ),
  },
];

function joined(values: string[]): string {
  return values.length ? values.join(' / ') : '없음';
}

export interface RubricCardProps {
  index: number;
  result: RubricResult;
  check?: Check;
  review?: Review;
  actions?: ReactNode;
}

export function RubricCard({ index, result, check, review, actions }: RubricCardProps) {
  const rubric = result.채점표;
  const title = `채점표 ${index + 1}${rubric.평가단계 ? ` · ${rubric.평가단계}` : ''}`;
  return (
    <IxCard
      title={title}
      titleContent={
        <span className="app-inline">
          <IxBadge color="gray" text={`유형 ${rubric.유형}`} />
          {rubric.총점 !== null && <IxBadge color="information" text={`총점 ${rubric.총점}`} />}
          {check && <VerdictBadge verdict={check.판정} />}
          {review && <VerdictBadge verdict={review.판정} />}
        </span>
      }
      headerActions={actions}
    >
      <div className="app-stack">
        {result.경고.map((warning) => (
          <IxAlert key={warning} variant="warning" message={warning} />
        ))}
        {check?.문제.map((problem) => (
          <IxAlert key={problem} variant="warning" title="결정모델 검토" message={problem} />
        ))}
        {review?.문제.map((problem) => (
          <IxAlert key={problem} variant="danger" title={`LLM 검토 (${review.모델})`} message={problem} />
        ))}
        <IxTree
          items={rowsOf(result, check)}
          keyProperty={(row) => row.key}
          parentKeyProperty={(row) => row.parentKey}
          columns={columns}
          size="small"
          defaultExpanded
          caption={title}
        />
        <IxDescriptionList columns={2} size="small">
          <IxDescriptionItem label="척도" text={rubric.척도 || '없음'} />
          <IxDescriptionItem label="출처" text={`${rubric.출처.파일} - ${rubric.출처.근거 || '위치 없음'}`} />
          <IxDescriptionItem label="정량 기준" text={joined(rubric.정량기준)} span={2} />
          <IxDescriptionItem label="가점" text={joined(rubric.가점)} />
          <IxDescriptionItem label="감점" text={joined(rubric.감점)} />
        </IxDescriptionList>
      </div>
    </IxCard>
  );
}
