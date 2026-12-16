import { useEffect, useState } from 'react';
import { IxSegmented, IxSelect } from '@interx/react-components';
import { errorMessage } from '../api/client';
import { fetchReviewModels } from '../api/notices';
import type { AnalyzeMode } from '../api/types';

const modeItems = [
  { value: 'rule' as const, label: '규칙' },
  { value: 'llm' as const, label: 'LLM' },
];

export function useReviewModels(onError: (message: string) => void) {
  const [models, setModels] = useState<string[]>([]);
  useEffect(() => {
    fetchReviewModels()
      .then(setModels)
      .catch((reason: unknown) => {
        console.error(reason);
        onError(`검토 모델 목록을 불러오지 못했습니다: ${errorMessage(reason)}`);
      });
  }, [onError]);
  return models;
}

export interface AnalyzeControlsProps {
  mode: AnalyzeMode;
  onModeChange: (mode: AnalyzeMode) => void;
  model: string | null;
  onModelChange: (model: string) => void;
  models: string[];
}

export function AnalyzeControls({ mode, onModeChange, model, onModelChange, models }: AnalyzeControlsProps) {
  return (
    <>
      <IxSegmented items={modeItems} value={mode} onChange={onModeChange} size="xsmall" ariaLabel="분석 방식" />
      <IxSelect
        items={models.map((m) => ({ value: m, label: m }))}
        value={model}
        onChange={onModelChange}
        placeholder="LLM 모델"
        disabled={mode !== 'llm'}
        size="xsmall"
        width="160px"
        ariaLabel="LLM 모델"
      />
    </>
  );
}
