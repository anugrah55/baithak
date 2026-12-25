"""Files the client writes: saved replies, so re-runs are free, and a log of every call."""

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from baithak.llm.types import CallRequest, ProviderReply


class ReplyCache:
    """Replies on disk, one file each, named after everything that could change the answer."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def path_for(self, request: CallRequest) -> Path:
        # The job's name is only a label for the log, so it does not affect the match.
        parts = json.dumps(request.model_dump(exclude={"job"}), sort_keys=True, ensure_ascii=False)
        name = hashlib.sha256(parts.encode()).hexdigest()
        return self.folder / name[:2] / f"{name}.json"

    def get(self, request: CallRequest) -> ProviderReply | None:
        try:
            saved = json.loads(self.path_for(request).read_text(encoding="utf-8"))
            return ProviderReply.model_validate(saved["reply"])
        except (FileNotFoundError, KeyError, TypeError, ValueError, ValidationError):
            return None

    def put(self, request: CallRequest, reply: ProviderReply) -> None:
        path = self.path_for(request)
        path.parent.mkdir(parents=True, exist_ok=True)
        saved = {"request": request.model_dump(), "reply": reply.model_dump()}
        # Write beside the target, then swap it in, so a crash cannot leave half a file.
        draft = path.with_suffix(f".{os.getpid()}.tmp")
        draft.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
        draft.replace(path)


class CallLog:
    """One JSON line per call, written as soon as the call ends."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, entry: dict[str, Any]) -> None:
        line = {"at": datetime.now().astimezone().isoformat(timespec="milliseconds"), **entry}
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(line, ensure_ascii=False) + "\n")
