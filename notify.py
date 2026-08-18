"""Windowsのトースト通知（プッシュ通知）を送るための共通ヘルパー"""
from pathlib import Path

from winotify import Notification, audio

APP_ID = "ToolBox"


def notify(title: str, message: str, error: bool = False, folder: str | Path | None = None) -> None:
    # folderを指定すると、通知本体をクリックした時にそのフォルダをエクスプローラーで開く
    launch = Path(folder).resolve().as_uri() if folder else ""
    toast = Notification(app_id=APP_ID, title=title, msg=message, duration="short", launch=launch)
    toast.set_audio(audio.SMS if error else audio.Default, loop=False)
    toast.show()
