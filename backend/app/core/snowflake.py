"""雪花算法（Snowflake）ID 生成器。

生成 64 位整数 ID，结构（标准 Twitter Snowflake）：
  - 1 位符号位（固定 0）
  - 41 位毫秒时间戳（相对自定义纪元）
  - 5 位数据中心 ID
  - 5 位工作节点 ID
  - 12 位序列号

同一毫秒内单节点最多生成 4096 个 ID；不同节点（datacenter / worker 不同）
生成的 ID 全局唯一，且整体趋势递增（利于数据库索引）。

对外以「字符串」形式暴露 ID（next_id_str），避免 JavaScript 的 Number
类型在 > 2^53 时丢失精度。所有表主键、外键均存为 VARCHAR 字符串。
"""
from __future__ import annotations

import threading
import time

from app.config.settings import settings

# 自定义纪元：2024-01-01T00:00:00Z（毫秒）。调整它可重置时间窗口。
EPOCH_MS = 1_704_067_200_000

WORKER_BITS = 5
DATACENTER_BITS = 5
SEQUENCE_BITS = 12

MAX_WORKER_ID = (1 << WORKER_BITS) - 1          # 31
MAX_DATACENTER_ID = (1 << DATACENTER_BITS) - 1  # 31
MAX_SEQUENCE = (1 << SEQUENCE_BITS) - 1         # 4095

TIMESTAMP_SHIFT = SEQUENCE_BITS + WORKER_BITS + DATACENTER_BITS  # 22
DATACENTER_SHIFT = SEQUENCE_BITS + WORKER_BITS                  # 17
WORKER_SHIFT = SEQUENCE_BITS                                    # 12

# 允许的时钟回拨容忍范围（毫秒），超出则拒绝生成以避免 ID 冲突。
CLOCK_ROLLBACK_MS = 5


class Snowflake:
    """线程安全的雪花 ID 生成器。"""

    def __init__(
        self,
        worker_id: int = 1,
        datacenter_id: int = 1,
        epoch: int = EPOCH_MS,
    ) -> None:
        if not (0 <= worker_id <= MAX_WORKER_ID):
            raise ValueError(f"worker_id 必须在 0~{MAX_WORKER_ID} 之间")
        if not (0 <= datacenter_id <= MAX_DATACENTER_ID):
            raise ValueError(f"datacenter_id 必须在 0~{MAX_DATACENTER_ID} 之间")
        self.worker_id = worker_id
        self.datacenter_id = datacenter_id
        self.epoch = epoch
        self._lock = threading.Lock()
        self._last_timestamp = -1
        self._sequence = 0

    @staticmethod
    def _now_ms() -> int:
        return time.time_ns() // 1_000_000

    def _wait_next_millis(self, last_ts: int) -> int:
        ts = self._now_ms()
        while ts <= last_ts:
            ts = self._now_ms()
        return ts

    def next_id(self) -> int:
        with self._lock:
            ts = self._now_ms()

            # 时钟回拨处理
            if ts < self._last_timestamp:
                diff = self._last_timestamp - ts
                if diff <= CLOCK_ROLLBACK_MS:
                    time.sleep(diff / 1000.0)
                    ts = self._now_ms()
                if ts < self._last_timestamp:
                    raise RuntimeError(
                        f"时钟回拨过大，拒绝生成 ID（回拨 {diff}ms）"
                    )

            if ts == self._last_timestamp:
                self._sequence = (self._sequence + 1) & MAX_SEQUENCE
                if self._sequence == 0:
                    # 当前毫秒序列号耗尽，自旋等待下一毫秒
                    ts = self._wait_next_millis(self._last_timestamp)
            else:
                self._sequence = 0

            self._last_timestamp = ts

            return (
                ((ts - self.epoch) << TIMESTAMP_SHIFT)
                | (self.datacenter_id << DATACENTER_SHIFT)
                | (self.worker_id << WORKER_SHIFT)
                | self._sequence
            )

    def next_id_str(self) -> str:
        return str(self.next_id())


# 进程级单例：worker_id / datacenter_id 来自配置，便于多实例部署时区分节点。
# 单实例（开发/默认）使用默认值即可；多实例请为每个节点配置不同的
# SNOWFLAKE_WORKER_ID / SNOWFLAKE_DATACENTER_ID。
snowflake = Snowflake(
    worker_id=getattr(settings, "SNOWFLAKE_WORKER_ID", 1),
    datacenter_id=getattr(settings, "SNOWFLAKE_DATACENTER_ID", 1),
)


def next_id() -> int:
    return snowflake.next_id()


def next_id_str() -> str:
    return snowflake.next_id_str()
