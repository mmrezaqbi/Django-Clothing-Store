"""For files too large for the browser: `manage.py backup_data export site.zip` / `restore site.zip`."""
import shutil

from django.core.management.base import BaseCommand, CommandError

from dashboard import backup


class Command(BaseCommand):
    help = "Export or restore the panel data as a ZIP of CSV files."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=("export", "restore"))
        parser.add_argument("path")
        parser.add_argument("--scope", choices=("all", *backup.SCOPES), default="all")
        parser.add_argument("--replace", action="store_true", help="delete what the file does not hold")

    def handle(self, *args, action, path, scope, replace, **options):
        try:
            if action == "export":
                with backup.export(scope) as source, open(path, "wb") as target:
                    shutil.copyfileobj(source, target)
                self.stdout.write(self.style.SUCCESS(f"Written: {path}"))
            else:
                result = backup.restore(path, scope, replace=replace)
                self.stdout.write(self.style.SUCCESS(f"Rows: {sum(result['rows'].values())}, files: {result['media']}"))
        except (backup.BackupError, OSError) as exc:
            raise CommandError(str(exc))
