import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams } from "react-router";
import {
  IxAlert,
  IxBadge,
  IxButton,
  IxCard,
  IxCardGrid,
  IxGrid,
  IxInput,
  IxSpinner,
  useIxToast,
  type IxGridColumnDef,
} from "@interx/react-components";
import { errorMessage } from "../api/client";
import {
  fetchCandidates,
  fetchEvidenceCards,
  fetchEvidenceExit,
  fetchEvidenceRequirements,
  fetchProject,
  pinCard,
  saveProject,
  saveRequirementSetting,
  unpinCard,
  type EvidenceCandidate,
  type EvidenceCards,
  type EvidenceProject,
  type EvidenceRequirement,
} from "../api/evidence";

const PROBLEM_TYPES = "예측, 인식, 제어·최적화, 분석·시각화, 기타";

interface CandidateRow extends EvidenceCandidate {
  추천: boolean;
  설명: string;
  확인사유: string[];
  연결: string;
  고정됨: boolean;
}

function splitList(text: string): string[] {
  return text
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
}

function describe(
  cards: EvidenceCards,
  candidate: EvidenceCandidate,
): Pick<CandidateRow, "설명" | "확인사유" | "연결"> {
  if (candidate.kind === "제품") {
    const product = cards.products.find((p) => p.id === candidate.id);
    if (!product) throw new Error(`제품 카드가 없습니다: ${candidate.id}`);
    const 연결 = product.연결사례
      .map((link) => (link.추정 ? `${link.id}(추정)` : link.id))
      .join(", ");
    return {
      설명: `${product.대표이름} · ${product.한줄설명} (${product.구분명})`,
      확인사유: [],
      연결,
    };
  }
  const card = cards.cases.find((c) => c.id === candidate.id);
  if (!card) throw new Error(`실적·사례 카드가 없습니다: ${candidate.id}`);
  const 설명 = card.효과수치
    ? `${card.초안문장} (${card.효과수치})`
    : card.초안문장;
  return { 설명, 확인사유: card.확인사유, 연결: "" };
}

export function EvidencePage() {
  const { noticeId = "", scope = "" } = useParams();
  const toast = useIxToast();
  const [cards, setCards] = useState<EvidenceCards | null>(null);
  const [project, setProject] = useState<EvidenceProject>({
    고객: "",
    산업: "",
    공정: [],
  });
  const [processText, setProcessText] = useState("");
  const [requirements, setRequirements] = useState<EvidenceRequirement[]>([]);
  const [active, setActive] = useState<EvidenceRequirement | null>(null);
  const [typesText, setTypesText] = useState("");
  const [candidates, setCandidates] = useState<CandidateRow[]>([]);
  const [failures, setFailures] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  const fail = useCallback((reason: unknown) => {
    console.error(reason);
    setError(errorMessage(reason));
  }, []);

  const reload = useCallback(async () => {
    const [found, exit] = await Promise.all([
      fetchEvidenceRequirements(noticeId, scope),
      fetchEvidenceExit(noticeId, scope),
    ]);
    setRequirements(found);
    setFailures(exit);
    setActive((current) =>
      current
        ? (found.find((r) => r.요구.번호 === current.요구.번호) ?? null)
        : null,
    );
    return found;
  }, [noticeId, scope]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [loadedCards, loadedProject] = await Promise.all([
        fetchEvidenceCards(),
        fetchProject(noticeId, scope),
      ]);
      if (cancelled) return;
      setCards(loadedCards);
      setProject(loadedProject);
      setProcessText(loadedProject.공정.join(", "));
      await reload();
    })()
      .catch(fail)
      .finally(() => {
        if (!cancelled) setReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [noticeId, scope, reload, fail]);

  const loadCandidates = useCallback(
    async (target: EvidenceRequirement) => {
      if (!cards) throw new Error("근거 카드를 아직 못 읽었습니다");
      const found = await fetchCandidates(noticeId, scope, target.요구.번호);
      const recommended = new Set(found.추천.map((c) => c.id));
      const pinned = new Set(target.고정.map((p) => p.card_id));
      setCandidates(
        found.전체.map((c) => ({
          ...c,
          ...describe(cards, c),
          추천: recommended.has(c.id),
          고정됨: pinned.has(c.id),
        })),
      );
    },
    [cards, noticeId, scope],
  );

  useEffect(() => {
    if (!active) {
      setCandidates([]);
      return;
    }
    setTypesText(active.설정.문제유형.join(", "));
    loadCandidates(active).catch(fail);
  }, [active, loadCandidates, fail]);

  async function run(action: () => Promise<unknown>, done: string) {
    try {
      await action();
      await reload();
      toast.success(done);
    } catch (reason) {
      fail(reason);
    }
  }

  function submitProject() {
    const next = { ...project, 공정: splitList(processText) };
    void run(
      async () => setProject(await saveProject(noticeId, scope, next)),
      "사업 정보를 저장했습니다",
    );
  }

  function submitTypes() {
    if (!active) return;
    const setting = { ...active.설정, 문제유형: splitList(typesText) };
    void run(
      () => saveRequirementSetting(noticeId, scope, active.요구.번호, setting),
      `${active.요구.번호} 문제 유형을 저장했습니다`,
    );
  }

  function toggleNone() {
    if (!active) return;
    const setting = { ...active.설정, 근거없음: !active.설정.근거없음 };
    void run(
      () => saveRequirementSetting(noticeId, scope, active.요구.번호, setting),
      setting.근거없음
        ? "「근거 없음」으로 표시했습니다"
        : "「근거 없음」을 풀었습니다",
    );
  }

  function togglePin(row: CandidateRow) {
    if (!active) return;
    const R = active.요구.번호;
    void run(
      () =>
        row.고정됨
          ? unpinCard(noticeId, scope, R, row.id)
          : pinCard(noticeId, scope, R, row.id),
      row.고정됨
        ? `${row.id} 고정을 풀었습니다`
        : `${row.id} 를 ${R} 에 고정했습니다`,
    );
  }

  const requirementColumns = useMemo<IxGridColumnDef<EvidenceRequirement>[]>(
    () => [
      {
        key: "번호",
        title: "번호",
        width: "64px",
        cellTemplate: (row) => row.요구.번호,
      },
      {
        key: "담당",
        title: "담당",
        width: "64px",
        align: "center",
        cellTemplate: (row) => row.요구.담당,
      },
      { key: "문장", title: "요구 문장", cellTemplate: (row) => row.요구.문장 },
      {
        key: "근거",
        title: "근거",
        width: "120px",
        align: "center",
        cellTemplate: (row) =>
          row.설정.근거없음 ? (
            <IxBadge color="gray" text="근거 없음" />
          ) : row.고정.length ? (
            <IxBadge color="success" text={`고정 ${row.고정.length}`} />
          ) : null,
      },
    ],
    [],
  );

  const candidateColumns: IxGridColumnDef<CandidateRow>[] = [
    {
      key: "추천",
      title: "",
      width: "64px",
      align: "center",
      cellTemplate: (row) =>
        row.추천 ? <IxBadge color="information" text="추천" /> : null,
    },
    { key: "id", property: "id", title: "id", width: "72px" },
    {
      key: "kind",
      property: "kind",
      title: "종류",
      width: "64px",
      align: "center",
    },
    {
      key: "score",
      property: "score",
      title: "점수",
      width: "64px",
      align: "right",
    },
    {
      key: "설명",
      property: "설명",
      title: "초안에 들어갈 문장 · 제품",
    },
    {
      key: "이유",
      title: "점수 이유",
      width: "160px",
      cellTemplate: (row) => row.reasons.join(", "),
    },
    {
      key: "확인",
      title: "확인",
      width: "140px",
      cellTemplate: (row) =>
        row.확인사유.length ? (
          <IxBadge color="warning" text={`확인 필요 ${row.확인사유.length}`} />
        ) : null,
    },
    { key: "연결", property: "연결", title: "연결 사례", width: "140px" },
    {
      key: "고정",
      title: "",
      width: "88px",
      align: "center",
      cellTemplate: (row) => (
        <IxButton
          size="xsmall"
          variant={row.고정됨 ? "secondary" : "primary"}
          text={row.고정됨 ? "풀기" : "고정"}
          disabled={active?.설정.근거없음}
          title={
            active?.설정.근거없음 ? "「근거 없음」을 먼저 푸세요" : undefined
          }
          onClick={() => togglePin(row)}
        />
      ),
    },
  ];

  if (!ready) return <IxSpinner text="불러오는 중" />;

  return (
    <div className="app-stack">
      {error && (
        <IxAlert
          variant="danger"
          message={error}
          live
          closable
          onClose={() => setError(null)}
        />
      )}

      <IxCard
        title={`자사 근거 붙이기 · ${noticeId} · ${scope}`}
        titleContent={
          <IxBadge
            color={failures.length ? "danger" : "success"}
            text={
              failures.length ? `${failures.length}건 남음` : "끝 기준 통과"
            }
          />
        }
        headerActions={
          <IxButton
            variant="primary"
            size="xsmall"
            text="사업 정보 저장"
            onClick={submitProject}
          />
        }
      >
        <div className="app-stack">
          <div className="app-inline">
            <IxInput
              value={project.고객}
              onChange={(고객) => setProject({ ...project, 고객 })}
              placeholder="고객(내부용 실명)"
              size="xsmall"
              width="180px"
              ariaLabel="고객"
            />
            <IxInput
              value={project.산업}
              onChange={(산업) => setProject({ ...project, 산업 })}
              placeholder="산업(가리기 이름에도 씀)"
              size="xsmall"
              width="180px"
              ariaLabel="산업"
            />
            <IxInput
              value={processText}
              onChange={setProcessText}
              placeholder="공정(쉼표로 구분)"
              size="xsmall"
              width="260px"
              ariaLabel="공정"
            />
          </div>
          {failures.map((failure) => (
            <IxAlert key={failure} variant="warning" message={failure} />
          ))}
          {cards && (
            <p className="app-text">
              근거 카드 {cards.cases.length + cards.products.length}장(실적·사례{" "}
              {cards.cases.length}, 제품 {cards.products.length}). 모두 「확인
              필요」로 시작합니다.
            </p>
          )}
        </div>
      </IxCard>

      <IxCardGrid
        title="요구 문장"
        footer={
          <span className="app-text">
            행을 누르면 오른쪽에 후보가 나옵니다. S2 · S4 는 제품 카드, S5 는
            근거가 1건 이상 있거나 「근거 없음」이어야 합니다.
          </span>
        }
      >
        <IxGrid
          caption="요구 문장"
          items={requirements}
          rowKey={(row) => row.요구.번호}
          columns={requirementColumns}
          activeItem={active}
          onActiveItemChange={setActive}
        />
      </IxCardGrid>

      {active && (
        <IxCardGrid
          title={`${active.요구.번호} 후보 카드`}
          titleContent={
            active.설정.근거없음 ? (
              <IxBadge color="gray" text="근거 없음" />
            ) : null
          }
          footer={
            <div className="app-inline">
              <IxInput
                value={typesText}
                onChange={setTypesText}
                placeholder={PROBLEM_TYPES}
                size="xsmall"
                width="320px"
                ariaLabel="문제 유형"
              />
              <IxButton
                size="xsmall"
                variant="secondary"
                text="문제 유형 저장"
                onClick={submitTypes}
              />
              <IxButton
                size="xsmall"
                variant="secondary"
                text={
                  active.설정.근거없음
                    ? "「근거 없음」 풀기"
                    : "「근거 없음」 표시"
                }
                onClick={toggleNone}
              />
            </div>
          }
        >
          <IxGrid
            caption={`${active.요구.번호} 후보 카드`}
            items={candidates}
            rowKey={(row) => row.id}
            columns={candidateColumns}
          />
        </IxCardGrid>
      )}
    </div>
  );
}
