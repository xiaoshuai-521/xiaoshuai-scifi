"""公共配置：剪映草稿根目录、ffmpeg 查找、依赖导入。

三个环境变量可以覆盖默认值：

- ``XS_DRAFT_ROOT``     剪映草稿根目录。默认取 ``%LOCALAPPDATA%\\JianyingPro\\User Data\\
  Projects\\com.lveditor.draft``；如果你的草稿库在别处（例如 D 盘），必须指过去。
- ``XS_JIANYING_APPS``  剪映安装目录。默认 ``%LOCALAPPDATA%\\JianyingPro\\Apps``，用于找
  剪映自带的 ffmpeg.exe；装了多个版本时取版本号最大的那个。
- ``XS_SITE_PACKAGES``  额外的 site-packages 路径（虚拟环境没激活、或依赖装在别处时）。
"""
import glob
import os
import sys
from pathlib import Path


def _local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))


DRAFT_ROOT = os.environ.get("XS_DRAFT_ROOT") or str(
    _local_appdata() / "JianyingPro/User Data/Projects/com.lveditor.draft")
JIANYING_APPS = os.environ.get("XS_JIANYING_APPS") or str(
    _local_appdata() / "JianyingPro/Apps")

_extra = os.environ.get("XS_SITE_PACKAGES")
if _extra and _extra not in sys.path:
    sys.path.insert(0, _extra)


def _version(path: str) -> tuple:
    name = os.path.basename(os.path.dirname(path))
    return tuple(int(part) if part.isdigit() else 0 for part in name.split("."))


def find_ffmpeg() -> str:
    """用剪映自带的 ffmpeg（这类安装通常不写系统 PATH）。"""
    found = glob.glob(os.path.join(JIANYING_APPS, "*", "ffmpeg.exe"))
    if not found:
        raise FileNotFoundError(
            f"在 {JIANYING_APPS} 下找不到 ffmpeg.exe；"
            "用 XS_JIANYING_APPS 指向剪映安装目录，或安装 imageio-ffmpeg")
    return max(found, key=_version)
