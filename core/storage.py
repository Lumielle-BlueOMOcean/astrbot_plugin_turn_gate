# -*- coding: utf-8 -*-
"""
微光-对话轮数闸门 - 状态持久化

窗口状态量小、写频率低，使用 JSON 原子写入（tmp + os.replace），
避免 AstrBot 重启后计数丢失。
"""
import json
import os
import threading

from .limiter import TurnState


class JsonStorage:
    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()

    def load(self) -> dict:
        try:
            if not os.path.exists(self.path):
                return {}
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            states = {}
            for umo, d in (data or {}).items():
                try:
                    states[str(umo)] = TurnState.from_dict(d)
                except Exception:
                    continue
            return states
        except Exception:
            return {}

    def save(self, states: dict) -> None:
        with self._lock:
            try:
                os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(
                        {k: v.to_dict() for k, v in states.items()},
                        f, ensure_ascii=False, indent=1,
                    )
                os.replace(tmp, self.path)
            except Exception:
                pass
