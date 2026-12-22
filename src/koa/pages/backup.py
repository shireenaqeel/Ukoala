"""Back up / restore: the whole progress database as one downloadable file."""

from datetime import datetime

from nicegui import ui

from koa import accounts, cloud, db
from koa.ml import ear_profile
from koa.pages import art, fx
from koa.pages.common import refresh_hud

MAX_BACKUP_BYTES = 50 * 1024 * 1024


def _facts(summary: dict) -> str:
    parts = [f"{summary['xp']:,} XP", f"{summary['chords']} chord{'s' if summary['chords'] != 1 else ''} learned",
             f"{summary['leaves']:,} leaves", f"{summary['plans']} plan{'s' if summary['plans'] != 1 else ''}",
             f"{summary['songs']} song{'s' if summary['songs'] != 1 else ''} completed"]
    return " · ".join(parts)


def backup_filename(now: datetime) -> str:
    return f"ukoala-progress-{now:%Y-%m-%d}{db.BACKUP_EXT}"


@ui.refreshable
def backup_card() -> None:
    """The 'Keep your progress safe' card on the Progress page."""
    with ui.card().classes("w-full gap-3"):
        with ui.row().classes("items-center gap-3 no-wrap"):
            art.icon("safe", 44)
            with ui.column().classes("gap-0"):
                ui.label("Keep your progress safe").classes("koa-section")
                ui.label(("Everything saves to your account automatically as you practise. Download a backup "
                          "now and then to keep your own copy."
                          if accounts.enabled() else
                          "Everything saves automatically on this computer as you practise. Download a backup "
                          "now and then, so you can bring it back after a reinstall or move to another computer.")
                         ).classes("text-sm text-gray-500")
        last = db.get_state("last_backup")
        ui.label(f"Last backup: {last}" if last else "No backup yet.").classes("text-sm font-bold").style(
            "color:var(--euc-d)" if last else "color:#A44A35").mark("backup-last")
        if not accounts.enabled():
            ui.label(f"Saved in {db.db_path()}").classes("text-xs text-gray-400 break-all")
        with ui.row().classes("gap-3 flex-wrap"):
            ui.button("Download backup", icon="download", on_click=download).props("unelevated").mark("backup-download")
            ui.button("Restore from a backup", icon="restore", on_click=lambda: upload.run_method("pickFiles")).props(
                "outline").mark("backup-restore")
        upload = ui.upload(auto_upload=True, max_files=1, max_file_size=MAX_BACKUP_BYTES,
                           on_upload=lambda e: _on_upload(e, upload)).props(
            f'accept="{db.BACKUP_EXT},.db"').classes("hidden")


def download() -> None:
    now = datetime.now()
    stamp = now.strftime("%Y-%m-%d %H:%M")
    db.set_state("last_backup", stamp)
    ui.download(db.export_backup(stamp), backup_filename(now),
                media_type="application/octet-stream")
    fx.toast("download", "Backup downloaded", "Keep the file somewhere safe, like cloud storage.", "euc")
    backup_card.refresh()


async def _on_upload(e, upload) -> None:
    upload.reset()
    await offer_restore(await e.file.read())


async def offer_restore(data: bytes) -> None:
    """Check an uploaded backup and ask before replacing the current progress."""
    try:
        backup = db.inspect_backup(data)
    except db.BackupError as exc:
        ui.notify(str(exc), type="negative", position="top")
        return
    current = db.progress_summary()
    with ui.dialog() as dialog, ui.card().classes("gap-3 p-6").style("max-width:520px"):
        with ui.row().classes("items-center gap-3 no-wrap"):
            art.icon("safe", 40)
            ui.label("Restore this backup?").classes("koa-section")
        made = f" from {backup['made_at']}" if backup.get("made_at") else ""
        ui.label(f"Backup{made}").classes("font-extrabold mt-1")
        ui.label(_facts(backup)).classes("text-sm")
        ui.label("Your progress now").classes("font-extrabold mt-1")
        ui.label(_facts(current)).classes("text-sm")
        ui.label("Your current progress will be replaced. "
                 + ("Download a backup of it first if you might want it back." if cloud.enabled() else
                    "A safety copy is kept next to the progress file, in case you change your mind.")).classes("text-sm text-gray-500 mt-1")
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat")
            ui.button("Replace my progress", on_click=lambda: _restore(data, dialog)).props(
                "unelevated color=negative").mark("backup-confirm")
    dialog.open()


def _restore(data: bytes, dialog) -> None:
    try:
        db.restore_backup(data, datetime.now().strftime("%Y%m%d-%H%M%S"))
    except db.BackupError as exc:
        ui.notify(str(exc), type="negative", position="top")
        return
    ear_profile.apply()  # the recogniser learns from the restored recordings
    dialog.close()
    refresh_hud()
    fx.toast("safe", "Progress restored", "Welcome back!", "euc")
    ui.timer(1.2, ui.navigate.reload, once=True)
