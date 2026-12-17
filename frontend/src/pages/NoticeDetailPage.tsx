import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  IxAlert,
  IxBadge,
  IxButton,
  IxCard,
  IxDescriptionItem,
  IxDescriptionList,
  IxSpinner,
  useIxToast,
} from '@interx/react-components';
import { errorMessage } from '../api/client';
import {
  analyzeNotice,
  checkNotice,
  fetchNoticeDetail,
  fetchNoticeFiles,
  reviewRubric,
  savedFileUrl,
} from '../api/notices';
import type { AnalyzeMode, Check, NoticeDetail, Review } from '../api/types';
import { AnalyzeControls, useReviewModels } from '../components/AnalyzeControls';
import { FileStatusCard } from '../components/FileStatusCard';
import { RubricCard } from '../components/RubricCard';

type Busy = 'fetch' | 'analyze' | 'check' | `review-${number}` | null;

export function NoticeDetailPage() {
  const { id = '' } = useParams();
  const toast = useIxToast();
  const navigate = useNavigate();
  const [detail, setDetail] = useState<NoticeDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<Busy>(null);
  const [mode, setMode] = useState<AnalyzeMode>('rule');
  const [model, setModel] = useState<string | null>(null);
  const [checks, setChecks] = useState<Check[]>([]);
  const [reviews, setReviews] = useState<Record<number, Review>>({});
  const models = useReviewModels(setError);

  const reload = useCallback(() => {
    fetchNoticeDetail(id)
      .then(setDetail)
      .catch((reason: unknown) => {
        console.error(reason);
        setError(errorMessage(reason));
      });
  }, [id]);

  useEffect(reload, [reload]);

  async function run(kind: Busy, task: () => Promise<void>) {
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

  const fetchFiles = () =>
    run('fetch', async () => {
      const result = await fetchNoticeFiles(id);
      toast.show(`파일 ${result.저장.length}개를 저장했습니다`, { status: 'success' });
      if (result.실패.length) setError(`받지 못한 파일: ${result.실패.map(([name, why]) => `${name}(${why})`).join(', ')}`);
      reload();
    });

  const analyze = () =>
    run('analyze', async () => {
      if (mode === 'llm' && !model) throw new Error('LLM 분석은 모델을 먼저 고르세요');
      const report = await analyzeNotice(id, mode, model);
      setChecks([]);
      setReviews({});
      setDetail((d) => (d ? { ...d, 결과: report } : d));
      toast.show(`채점표 ${report.결과.length}개를 인식했습니다`, { status: 'success' });
    });

  const check = () =>
    run('check', async () => {
      const result = await checkNotice(id);
      setChecks(result.검토);
      toast.show(`결정모델 검토 완료 (${result.초}초)`, { status: 'information' });
    });

  const review = (index: number) =>
    run(`review-${index}`, async () => {
      const chosen = model ?? models[0];
      if (!chosen) throw new Error('검토 모델이 없습니다. 서버 설정을 확인하세요');
      const result = await reviewRubric(id, index, chosen);
      setReviews((r) => ({ ...r, [index]: result }));
    });

  if (!detail) {
    return error ? <IxAlert variant="danger" title="공고를 불러오지 못했습니다" message={error} live /> : <IxSpinner text="불러오는 중" />;
  }

  const notice = detail.공고;
  const report = detail.결과;
  const hasFiles = detail.저장파일.length > 0;

  return (
    <div className="app-stack">
      {error && <IxAlert variant="danger" message={error} live closable onClose={() => setError(null)} />}

      <div className="app-grid-main-side">
        <IxCard title={notice?.공고명 ?? id} titleContent={notice && <IxBadge color="gray" text={notice.중분류} />}>
          {notice ? (
            <IxDescriptionList columns={2} size="small">
              <IxDescriptionItem label="소관기관" text={notice.소관기관} />
              <IxDescriptionItem label="수행기관" text={notice.수행기관} />
              <IxDescriptionItem label="신청기간" text={notice.신청기간} />
              <IxDescriptionItem label="등록일" text={notice.등록일} />
              <IxDescriptionItem label="대상" text={notice.대상} />
              <IxDescriptionItem label="원문">
                <a href={notice.상세링크} target="_blank" rel="noreferrer">기업마당에서 보기</a>
              </IxDescriptionItem>
              <IxDescriptionItem label="요약" text={notice.요약} span={2} />
            </IxDescriptionList>
          ) : (
            <IxAlert variant="warning" message="목록에서 사라진 공고입니다(마감·삭제). 저장된 파일과 결과만 보여 줍니다." />
          )}
        </IxCard>

        <IxCard
          title="공고 파일"
          titleContent={<IxBadge color={hasFiles ? 'success' : 'gray'} text={hasFiles ? `저장 ${detail.저장파일.length}개` : '저장 안 됨'} />}
          headerActions={
            <IxButton
              variant={hasFiles ? 'tertiary' : 'primary'}
              size="xsmall"
              icon="download"
              text={hasFiles ? '다시 가져오기' : '가져오기'}
              loading={busy === 'fetch'}
              disabled={busy !== null && busy !== 'fetch'}
              onClick={fetchFiles}
            />
          }
        >
          {hasFiles ? (
            <ul className="app-list app-text">
              {detail.저장파일.map((name) => (
                <li key={name}>
                  <a href={savedFileUrl(id, name)} target="_blank" rel="noreferrer">{name}</a>
                </li>
              ))}
            </ul>
          ) : (
            <p className="app-text">공고문과 첨부를 서버에 저장해야 채점표를 분석할 수 있습니다.</p>
          )}
        </IxCard>
      </div>

      <IxCard
        title="채점표 분석"
        titleContent={report && <IxBadge color="information" text={`채점표 ${report.결과.length}개`} />}
        headerActions={
          <>
            <AnalyzeControls mode={mode} onModeChange={setMode} model={model} onModelChange={setModel} models={models} />
            <IxButton
              variant="primary"
              size="xsmall"
              icon="sparkles"
              text="채점표 분석하기"
              loading={busy === 'analyze'}
              disabled={!hasFiles || (busy !== null && busy !== 'analyze')}
              onClick={analyze}
            />
            <IxButton
              variant="tertiary"
              size="xsmall"
              icon="table-options"
              text="세부 기준표"
              disabled={!hasFiles}
              onClick={() => navigate(`/plans/criteria/${encodeURIComponent(id)}`)}
            />
            <IxButton
              variant="tertiary"
              size="xsmall"
              icon="checks"
              text="결정모델 검토"
              loading={busy === 'check'}
              disabled={!report || (busy !== null && busy !== 'check')}
              onClick={check}
            />
          </>
        }
      >
        {report ? (
          <p className="app-text">규칙으로 인식하면 빠르고, LLM 은 표가 깨진 공고에서 더 잘 찾습니다. 결과는 결정모델 검토와 채점표별 LLM 검토로 원문과 대조합니다.</p>
        ) : (
          <p className="app-text">아직 분석 결과가 없습니다. 방식을 고르고 [채점표 분석하기]를 누르세요.</p>
        )}
      </IxCard>

      {report && <FileStatusCard files={report.파일들} />}

      {report?.결과.map((result, index) => (
        <RubricCard
          key={`${result.채점표.출처.파일}-${index}`}
          index={index}
          result={result}
          check={checks[index]}
          review={reviews[index]}
          actions={
            <IxButton
              variant="tertiary"
              size="xsmall"
              icon="message-check"
              text="LLM 검토"
              loading={busy === `review-${index}`}
              disabled={busy !== null && busy !== `review-${index}`}
              onClick={() => review(index)}
            />
          }
        />
      ))}
    </div>
  );
}
