import json
import threading
import tempfile
import os
import queue
from datetime import datetime

# I would like to consider entire logBase task is in antoher thread to run
class logBase(threading.Thread):
    def __init__(self, log_path: str):
        super(logBase, self).__init__()
        self.job_queue = queue.Queue(maxsize=16)
        self.log_path = log_path
        self.error: Exception | None = None

    def run(self) -> None:
        # 哨兵在所有记录之后到达，确保退出前排空队列。写入错误在主线程报告。
        while True:
            job = self.job_queue.get()
            try:
                if job is None:
                    return
                self._process_and_store(job)
            except Exception as exc:
                self.error = exc
            finally:
                self.job_queue.task_done()

    def _process_and_store(self, job: dict):
        """Process and store a log job in json format
        expected keys in job: [timestamp in Y-M-D, job_info, submitted, button_type]
        """

        if not os.path.exists(self.log_path):
            os.makedirs(self.log_path, exist_ok=True)
        
        # Construct the file path after ensuring directory exists
        storage_path = os.path.join(self.log_path, f"{job['timestamp']}_log.json")

        records = self._load_existing_records(storage_path)
        records.append(job)

        with tempfile.NamedTemporaryFile(mode="w", dir=self.log_path, encoding="utf-8", delete=False) as f:
            tmp = f.name
            try:
                json.dump(records, f, ensure_ascii=False, indent=2)
            except Exception:
                f.close()
                os.unlink(tmp)
                raise
        try:
            os.replace(tmp, storage_path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _load_existing_records(self, storage_path: str) -> list[dict]:
        """
        Load existing records from a daily file.
        Supports:
        1) Standard JSON array (preferred format)
        2) Legacy concatenated JSON objects (best-effort migration)
        """
        if not os.path.exists(storage_path):
            return []

        with open(storage_path, 'r', encoding='utf-8') as f:
            raw = f.read().strip()

        if not raw:
            return []

        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                return [parsed]
            return []
        except json.JSONDecodeError:
            pass

        decoder = json.JSONDecoder()
        idx = 0
        size = len(raw)
        records: list[dict] = []

        while idx < size:
            while idx < size and raw[idx].isspace():
                idx += 1
            if idx >= size:
                break
            try:
                obj, next_idx = decoder.raw_decode(raw, idx)
                if isinstance(obj, dict):
                    records.append(obj)
                idx = next_idx
            except json.JSONDecodeError as exc:
                raise ValueError("旧日志不完整，已保留原文件") from exc

        return records

    def add_log_job(self, job: dict):

        timestamp = datetime.now().strftime("%Y-%m-%d")
        job['timestamp'] = timestamp
        self.job_queue.put(dict(job))
    
    def stop(self) -> None:
        self.job_queue.put(None)
        self.join()
        if self.error:
            raise RuntimeError("投递日志写入失败") from self.error
