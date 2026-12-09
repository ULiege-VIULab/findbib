"""User settings and folders.

* data folder   : the .bib files that findbib searches (each user chooses it);
                  default ``platformdirs.user_data_dir("findbib")``, i.e.
                  ~/Library/Application Support/findbib (macOS),
                  ~/.local/share/findbib (Linux), %LOCALAPPDATA%\\findbib (Windows).
* config file   : ``user_config_dir("findbib")/config.json``.
* index (cache) : ``user_cache_dir("findbib")/index-<hash>.sqlite``, one per data
                  folder; it can always be deleted and is rebuilt automatically.

Precedence for the data folder: ``--data-dir`` > ``$FINDBIB_DATA_DIR`` >
config.json > default.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from typing import List, Optional

from platformdirs import user_cache_dir, user_config_dir, user_data_dir

APP = "findbib"
DEFAULT_UPDATE_URL = "https://find.uliege.be/bib/manifest.json"
DEFAULT_LIB_URL = "https://findbib.uliege.be/lib/MANIFEST.json"
FETCHED_FILE = "findbib-fetched.bib"


def config_path() -> str:
    return os.path.join(user_config_dir(APP, appauthor=False), "config.json")


def default_data_dir() -> str:
    return user_data_dir(APP, appauthor=False)


@dataclass
class Config:
    data_dir: Optional[str] = None
    #: manifests read by ``findbib update`` (see docs/manifest.md)
    update_urls: List[str] = field(default_factory=lambda: [DEFAULT_UPDATE_URL])
    #: manifest of the findbib library read by ``findbib lib`` (see packages.py)
    lib_url: str = DEFAULT_LIB_URL
    #: append entries fetched online to <data_dir>/findbib-fetched.bib,
    #: which makes them searchable and works as a cache
    save_fetched: bool = True
    #: "raw" (macros kept), "long" or "short"
    mode: str = "raw"
    port: int = 8517                    # 0: pick a free port

    def resolved_data_dir(self, override: Optional[str] = None) -> str:
        d = override or os.environ.get("FINDBIB_DATA_DIR") or self.data_dir or default_data_dir()
        return os.path.abspath(os.path.expanduser(d))


def load_config() -> Config:
    try:
        with open(config_path(), encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return Config()
    known = {k: v for k, v in raw.items() if k in Config.__dataclass_fields__}
    return Config(**known)


def save_config(cfg: Config) -> None:
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(asdict(cfg), f, indent=2)
    os.replace(tmp, path)


def index_path(data_dir: str) -> str:
    h = hashlib.sha256(os.path.abspath(data_dir).encode("utf-8")).hexdigest()[:16]
    return os.path.join(user_cache_dir(APP, appauthor=False), f"index-{h}.sqlite")
