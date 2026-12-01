# proposal-generator-ai

P015 사업계획서 작성 Agent 의 코드 저장소. 지금은 **공고 분석(채점 기준 추출) MVP** 만 있다.
스펙: `plan/specs/001-notice-analysis/spec.md`(agent-management 쪽 P015 폴더), 구현 계획: `docs/superpowers/plans/`.

## 무엇을 하나

**공고 목록 탭(기본):** 화면을 열면 기업마당 공고 목록이 뜬다(금융 제외, 최신순, 검색·분야 필터).
공고를 누르고 **[가져오기]** → 공고문·첨부를 `data/notices/<공고ID>/` 에 자동 저장,
**[채점표 분석하기]** → 저장한 파일을 아래 과정으로 분석하고 결과도 저장(다시 열면 바로 보임).

**직접 올리기 탭:** 기업마당에 없는 공고(IRIS 등)는 파일을 직접 올린다.

분석 과정 - 공고문과 첨부(pdf, hwpx, hwp, zip)에서

1. zip 을 풀고(한글 파일명 CP949 대응) 글자를 뽑는다.
2. **표 인식(규칙) 먼저**: pdf(PyMuPDF `find_tables`)·hwpx(XML 표)에서 "배점" 열이 있는 표를 칸 단위로 읽는다.
   배점 합이 맞으면 확정하고 LLM 은 부르지 않는다(공고당 수 초~30초).
   **hwp 는 kordoc 엔진**(외부, MIT, `../kordoc-main`)으로 표·글자를 읽는다. `.env` 의 `KORDOC_CLI` 가 없으면 자체 파서(표 없음).
3. 규칙으로 못 찾았을 때만: 평가항목·배점 등 키워드 주변(최대 4구간, 구간당 3500자)을 잘라
   **로컬 LLM**(OpenAI 호환 API)이 유형을 판정하고 채점표를 JSON 으로 만든다(공고당 1~4분).
   A 사업계획서 평가표 / B 정량 배점표 / C 융자 신용평가표 / D 언급만 / E 없음
4. 세부 합 = 대항목 배점, 대항목 합 = 총점(없으면 100) 을 검사해 어긋나면 경고한다.

## 설치

```
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"
copy .env.example .env      # 값 채우기
```

`.env` (git 제외):

| 키 | 뜻 | 예 |
|---|---|---|
| `LLM_BASE_URL` | OpenAI 호환 주소 (Ollama 는 `/v1` 까지) | `http://<서버>:11434/v1` |
| `LLM_MODEL` | 모델 이름 | `qwen3.8:27b` |
| `LLM_API_KEY` | 필요할 때만 | |
| `LLM_TIMEOUT` | 요청 제한 시간(초) | `120` |
| `LLM_REASONING_EFFORT` | 사고형 모델 생각 단계 끄기(`none`) | `none` |
| `BIZINFO_API_KEY` | 기업마당 지원사업정보 API 인증키 | |
| `DATA_DIR` | 가져온 공고 저장 위치(git 제외) | 비우면 `./data` |
| `KORDOC_CLI` | kordoc 엔진 `dist/cli.js` 경로(hwp 표 인식) | `../kordoc-main/kordoc-main/dist/cli.js` |

## 실행

```
.venv/Scripts/python -m uvicorn notice_analyzer.web:app --host 127.0.0.1 --port 8015
```

http://127.0.0.1:8015 에서 파일을 끌어다 놓고 "분석". 결과는 "JSON 내려받기" 로 저장한다.
저장된 파일은 상세 화면에서 열기(pdf)·다운로드할 수 있다. 직접 올린 파일은 요청이 끝나면 지운다(한 번에 50MB). 가져온 공고는 `data/` 에 남는다(파일당 50MB).

## 테스트

```
.venv/Scripts/python -m pytest -q
```

실제 공고 파일 테스트는 `tests/fixtures/real/` 에 hwp·hwpx·pdf 를 넣으면 돈다(git 제외, 없으면 건너뜀).

## 한계

- 이미지로만 된 pdf, 배포용(암호화) hwp 는 글자를 못 뽑는다(상태에 사유 표시). OCR 없음.
- 표 구조를 살리지 않고 글자만 뽑으므로 항목-배점 짝은 LLM 판단에 기댄다. 경고가 뜨면 원문과 대조할 것.
- 같은 표가 hwp·pdf 로 둘 다 오면 하나로 합친다(대항목 이름·배점이 같을 때).

## kordoc 엔진 준비 (hwp 표 인식)

```
cd ../kordoc-main/kordoc-main
npm ci --omit=optional --ignore-scripts      # 설치 스크립트 실행 안 함
npm i --no-save --ignore-scripts @rollup/rollup-win32-x64-msvc@<rollup 버전>   # 빌드용 네이티브 바이너리
npm run build                                 # dist/cli.js
cd ../../proposal-generator-ai
.venv/Scripts/python -m pip install -e ../kordoc-main/kordoc-main/sdk/python
```

오프라인 모드(`KORDOC_OFFLINE=1`)로 띄운다. 신규 외부 도구이므로 사내 보안 검토 대상이다.
