# proposal-generator-ai

P015 사업계획서 작성 Agent 의 코드 저장소. 지금은 **공고 분석(채점 기준 추출) MVP** 만 있다.
스펙: `plan/specs/001-notice-analysis/spec.md`(agent-management 쪽 P015 폴더), 구현 계획: `docs/superpowers/plans/`.

## 무엇을 하나

공고문과 첨부(pdf, hwpx, hwp, zip)를 올리면

1. zip 을 풀고(한글 파일명 CP949 대응) 글자를 뽑는다.
2. 평가항목·평가지표·배점 등 키워드 주변(최대 4구간, 구간당 3500자)을 잘라낸다.
3. **로컬 LLM**(OpenAI 호환 API)이 유형을 판정하고 채점표를 JSON 으로 만든다.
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

## 실행

```
.venv/Scripts/python -m uvicorn notice_analyzer.web:app --host 127.0.0.1 --port 8015
```

http://127.0.0.1:8015 에서 파일을 끌어다 놓고 "분석". 결과는 "JSON 내려받기" 로 저장한다.
업로드 파일은 요청이 끝나면 지운다. 한 번에 50MB 까지.

## 테스트

```
.venv/Scripts/python -m pytest -q
```

실제 공고 파일 테스트는 `tests/fixtures/real/` 에 hwp·hwpx·pdf 를 넣으면 돈다(git 제외, 없으면 건너뜀).

## 한계

- 이미지로만 된 pdf, 배포용(암호화) hwp 는 글자를 못 뽑는다(상태에 사유 표시). OCR 없음.
- 표 구조를 살리지 않고 글자만 뽑으므로 항목-배점 짝은 LLM 판단에 기댄다. 경고가 뜨면 원문과 대조할 것.
- 같은 표가 hwp·pdf 로 둘 다 오면 하나로 합친다(대항목 이름·배점이 같을 때).
