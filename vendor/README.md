# vendor

외부 코드를 소스째 가져온 자리. 직접 고치지 않는다(고치면 아래 표에 적는다).

| 폴더 | 원본 | 버전 | 라이선스 | 받은 날 | 로컬 수정 |
|---|---|---|---|---|---|
| `kordoc/` | https://github.com/chrisryugj/kordoc | 4.25.36 | MIT (`kordoc/LICENSE`, `NOTICE`, `THIRD_PARTY`) | 2026-12-01 | 없음 |

- 쓰는 곳: hwp 의 표·글자 읽기(`src/notice_analyzer/kordoc_bridge.py`).
- 설치·빌드: `bash scripts/setup_kordoc.sh` (빌드 결과 `node_modules/`, `dist/` 는 git 제외).
- 사내 보안 검토 승인 후 도입(2026-12-01).
- `kordoc/CLAUDE.md`, `kordoc/AGENTS.md` 는 원 저장소가 AI 도구용으로 둔 지침이다. 이 프로젝트의 지침이 아니다.
