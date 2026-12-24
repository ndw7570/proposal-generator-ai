import { useEffect, useState } from 'react';
import { IxAlert, IxBadge, IxButton, IxCard, IxProgress, IxSpinner } from '@interx/react-components';
import { ApiError } from '../../api/client';
import { fetchPreview, startPreview, type Preview } from '../../api/writing';
import type { StepProps } from './types';

const POLL_MS = 5000;

export function PreviewStep({ noticeId, scope, onError }: StepProps) {
  const [preview, setPreview] = useState<Preview | null>(null);
  const [loaded, setLoaded] = useState(false);
  const running = preview?.상태 === '진행 중';

  useEffect(() => {
    fetchPreview(noticeId, scope)
      .then(setPreview)
      .catch((reason) => {
        if (!(reason instanceof ApiError && reason.status === 404)) onError(reason);
      })
      .finally(() => setLoaded(true));
  }, [noticeId, scope, onError]);

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => {
      fetchPreview(noticeId, scope).then(setPreview).catch(onError);
    }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, noticeId, scope, onError]);

  async function start() {
    try {
      setPreview(await startPreview(noticeId, scope));
      onError(null);
    } catch (reason) {
      onError(reason);
    }
  }

  if (!loaded) return <IxSpinner text="불러오는 중" />;

  const totals = preview?.섹션.reduce(
    (sum, s) => ({ needs: sum.needs + s.NEEDS_DATA, unconfirmed: sum.unconfirmed + s.미확인값, defaults: sum.defaults + s.AI기본값 }),
    { needs: 0, unconfirmed: 0, defaults: 0 },
  );

  return (
    <div className="app-stack">
      <IxCard
        title="초안 미리보기"
        titleContent={preview && <IxBadge color="warning" text={preview.표시} />}
        headerActions={
          <IxButton
            variant="primary"
            size="xsmall"
            icon="sparkles"
            text={preview ? '다시 만들기' : '미리보기 만들기'}
            disabled={running}
            onClick={() => void start()}
          />
        }
      >
        <div className="app-stack">
          <p className="app-text">
            섹션마다 로컬 모델을 두 번 부릅니다. 섹션 하나에 몇 분씩 걸리고, 만든 섹션부터 아래에 차례로 보입니다. 이 문서는 내보내기와 합격 판정에 쓰지
            않습니다.
          </p>
          {preview && (
            <>
              <IxProgress value={preview.전체섹션 ? Math.round((preview.섹션.length / preview.전체섹션) * 100) : 0} ariaLabel="미리보기 진행" />
              <p className="app-text">{`${preview.섹션.length} / ${preview.전체섹션} 섹션 · ${preview.상태} · 시작 ${preview.만든시각}`}</p>
              {preview.상태 === '실패' && <IxAlert variant="danger" message={`미리보기가 멈췄습니다: ${preview.오류}`} />}
              {totals && (
                <div className="app-inline">
                  <IxBadge color="danger" text={`NEEDS DATA ${totals.needs}`} />
                  <IxBadge color="warning" text={`미확인 값 ${totals.unconfirmed}`} />
                  <IxBadge color="information" text={`AI 기본값 ${totals.defaults}`} />
                </div>
              )}
            </>
          )}
        </div>
      </IxCard>
      {preview?.섹션.map((section) => (
        <IxCard
          key={section.섹션}
          title={`${section.섹션}. ${section.제목}`}
          titleContent={
            <div className="app-inline">
              <IxBadge color="danger" text={`NEEDS DATA ${section.NEEDS_DATA}`} />
              <IxBadge color="warning" text={`미확인 값 ${section.미확인값}`} />
              <IxBadge color="information" text={`AI 기본값 ${section.AI기본값}`} />
            </div>
          }
        >
          <pre className="app-doc app-text">{section.본문}</pre>
        </IxCard>
      ))}
      {running && <IxSpinner text="다음 섹션을 쓰는 중" />}
    </div>
  );
}
