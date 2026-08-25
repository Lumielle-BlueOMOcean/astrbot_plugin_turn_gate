# -*- coding: utf-8 -*-
"""
微光-对话轮数闸门 - 轮数限制核心状态机

语义设计：
- 每个受监控 UMO（会话）独立维护一个「对话窗口」状态。
- 窗口判定：同一 UMO 内两次消息间隔超过 window_gap 秒，视为开启新一轮对话，
  计数归零（允许每天多次短聊，只限制单次长聊）。
- max_rounds 以「本 bot 的 LLM 回复次数」计费（这才是成本来源）。
- 达到上限后的第一条消息：发送一条免费收尾提示（直发，不消耗 LLM），
  然后拦截，之后同窗口内全部静默拦截——提示即最终告别，无额外缓冲。
"""
import time
from enum import Enum


class Decision(str, Enum):
    """decide() 返回的三种决策。"""
    PASS = "pass"                    # 放行：正常走 LLM 回复
    FAREWELL_AND_STOP = "farewell"   # 到顶：发送收尾提示并拦截本条消息
    SILENT_STOP = "silent_stop"      # 已满额且提示已发：静默拦截


class TurnState:
    """单个 UMO 的对话窗口状态。"""

    __slots__ = ("count", "last_ts", "farewell_sent")

    def __init__(self):
        self.count = 0          # 本窗口内已放行的回复轮数（LLM 调用次数）
        self.last_ts = 0.0      # 本窗口内最后一次收到消息的时间戳
        self.farewell_sent = False  # 本窗口是否已发送过收尾提示

    def to_dict(self) -> dict:
        return {
            "count": self.count,
            "last_ts": self.last_ts,
            "farewell_sent": self.farewell_sent,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TurnState":
        st = cls()
        try:
            st.count = int(d.get("count", 0) or 0)
        except Exception:
            st.count = 0
        try:
            st.last_ts = float(d.get("last_ts", 0.0) or 0.0)
        except Exception:
            st.last_ts = 0.0
        st.farewell_sent = bool(d.get("farewell_sent", False))
        return st


class TurnLimiter:
    """轮数限制状态机。只负责决策，不负责发送消息。"""

    def __init__(self, storage):
        self.storage = storage
        self.states = storage.load()  # {umo: TurnState}

    def decide(self, umo: str, max_rounds: int = 15,
               window_gap_seconds: float = 600 * 60,
               now: float = None) -> str:
        """收到一条来自受监控 UMO 的消息时调用，返回 Decision。"""
        now = time.time() if now is None else now
        try:
            max_rounds = max(1, int(max_rounds or 15))
        except Exception:
            max_rounds = 15
        try:
            gap = max(0.0, float(window_gap_seconds or 0))
        except Exception:
            gap = 600 * 60
        if gap <= 0:
            gap = float("inf")  # 0 = 永不按间隔重置

        st = self.states.get(umo)
        if st is None or (now - st.last_ts) > gap:
            st = TurnState()
            self.states[umo] = st
        st.last_ts = now

        if st.count >= max_rounds:
            # 配额已用满：提示只发一次，之后静默拦截
            if st.farewell_sent:
                self._save()
                return Decision.SILENT_STOP
            st.farewell_sent = True
            self._save()
            return Decision.FAREWELL_AND_STOP

        st.count += 1
        self._save()
        return Decision.PASS

    def reset(self, umo: str) -> None:
        """手动重置某个 UMO 的窗口状态（调试/管理用）。"""
        self.states.pop(umo, None)
        self._save()

    def _save(self) -> None:
        try:
            self.storage.save(self.states)
        except Exception:
            pass
