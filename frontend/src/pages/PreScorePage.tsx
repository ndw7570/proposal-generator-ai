import {
  IxBadge,
  IxCardGrid,
  IxDataBar,
  IxGrid,
  IxKpiCard,
  type IxGridColumnDef,
} from '@interx/react-components';
import { gateResults, linkChecks, scoreItems, type GateResult, type LinkCheck, type ScoreItem } from '../api/planning';
import { PreviewNotice } from '../components/PreviewNotice';
import { VerdictBadge } from '../components/VerdictBadge';

const gateColumns: IxGridColumnDef<GateResult>[] = [
  { property: '관문', title: '관문', width: '72px', align: 'center' },
  { property: '이름', title: '이름', width: '140px' },
  { key: '판정', title: '판정', width: '100px', align: 'center', cellTemplate: (row) => <VerdictBadge verdict={row.판정} /> },
  { property: '근거', title: '근거', minWidth: '260px' },
];

const scoreColumns: IxGridColumnDef<ScoreItem>[] = [
  { property: '항목', title: '항목', minWidth: '200px' },
  {
    key: '구분',
    title: '구분',
    width: '80px',
    align: 'center',
    cellTemplate: (row) => <IxBadge color={row.구분 === '변별' ? 'information' : 'gray'} text={row.구분} />,
  },
  { property: '배점', title: '배점', width: '72px', align: 'right' },
  { property: '점수', title: '점수', width: '72px', align: 'right' },
  {
    key: '득점률',
    title: '득점률',
    width: '160px',
    cellTemplate: (row) => {
      const rate = Math.round((row.점수 / row.배점) * 100);
      return <IxDataBar value={rate} text={`${rate}%`} tone={rate < 60 ? 'warning' : 'information'} />;
    },
  },
  { property: '고칠점', title: '고칠 점', minWidth: '240px' },
];

const linkColumns: IxGridColumnDef<LinkCheck>[] = [
  { property: '연결', title: '연결', width: '100px' },
  { property: '질문', title: '점검 질문', minWidth: '280px' },
  { key: '판정', title: '판정', width: '100px', align: 'center', cellTemplate: (row) => <VerdictBadge verdict={row.판정} /> },
];

export function PreScorePage() {
  const total = scoreItems.reduce((sum, s) => sum + s.점수, 0);
  const failedGates = gateResults.filter((g) => g.판정 !== '통과').length;
  const fixes = scoreItems.filter((s) => s.고칠점).length;
  return (
    <div className="app-stack">
      <PreviewNotice feature="사전 채점(F14, v2 채점 기준)" />
      <div className="app-kpis">
        <IxKpiCard label="가채점 총점" value={String(total)} unit="/ 100" />
        <IxKpiCard label="관문 통과" value={`${gateResults.length - failedGates} / ${gateResults.length}`} tone={failedGates ? 'danger' : 'success'} />
        <IxKpiCard label="고칠 것" value={String(fixes)} unit="건" tone="warning" />
        <IxKpiCard label="연결 점검 미충족" value={String(linkChecks.filter((l) => l.판정 === '미충족').length)} unit="건" />
      </div>
      <IxCardGrid title="관문 (하나라도 실패하면 감점·탈락)">
        <IxGrid items={gateResults} rowKey={(row) => row.key} columns={gateColumns} size="small" caption="관문 판정" />
      </IxCardGrid>
      <IxCardGrid title="항목 점수 (9개 · 100점)">
        <IxGrid items={scoreItems} rowKey={(row) => row.key} columns={scoreColumns} size="small" caption="항목 점수" />
      </IxCardGrid>
      <IxCardGrid title="연결 점검">
        <IxGrid items={linkChecks} rowKey={(row) => row.key} columns={linkColumns} size="small" caption="연결 점검" />
      </IxCardGrid>
    </div>
  );
}
