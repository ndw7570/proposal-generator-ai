import { useCallback, useState } from 'react';
import { IxAlert, IxBadge, IxButton, IxCard, IxFileUpload, IxTag, IxTagGroup, useIxToast } from '@interx/react-components';
import { errorMessage } from '../api/client';
import { analyzeUpload, checkUpload } from '../api/notices';
import type { AnalysisReport, AnalyzeMode, Check } from '../api/types';
import { AnalyzeControls, useReviewModels } from '../components/AnalyzeControls';
import { FileStatusCard } from '../components/FileStatusCard';
import { RubricCard } from '../components/RubricCard';

function downloadJson(report: AnalysisReport) {
  const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = '채점표-분석결과.json';
  link.click();
  URL.revokeObjectURL(url);
}

export function UploadAnalysisPage() {
  const toast = useIxToast();
  const [files, setFiles] = useState<File[]>([]);
  const [mode, setMode] = useState<AnalyzeMode>('rule');
  const [model, setModel] = useState<string | null>(null);
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const [checks, setChecks] = useState<Check[]>([]);
  const [busy, setBusy] = useState<'analyze' | 'check' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const onModelsError = useCallback((message: string) => setError(message), []);
  const models = useReviewModels(onModelsError);

  async function run(kind: 'analyze' | 'check', task: () => Promise<void>) {
    setBusy(kind);
    setError(null);
    try {
      await task();
    } catch (reason) {
      console.error(reason);
      setError(errorMessage(reason));
    } finally {
      setBusy(null);
    }
  }

  const addFiles = (picked: File[]) => {
    const names = new Set(files.map((f) => f.name));
    setFiles([...files, ...picked.filter((f) => !names.has(f.name))]);
    setReport(null);
    setChecks([]);
  };

  return (
    <div className="app-stack">
      {error && <IxAlert variant="danger" message={error} live closable onClose={() => setError(null)} />}

      <IxCard
        title="공고문 직접 올리기"
        titleContent={<IxBadge color="gray" text={`${files.length}개 선택`} />}
        headerActions={
          <>
            <AnalyzeControls mode={mode} onModeChange={setMode} model={model} onModelChange={setModel} models={models} />
            <IxButton
              variant="primary"
              size="xsmall"
              icon="sparkles"
              text="채점표 분석하기"
              loading={busy === 'analyze'}
              disabled={files.length === 0 || busy === 'check'}
              onClick={() =>
                run('analyze', async () => {
                  if (mode === 'llm' && !model) throw new Error('LLM 분석은 모델을 먼저 고르세요');
                  const result = await analyzeUpload(files, mode, model);
                  setReport(result);
                  setChecks([]);
                  toast.show(`채점표 ${result.결과.length}개를 인식했습니다`, { status: 'success' });
                })
              }
            />
          </>
        }
      >
        <div className="app-stack">
          <p className="app-text">목록에 없는 공고는 파일을 직접 올려 분석합니다. 올린 파일은 서버에 남지 않습니다. (pdf · hwp · hwpx · zip)</p>
          <div className="app-inline">
            <IxFileUpload accept=".pdf,.hwp,.hwpx,.zip" multiple size="xsmall" text="파일 고르기" onFilesChange={addFiles} />
            {files.length > 0 && (
              <IxTagGroup size="small">
                {files.map((file) => (
                  <IxTag key={file.name} text={file.name} onRemove={() => setFiles(files.filter((f) => f !== file))} />
                ))}
              </IxTagGroup>
            )}
          </div>
        </div>
      </IxCard>

      {report && (
        <>
          <IxCard
            title="분석 결과"
            titleContent={<IxBadge color="information" text={`채점표 ${report.결과.length}개`} />}
            headerActions={
              <>
                <IxButton
                  variant="tertiary"
                  size="xsmall"
                  icon="checks"
                  text="결정모델 검토"
                  loading={busy === 'check'}
                  disabled={busy === 'analyze'}
                  onClick={() =>
                    run('check', async () => {
                      const result = await checkUpload(files, report);
                      setChecks(result.검토);
                    })
                  }
                />
                <IxButton variant="tertiary" size="xsmall" icon="download" text="JSON 내려받기" onClick={() => downloadJson(report)} />
              </>
            }
          >
            <p className="app-text">결과를 JSON 으로 내려받아 두면 다음에 다시 분석하지 않아도 됩니다.</p>
          </IxCard>
          <FileStatusCard files={report.파일들} />
          {report.결과.map((result, index) => (
            <RubricCard key={`${result.채점표.출처.파일}-${index}`} index={index} result={result} check={checks[index]} />
          ))}
        </>
      )}
    </div>
  );
}
