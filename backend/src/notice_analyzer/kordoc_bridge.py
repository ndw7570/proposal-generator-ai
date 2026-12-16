"""kordoc(외부 엔진, MIT) 연결: hwp 의 글자·표(병합 칸 포함)를 읽는다.

자체 hwp 파서는 표 구조를 잃어 채점표를 규칙으로 못 읽었다(공고 첨부의 약 42% 가 hwp).
.env 의 KORDOC_CLI 가 없거나 엔진이 실패하면 None 을 돌려주고, 호출하는 쪽이 기존 경로로 처리한다.
엔진 워커는 처음 쓸 때 한 번 띄워 재사용한다(문서당 수십 ms).
"""

import atexit
import threading
from pathlib import Path

from .config import Settings

Rows = list[list[str]]

_lock = threading.Lock()
_client = None
_checked = False


def get_client():
    """설정돼 있으면 kordoc 클라이언트, 아니면 None."""
    global _client, _checked
    with _lock:
        if _checked:
            return _client
        _checked = True
        cli = Settings.load().kordoc_cli
        if not cli or not Path(cli).is_file():
            return None
        try:
            from kordoc import KordocClient, KordocConfig
        except ImportError:
            return None
        # 외부로 아무것도 내려받지 않게 오프라인 모드로 띄운다.
        try:
            # start() 를 불러야 워커가 뜬다(생성만으로는 닫힌 상태 - 실측).
            _client = KordocClient(KordocConfig(cli=cli, env={"KORDOC_OFFLINE": "1"})).start()
        except Exception:
            return None
        client = _client
        try:
            # 인터프리터 종료 직전(스레드 정리 전)에 닫아야 워커 종료에 필요한 스레드를 만들 수 있다.
            threading._register_atexit(lambda: _safe_close(client))
        except Exception:
            atexit.register(_safe_close, client)
        return _client


def _safe_close(client) -> None:
    try:
        client.close()
    except Exception:
        pass  # 종료 중 정리 실패는 사용자에게 의미 없는 traceback 만 남긴다


def _parse(path: Path, client):
    client = client or get_client()
    if client is None:
        return None
    try:
        with _lock:  # 워커 하나를 여러 요청 스레드가 같이 쓰므로 한 번에 하나씩
            result = client.parse(str(path))
    except Exception:
        return None
    return result if getattr(result, "success", False) else None


def table_grid(block: dict) -> Rows:
    """kordoc 표 블록 → 칸 글자 격자. 병합으로 가려진 칸은 빈칸(규칙 파서가 기대하는 모양)."""
    return [[(c or {}).get("text", "") or "" for c in row] for row in block["table"]["cells"]]


def hwp_tables(path: Path, client=None) -> list[tuple[str, Rows]] | None:
    result = _parse(path, client)
    if result is None:
        return None
    out = []
    for blk in result.blocks or []:
        if blk.get("type") != "table" or not blk.get("table"):
            continue
        page = blk.get("pageNumber")
        out.append((f"{page}쪽" if page else f"표{len(out) + 1}", table_grid(blk)))
    return out


def hwp_text(path: Path, client=None) -> str | None:
    result = _parse(path, client)
    return result.markdown if result is not None else None
