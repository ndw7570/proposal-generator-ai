import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router';
import { IxAlert, IxBadge, IxButton, IxCard, IxSpinner } from '@interx/react-components';
import { fetchEvidenceExit } from '../../api/evidence';
import type { StepProps } from './types';

export function EvidenceStep({ noticeId, scope, onError }: StepProps) {
  const navigate = useNavigate();
  const [failures, setFailures] = useState<string[] | null>(null);

  useEffect(() => {
    fetchEvidenceExit(noticeId, scope).then(setFailures).catch(onError);
  }, [noticeId, scope, onError]);

  if (!failures) return <IxSpinner text="불러오는 중" />;

  return (
    <IxCard
      title="4단계 자사 근거"
      titleContent={<IxBadge color={failures.length ? 'danger' : 'success'} text={failures.length ? `${failures.length}건 남음` : '끝 기준 통과'} />}
      headerActions={
        <IxButton
          variant="primary"
          size="xsmall"
          icon="arrow-right"
          text="자사 근거 화면 열기"
          onClick={() => navigate(`/plans/evidence/${encodeURIComponent(noticeId)}/${encodeURIComponent(scope)}`)}
        />
      }
    >
      <div className="app-stack">
        <p className="app-text">요구 문장마다 근거 카드를 고정하거나 「근거 없음」으로 표시합니다. 고정한 카드만 초안에 들어갑니다.</p>
        {failures.map((failure) => (
          <IxAlert key={failure} variant="warning" message={failure} />
        ))}
      </div>
    </IxCard>
  );
}
