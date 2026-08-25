# -*- coding: utf-8 -*-
"""
微光-对话轮数闸门（Turn Gate）- 主入口 v0.1.0

为 bot 之间的自动对话（如 小光 ↔ 亚托莉）加上成本闸门：
- 只对配置的受监控 UMO 会话生效，其余会话完全不受影响。
- 每个窗口限制回复轮数（LLM 调用次数），到顶后发送一条免费收尾提示并拦截，
  之后同窗口内静默拦截——提示即最终告别，无额外缓冲，避免「拜拜」循环烧钱。
- 窗口间隔可调（默认 10 小时），同一 UMO 内两次消息间隔超过该值自动开启
  新一轮对话并重置计数。

核心原则：拦截走 event.stop_event()（不触发 LLM、不产生费用）；
收尾提示用 event.send() 直发固定文本（免费、双方可见）。
"""
import os

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter, MessageChain
from astrbot.api.message_components import Plain
from astrbot.api.star import Context, Star, register
from astrbot.core.star.star_tools import StarTools

from .core.limiter import TurnLimiter, Decision
from .core.storage import JsonStorage


@register(
    "astrbot_plugin_turn_gate",
    "Lumielle",
    "对话轮数闸门：为 bot 之间的自动对话加上成本闸门，轮数到顶自动收尾告别。",
    "1.0.0",
)
class TurnGatePlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        try:
            data_dir = StarTools.get_data_dir("astrbot_plugin_turn_gate")
        except Exception:
            data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
        os.makedirs(data_dir, exist_ok=True)
        self.limiter = TurnLimiter(JsonStorage(os.path.join(data_dir, "turn_state.json")))
        logger.info("[TurnGate] 对话轮数闸门已初始化，数据目录: %s", data_dir)

    # ---------- 配置读取 ----------
    def _cfg_dict(self) -> dict:
        c = self.config
        if isinstance(c, dict):
            return c
        try:
            return dict(c)
        except Exception:
            return {}

    def _target_umos(self) -> set:
        """受监控 UMO 列表（支持 list 或逗号分隔字符串，均兼容）。"""
        umos = self._cfg_dict().get("target_umos", []) or []
        if isinstance(umos, str):
            umos = [u.strip() for u in umos.replace("，", ",").split(",") if u.strip()]
        elif isinstance(umos, (list, tuple)):
            umos = [str(u).strip() for u in umos if str(u).strip()]
        else:
            umos = []
        return set(umos)

    # ---------- 事件入口 ----------
    @filter.event_message_type(
        filter.EventMessageType.GROUP_MESSAGE | filter.EventMessageType.PRIVATE_MESSAGE,
        priority=-100,  # 尽早介入，在 LLM 处理前完成拦截
    )
    async def on_message(self, event: AstrMessageEvent):
        cfg = self._cfg_dict()
        if not cfg.get("enabled", True):
            return

        umo = event.unified_msg_origin
        if not umo or umo not in self._target_umos():
            return  # 非受监控会话，完全放行

        try:
            max_rounds = int(cfg.get("max_rounds", 15) or 15)
        except Exception:
            max_rounds = 15
        try:
            gap_min = float(cfg.get("window_gap_minutes", 600) or 600)
        except Exception:
            gap_min = 600

        decision = self.limiter.decide(
            umo,
            max_rounds=max_rounds,
            window_gap_seconds=gap_min * 60,
        )

        if decision == Decision.PASS:
            return  # 正常放行，由官方管线处理

        if decision == Decision.FAREWELL_AND_STOP:
            text = str(cfg.get("farewell_message", "") or "").strip()
            if text:
                try:
                    await event.send(MessageChain([Plain(text)]))
                except Exception as e:
                    logger.warning(f"[TurnGate] 收尾提示发送失败: {e}")
            logger.info(
                f"[TurnGate] 对话 {umo} 已到轮数上限，已发送收尾提示并拦截后续回复"
            )
        else:
            logger.debug(f"[TurnGate] 对话 {umo} 已满额，静默拦截")

        # 拦截本条消息：不触发 LLM、不产生费用
        event.stop_event()
