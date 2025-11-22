import time
from collections import defaultdict
from typing import Dict, List

class PerformanceTracker:
    def __init__(self) -> None:
        self.metrics: Dict[str, List[Dict[str, float]]] = defaultdict(list)
        self.windows = {
            "short": 300,
            "medium": 3600,
            "long": 86400,
        }

    async def record_inference(
        self,
        model_name: str,
        latency_ms: float,
        cost_cents: float,
        success: bool,
        quality_score: float,
    ) -> None:
        record = {
            "timestamp": time.time(),
            "latency_ms": latency_ms,
            "cost_cents": cost_cents,
            "success": success,
            "quality_score": quality_score,
        }
        self.metrics[model_name].append(record)
        self._cleanup_old_records(model_name)

    def get_performance_summary(self, model_name: str, window: str = "medium") -> Dict:
        window_seconds = self.windows[window]
        cutoff_time = time.time() - window_seconds
        recent_records = [
            record
            for record in self.metrics[model_name]
            if record["timestamp"] >= cutoff_time
        ]

        if not recent_records:
            return {}

        return {
            "total_requests": len(recent_records),
            "success_rate": sum(r["success"] for r in recent_records)
            / len(recent_records),
            "avg_latency_ms": sum(r["latency_ms"] for r in recent_records)
            / len(recent_records),
            "avg_cost_cents": sum(r["cost_cents"] for r in recent_records)
            / len(recent_records),
            "avg_quality": sum(r["quality_score"] for r in recent_records)
            / len(recent_records),
        }

    def _cleanup_old_records(self, model_name: str) -> None:
        cutoff_time = time.time() - self.windows["long"]
        self.metrics[model_name] = [
            record
            for record in self.metrics[model_name]
            if record["timestamp"] >= cutoff_time
        ]