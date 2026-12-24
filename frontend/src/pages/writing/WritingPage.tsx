import { useCallback, useState } from 'react';
import { useParams } from 'react-router';
import { IxAlert, IxButton, IxCard, IxInput, IxStepIndicator } from '@interx/react-components';
import { errorMessage } from '../../api/client';
import { CheckStep } from './CheckStep';
import { DraftStep } from './DraftStep';
import { EvidenceStep } from './EvidenceStep';
import { LedgerStep } from './LedgerStep';
import { PreviewStep } from './PreviewStep';
import { TocStep } from './TocStep';
import type { StepProps } from './types';

const steps = ['2 목차', '3 빈칸 장부', '4 자사 근거', '5 초안', '7 점검'];
const views = [TocStep, LedgerStep, EvidenceStep, DraftStep, CheckStep];
const PERSON_KEY = 'p015.writer';

export function WritingPage() {
  const { noticeId = '', scope = '' } = useParams();
  const [step, setStep] = useState(0);
  const [previewing, setPreviewing] = useState(false);
  const [person, setPerson] = useState(() => localStorage.getItem(PERSON_KEY) ?? '');
  const [error, setError] = useState<string | null>(null);

  const onError = useCallback((reason: unknown) => {
    console.error(reason);
    setError(reason === null ? null : errorMessage(reason));
  }, []);

  function changePerson(value: string) {
    setPerson(value);
    localStorage.setItem(PERSON_KEY, value);
  }

  const props: StepProps = { noticeId, scope, person, onError };
  const View = views[step];

  return (
    <div className="app-stack">
      {error && <IxAlert variant="danger" message={error} live closable onClose={() => setError(null)} />}
      <IxCard
        title={`계획서 작성 · ${noticeId} · ${scope}`}
        headerActions={
          <>
            <IxInput value={person} onChange={changePerson} placeholder="내 이름(확정 · 확인에 남김)" size="xsmall" width="200px" ariaLabel="내 이름" />
            <IxButton
              variant="secondary"
              size="xsmall"
              icon={previewing ? 'list-numbers' : 'eye'}
              text={previewing ? '단계로 돌아가기' : '초안 미리보기'}
              onClick={() => {
                setError(null);
                setPreviewing(!previewing);
              }}
            />
            {!previewing && (
              <>
                <IxButton
                  variant="tertiary"
                  size="xsmall"
                  icon="chevron-left"
                  text="이전"
                  disabled={step === 0}
                  onClick={() => {
                    setError(null);
                    setStep(step - 1);
                  }}
                />
                <IxButton
                  variant="primary"
                  size="xsmall"
                  icon="chevron-right"
                  text="다음"
                  disabled={step === steps.length - 1}
                  onClick={() => {
                    setError(null);
                    setStep(step + 1);
                  }}
                />
              </>
            )}
          </>
        }
      >
        {previewing ? (
          <p className="app-text">사람 확인 없이 AI 추천만으로 문서 한 벌을 만들어 모양을 먼저 봅니다. 저장된 장부 · 근거 · 초안은 바뀌지 않습니다.</p>
        ) : (
          <IxStepIndicator steps={steps} currentStep={step + 1} />
        )}
      </IxCard>
      {previewing ? <PreviewStep {...props} /> : <View {...props} />}
    </div>
  );
}
