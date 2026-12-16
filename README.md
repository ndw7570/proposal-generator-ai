# proposal-generator-ai

P015 사업계획서 작성 Agent 의 코드 저장소. 지금은 **공고 분석(채점 기준 추출) MVP** 만 있다.
스펙: `plan/specs/001-notice-analysis/spec.md`(agent-management 쪽 P015 폴더), 구현 계획: `docs/superpowers/plans/`.

## 무엇을 하나

**공고 목록 탭(기본):** 화면을 열면 기업마당 공고 목록이 뜬다(금융 제외, 최신순, 검색·분야 필터).
공고를 누르고 **[가져오기]** → 공고문·첨부를 `backend/data/notices/<공고ID>/` 에 자동 저장,
**[채점표 분석하기]** → 저장한 파일을 아래 과정으로 분석하고 결과도 저장(다시 열면 바로 보임).

**직접 올리기 탭:** 기업마당에 없는 공고(IRIS 등)는 파일을 직접 올린다.

버튼 세 개(두 탭 같음): **[채점표 분석하기]** = 룰베이스 · **[검토]** = 결정모델(카나나) · **[LLM 분석]** = 고른 LLM. 채점표마다 **[LLM 검토]**(LLM 이 틀린 곳을 문장으로)도 있다.

분석 과정 - 공고문과 첨부(pdf, hwpx, hwp, zip)에서

1. zip 을 풀고(한글 파일명 CP949 대응) 글자를 뽑는다.
2. **표 인식(규칙) 먼저**: pdf(PyMuPDF `find_tables`)·hwpx(XML 표)에서 "배점" 열이 있는 표를 칸 단위로 읽는다.
   [채점표 분석하기] 는 이 규칙만 쓴다(LLM 안 부름, 공고당 수 초~30초).
   **hwp 는 kordoc 엔진**(외부, MIT, `backend/vendor/kordoc` 에 소스째 포함)으로 표·글자를 읽는다. 빌드 전이면 자체 파서(표 없음).
3. **[LLM 분석] 버튼을 눌렀을 때만**(규칙과 따로, 옆 목록에서 **LLM** 모델을 고른다. 목록 = `LLM_REVIEW_MODELS`): 평가항목·배점 등 키워드 주변(최대 4구간, 구간당 3500자)을 잘라
   **로컬 LLM**(OpenAI 호환 API)이 유형을 판정하고 채점표를 JSON 으로 만든다(공고당 1~4분).
   A 사업계획서 평가표 / B 정량 배점표 / C 융자 신용평가표 / D 언급만 / E 없음
4. 세부 합 = 대항목 배점, 대항목 합 = 총점(없으면 100) 을 검사해 어긋나면 경고한다.
5. **[검토] 버튼 = 결정모델(카나나)**: [채점표 분석하기] 옆 버튼. 누르면 결과의 모든 채점표 대항목마다 "원문에서 이 항목 배점이 N점인가?"를 **결정모델(카나나)**(글을 만들지 않는 판단 모델, 예/아니오 확률, 채점표당 1초 안팎)에 묻고, 확률 0.6 미만이면 ⚠ 확인 필요를 붙인다(`kanana.py`). 이유 설명은 못 하고 LLM 분석 모델로도 고를 수 없다. 필요하면 **[LLM 검토]**(고른 LLM 이 틀린 곳을 문장으로, 약 2분)를 쓴다. 버튼은 늘 보이고, `KANANA_BASE_URL` 이 없거나 연결이 안 되면 누를 때 이유를 알려 준다.
6. 대항목마다 **분량비율**(배점/총점, 다음 단계의 목차 분량 기준)과 **표준분류**(8종 보조 표시, `taxonomy.py`)를, 세부마다 분량비율과 표에 있으면 **척도**("10/8/6/3/1")를 붙인다. 목차는 평가항목 이름·순서를 그대로 쓴다.

## 설치

```
python -m venv .venv
.venv/Scripts/python -m pip install -e "backend[dev]"
copy backend\.env.example backend\.env      # 값 채우기
```

`backend/.env` (git 제외):

| 키 | 뜻 | 예 |
|---|---|---|
| `LLM_BASE_URL` | OpenAI 호환 주소 (Ollama 는 `/v1` 까지) | `http://<서버>:11434/v1` |
| `LLM_MODEL` | 모델 이름 | `qwen3.8:27b` |
| `LLM_API_KEY` | 필요할 때만 | |
| `LLM_TIMEOUT` | 요청 제한 시간(초) | `120` |
| `LLM_REASONING_EFFORT` | 사고형 모델 생각 단계 끄기(`none`) | `none` |
| `LLM_REVIEW_MODELS` | [LLM 분석]·[LLM 검토] 에서 고를 LLM(쉼표). 비우면 `LLM_MODEL` | `qwen3.8:27b,gpt-oss:120b` |
| `KANANA_BASE_URL` | 결정모델(카나나) 게이트([검토] 버튼). 비우면 [검토] 가 안내만 한다 | `http://<서버>:8131` |
| `BIZINFO_API_KEY` | 기업마당 지원사업정보 API 인증키 | |
| `DATA_DIR` | 가져온 공고 저장 위치(git 제외) | 비우면 `./data` |
| `KORDOC_CLI` | kordoc 엔진 경로. 비우면 `backend/vendor/kordoc/dist/cli.js` 자동 | 보통 비워 둔다 |

## 실행

```
.venv/Scripts/python -m uvicorn notice_analyzer.web:app --host 127.0.0.1 --port 8015
```

http://127.0.0.1:8015 에서 파일을 끌어다 놓고 "분석". 결과는 "JSON 내려받기" 로 저장한다.
저장된 파일은 상세 화면에서 열기(pdf)·다운로드할 수 있다. 직접 올린 파일은 요청이 끝나면 지운다(한 번에 50MB). 가져온 공고는 `backend/data/` 에 남는다(파일당 50MB).

## 테스트

```
cd backend && ../.venv/Scripts/python -m pytest -q
```

실제 공고 파일 테스트는 `backend/tests/fixtures/real/` 에 hwp·hwpx·pdf 를 넣으면 돈다(git 제외, 없으면 건너뜀).

## 채점표 표본 조사

```
cd backend && PYTHONPATH=src ../.venv/Scripts/python scripts/sample_rubrics.py 50 20261202   # 건수, 시드
```

기업마당 공고를 무작위로 받아 규칙(표 인식)만으로 분석하고 `backend/data/samples/<시드>/rubrics.xlsx` 로 정리한다(LLM 안 씀).
판정: 규칙 인식 / 후보만(규칙 미인식 - 보강 대상) / 채점표 단서 없음 / 읽기 실패. openpyxl 필요(`pip install -e "backend[dev]"`).

## 한계

- [검토](결정모델) 문턱 0.6 은 2026-12-02 측정값(규칙 채점표 12건): 정답 항목 37/41 통과, 일부러 바꾼 배점 18/24 잡음. ⚠ 는 "다시 볼 것" 표시일 뿐 오류 확정이 아니다. 카나나 서버는 사내 공용·인증 없음 상태라 운영 채택 전 보안·법무(Kanana Open License) 확인 필요.

- 이미지로만 된 pdf, 배포용(암호화) hwp 는 글자를 못 뽑는다(상태에 사유 표시). OCR 없음.
- 표 인식(규칙)이 읽는 모양: "배점" 열이 있는 표, 배점이 이름 괄호에만 있는 표("기술성 (30)", 2단 포함), 쪽이 넘어가 갈라진 표(머리 줄이 같으면 합침). 합이 100(또는 합계 줄)과 맞을 때만 확정하고, 못 읽으면 LLM 으로 넘긴다. 경고가 뜨면 원문과 대조할 것.
- 융자(C) 판정: 파일 이름에 융자·이자보전 등이 있거나 본문에 이차보전·이자보전·신용평가가 3번 이상일 때. 본문 "융자"는 사업비 표에도 흔해 세지 않는다.
- 같은 표가 hwp·pdf 로 둘 다 오면 하나로 합친다(대항목 이름·배점이 같을 때).

## kordoc 엔진 준비 (hwp 표 인식)

kordoc(https://github.com/chrisryugj/kordoc, MIT) 4.25.36 소스가 `backend/vendor/kordoc` 에 들어 있다(출처·버전은 `backend/vendor/README.md`).
저장소를 받은 PC 에서 한 번:

```
bash backend/scripts/setup_kordoc.sh     # npm ci(설치 스크립트·선택 의존성 제외) → 빌드 → Python SDK 연결
```

오프라인 모드(`KORDOC_OFFLINE=1`)로 띄운다. 사내 보안 검토 승인 후 도입(2026-12-01).
