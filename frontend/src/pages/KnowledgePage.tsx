import { useState } from 'react';
import { IxButton, IxGrid, IxTabCard, type IxGridColumnDef } from '@interx/react-components';
import { knowledgeDocs, outcomes, type KnowledgeDoc, type Outcome } from '../api/planning';
import { PreviewNotice } from '../components/PreviewNotice';
import { VerdictBadge } from '../components/VerdictBadge';

const docColumns: IxGridColumnDef<KnowledgeDoc>[] = [
  { property: '문서명', title: '문서', minWidth: '280px' },
  { property: '종류', title: '종류', width: '130px' },
  { property: '갱신일', title: '갱신일', width: '110px', align: 'center' },
  { key: '상태', title: '상태', width: '100px', align: 'center', cellTemplate: (row) => <VerdictBadge verdict={row.상태} /> },
];

const outcomeColumns: IxGridColumnDef<Outcome>[] = [
  { property: '사업명', title: '사업', minWidth: '280px' },
  { property: '제출일', title: '제출일', width: '110px', align: 'center' },
  { key: '결과', title: '결과', width: '100px', align: 'center', cellTemplate: (row) => <VerdictBadge verdict={row.결과} /> },
  { property: '점수', title: '평가 점수', width: '100px', align: 'right' },
];

export function KnowledgePage() {
  const [tab, setTab] = useState(0);
  return (
    <div className="app-stack">
      <PreviewNotice feature="회사 기준 문서(F6) · 선정 결과 기록(F19)" />
      <IxTabCard
        title="지식 · 기록"
        activeIndex={tab}
        onActiveIndexChange={setTab}
        headerActions={<IxButton variant="primary" size="xsmall" icon="plus" text={tab === 0 ? '문서 등록' : '결과 기록'} />}
        items={[
          {
            title: '회사 기준 문서',
            content: <IxGrid items={knowledgeDocs} rowKey={(row) => row.key} columns={docColumns} size="small" caption="회사 기준 문서" />,
          },
          {
            title: '선정 결과',
            content: <IxGrid items={outcomes} rowKey={(row) => row.key} columns={outcomeColumns} size="small" caption="선정 결과" />,
          },
        ]}
      />
    </div>
  );
}
