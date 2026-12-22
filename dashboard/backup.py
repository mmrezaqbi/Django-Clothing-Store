"""
Export / restore of everything the panel stores, as a ZIP of CSV files (one per table) plus the uploaded media.

Restore writes with querysets, never Model.save(): no signal runs, so no SMS is sent, no redirect is made and the
stored dates stay as they were. It is one transaction: a file that does not fit changes nothing.
"""
import csv
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from django.apps import apps
from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management.color import no_style
from django.db import DatabaseError, connection, models, transaction
from django.utils import timezone

from config.uploads import IMAGE_EXTENSIONS, VIDEO_EXTENSIONS
from payments.crypto import decrypt, encrypt
from payments.fields import EncryptedCharField

FORMAT = 1
NULL = "\\N"
FORMULA = ("=", "+", "-", "@", "\t", "\r", "'")       # a spreadsheet would run a cell that starts like this
# every type the upload check accepts (so no accepted picture or video is left out of a backup), and PDF
MEDIA_TYPES = set().union(VIDEO_EXTENSIONS, *IMAGE_EXTENSIONS.values(), {".pdf"})
SKIP = {"contenttypes.contenttype", "auth.permission", "sessions.session"}

# scope -> (tables of the export, tables they point to: added only where missing, never overwritten)
SCOPES = {
    "products": (("shop.product", "shop.productvariant", "shop.productprice", "shop.productimage",
                  "shop.sizechartrow", "shop.product_categories", "shop.product_sizes", "shop.product_colors"),
                 ("shop.category", "shop.brand", "shop.color", "shop.size", "shop.garment")),
    "categories": (("shop.category",), ()),
    "articles": (("blog.articlecategory", "blog.article", "blog.articleimage", "blog.article_categories",
                  "blog.article_related_products"), ()),
}


class BackupError(Exception):
    pass


def all_models():
    return {m._meta.label_lower: m for m in apps.get_models(include_auto_created=True)
            if m._meta.label_lower not in SKIP and m._meta.managed and not m._meta.proxy}


def _models(scope):
    """(label -> model, labels that are only dependencies)"""
    found = all_models()
    if scope == "all":
        return found, set()
    main, extra = SCOPES[scope]
    return {label: found[label] for label in (*extra, *main)}, set(extra)


# ---------------------------------------------------------------- one cell
def _encode(field, value):
    if value is None:
        return NULL
    if field.is_relation and field.related_model is ContentType:
        kind = ContentType.objects.get_for_id(value)
        return f"{kind.app_label}.{kind.model}"
    if field.is_relation and field.related_model is Permission:
        item = Permission.objects.select_related("content_type").get(pk=value)
        return f"{item.content_type.app_label}.{item.content_type.model}.{item.codename}"
    if isinstance(field, models.JSONField):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(field, EncryptedCharField):
        return encrypt(value)                           # the file never holds a secret in plain text
    if isinstance(value, bool):
        return "1" if value else "0"
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, (str, models.fields.files.FieldFile)):
        text = str(value)
        if text.startswith(FORMULA):
            return "'" + text
        return "\\" + text if text.startswith("\\") else text
    return str(value)


def _decode(field, cell):
    if cell == NULL:
        return None
    if field.is_relation and field.related_model is ContentType:
        app, _, model = cell.partition(".")
        return ContentType.objects.get_by_natural_key(app, model).pk
    if field.is_relation and field.related_model is Permission:
        app, model, codename = cell.split(".", 2)
        return Permission.objects.get_by_natural_key(codename, app, model).pk
    if cell.startswith("'") or cell.startswith("\\\\"):
        cell = cell[1:]
    if isinstance(field, models.JSONField):
        return json.loads(cell)
    if isinstance(field, EncryptedCharField):
        return decrypt(cell)
    target = field.target_field if field.is_relation else field
    if isinstance(target, (models.CharField, models.TextField, models.FileField)):
        return cell
    return target.to_python(cell)


# ---------------------------------------------------------------- export
def _file_fields(model):
    return [f.attname for f in model._meta.concrete_fields if isinstance(f, models.FileField)]


def _text_media(value):
    """Uploaded files that a text (article body, description ...) shows by their address."""
    if not isinstance(value, str) or settings.MEDIA_URL not in value:
        return set()
    return {unquote(n) for n in re.findall(re.escape(settings.MEDIA_URL) + r"""([^"'\s()<>?#,\\]+)""", value)}


def _media_file(name):
    """The file of this name inside MEDIA_ROOT, or None."""
    root = Path(settings.MEDIA_ROOT).resolve()
    path = (root / name).resolve()
    return path if root in path.parents and path.is_file() else None


def export(scope, with_media=True):
    """An open temporary file holding the ZIP."""
    chosen, extra = _models(scope)
    target = tempfile.TemporaryFile()
    media, counts, missing = set(), {}, []
    with transaction.atomic(), zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for label, model in chosen.items():
            fields = model._meta.concrete_fields
            text = io.StringIO()
            writer = csv.writer(text)
            writer.writerow([f.attname for f in fields])
            counts[label] = 0
            for row in model._base_manager.order_by("pk").values(*[f.attname for f in fields]).iterator(2000):
                writer.writerow([_encode(f, row[f.attname]) for f in fields])
                media.update(row[name] for name in _file_fields(model) if row[name])
                for value in row.values():
                    media.update(_text_media(value))
                counts[label] += 1
            archive.writestr(f"data/{label}.csv", text.getvalue().encode("utf-8-sig"))    # BOM: Excel reads Persian
        if with_media:
            root = Path(settings.MEDIA_ROOT)
            if scope == "all" and root.is_dir():       # also files that no row names (image copies ...)
                media.update(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
            for name in sorted(media):
                path = _media_file(name)
                if path is None or path.suffix.lower() not in MEDIA_TYPES:
                    if not Path(name).name.startswith("."):
                        missing.append(name)
                    continue
                archive.write(path, f"media/{name}", compress_type=zipfile.ZIP_STORED)
            if missing:                                 # never leave a file out silently
                archive.writestr("missing-files.txt", "\n".join(missing))
        archive.writestr("manifest.json", json.dumps(
            {"format": FORMAT, "scope": scope, "created": timezone.now().isoformat(), "rows": counts,
             "missing": missing}, indent=1))
    target.seek(0)
    return target


# ---------------------------------------------------------------- restore
def _read(archive, scope):
    try:
        manifest = json.loads(archive.read("manifest.json"))
        if manifest["format"] != FORMAT:
            raise BackupError("نسخهٔ این فایل پشتیبانی نمی‌شود.")
        if manifest["scope"] != scope:
            raise BackupError("این فایل مربوط به بخش دیگری است.")
        chosen, extra = _models(scope)
        tables = {}
        csv.field_size_limit(50_000_000)
        for label in chosen:
            if f"data/{label}.csv" in archive.namelist():
                text = archive.read(f"data/{label}.csv").decode("utf-8-sig")
                tables[label] = list(csv.DictReader(io.StringIO(text, newline="")))
    except (KeyError, ValueError, TypeError, csv.Error) as exc:
        raise BackupError("این فایل، خروجی معتبر این پنل نیست.") from exc
    return chosen, extra, tables


def _ordered(chosen):
    """Parents before the tables that point to them, so changed ids can be followed."""
    done, order = set(), []

    def visit(label, path=()):
        if label in done or label in path:
            return
        for f in chosen[label]._meta.concrete_fields:
            if f.is_relation and f.related_model._meta.label_lower in chosen:
                visit(f.related_model._meta.label_lower, (*path, label))
        done.add(label)
        order.append(label)

    for label in chosen:
        visit(label)
    return order


def _unique_sets(model):
    meta = model._meta
    sets = [[f.attname] for f in meta.concrete_fields if f.unique and not f.primary_key]
    sets += [[meta.get_field(n).attname for n in names] for names in meta.unique_together]
    sets += [[meta.get_field(n).attname for n in c.fields] for c in meta.constraints
             if isinstance(c, models.UniqueConstraint) and c.fields and c.condition is None]
    return sets


def _existing(model, values):
    """The stored row that is this row: same unique value (slug, name ...), else same id."""
    rows = model._base_manager.all()
    for names in _unique_sets(model):
        if all(values.get(n) not in (None, "") for n in names):
            found = rows.filter(**{n: values[n] for n in names}).values_list("pk", flat=True).first()
            if found is not None:
                return found
    pk = values[model._meta.pk.attname]
    return pk if rows.filter(pk=pk).exists() else None


def _parents_first(model, rows):
    """For a table that points to itself (category -> parent category)."""
    own = [f.attname for f in model._meta.concrete_fields if f.is_relation and f.related_model is model]
    if not own:
        return rows
    key = model._meta.pk.attname
    by_id, seen, order = {r[key]: r for r in rows}, set(), []

    def visit(row):
        if row[key] in seen:
            return
        seen.add(row[key])
        for name in own:
            if row.get(name) in by_id:
                visit(by_id[row[name]])
        order.append(row)

    for row in rows:
        visit(row)
    return order


def _write(model, values, pk):
    manager = model._base_manager
    if pk is None:                                      # not here yet: add it under its own id
        pk = values[model._meta.pk.attname]
        manager.bulk_create([model(**values)])          # sets "created at" to now ...
    manager.filter(pk=pk).update(                       # ... so the stored values are written after it
        **{k: v for k, v in values.items() if k != model._meta.pk.attname})
    return pk


def _load(chosen, extra, tables, replace):
    ids, counts, written = {}, {}, {}
    if replace:
        for label, model in chosen.items():
            model._base_manager.all()._raw_delete(connection.alias)     # foreign keys are checked at commit
    for label in _ordered(chosen):
        if label not in tables:
            continue
        model = chosen[label]
        key = model._meta.pk.attname
        fields = {f.attname: f for f in model._meta.concrete_fields}
        rows = [{n: _decode(fields[n], c) for n, c in row.items() if n in fields} for row in tables[label]]
        mine = ids.setdefault(label, {})
        for values in _parents_first(model, rows):
            for name, f in fields.items():
                if f.is_relation and values.get(name) is not None:
                    values[name] = ids.get(f.related_model._meta.label_lower, {}).get(values[name], values[name])
            old = values[key]
            found = None if replace else _existing(model, values)
            if found is not None:
                values[key] = found
            if label in extra and found is not None:
                mine[old] = found
                continue
            mine[old] = _write(model, values, found)
            written.setdefault(label, []).append(mine[old])
            counts[label] = counts.get(label, 0) + 1
    return counts, written


def _drop_dangling(chosen, written):
    """A part of the site may point at things that are not here (an author, a related product)."""
    for label, pks in written.items():
        model = chosen[label]
        for f in model._meta.concrete_fields:
            if not f.is_relation:
                continue
            rows = model._base_manager.filter(pk__in=pks, **{f"{f.attname}__isnull": False})
            missing = rows.exclude(**{f"{f.attname}__in": f.related_model._base_manager.values("pk")})
            if f.null:
                missing.update(**{f.attname: None})
            else:
                missing._raw_delete(connection.alias)


def _restore_media(archive):
    root = Path(settings.MEDIA_ROOT).resolve()
    saved = 0
    for name in archive.namelist():
        parts = PurePosixPath(name).parts
        if len(parts) < 2 or parts[0] != "media" or name.endswith("/"):
            continue
        # only pictures and videos, inside MEDIA_ROOT: an uploaded file must never become code on the server
        if any(p.startswith(".") or "\\" in p or ":" in p for p in parts[1:]):
            continue
        path = root.joinpath(*parts[1:]).resolve()
        if root not in path.parents or path.suffix.lower() not in MEDIA_TYPES:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(archive.read(name))
        saved += 1
    return saved


def _missing_media(chosen, written):
    """Files that restored rows name but that are not on this server."""
    names = set()
    for label, pks in written.items():
        model = chosen[label]
        columns = [f.attname for f in model._meta.concrete_fields
                   if isinstance(f, (models.FileField, models.TextField, models.JSONField))]
        for row in model._base_manager.filter(pk__in=pks).values_list(*columns) if columns else ():
            for column, value in zip(columns, row):
                if isinstance(model._meta.get_field(column), models.FileField):
                    names.update([value] if value else [])
                else:
                    names.update(_text_media(value))
    return sorted(n for n in names if _media_file(n) is None)


def _make_image_copies(chosen, written):
    from shop.images import make_derivatives
    for label, pks in written.items():
        model = chosen[label]
        names = [f.name for f in model._meta.concrete_fields if isinstance(f, models.ImageField)]
        for obj in model._base_manager.filter(pk__in=pks) if names else ():
            for name in names:
                make_derivatives(getattr(obj, name))


def restore(source, scope, replace=False):
    """
    Merge (default): rows of the file are added or written over the matching ones; nothing is deleted.
    Replace (whole-site backup only): the site becomes exactly what the file holds.
    Returns {"rows": {table: count}, "media": count, "missing": [file names]}.
    """
    try:
        archive = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as exc:
        raise BackupError("فایل باید ZIP باشد.") from exc
    with archive:
        chosen, extra, tables = _read(archive, scope)
        if replace:
            users = tables.get("auth.user", [])
            if scope != "all" or set(tables) != set(chosen):
                raise BackupError("جایگزینی کامل فقط با خروجی کامل همین نسخهٔ سایت ممکن است.")
            if not any(u.get("is_superuser") == "1" and u.get("is_active") == "1" for u in users):
                raise BackupError("در این فایل هیچ مدیر فعالی نیست؛ جایگزینی انجام نشد.")
        try:
            with transaction.atomic():
                counts, written = _load(chosen, extra, tables, replace)
                if scope != "all":
                    _drop_dangling(chosen, written)
                with connection.cursor() as cursor:
                    for sql in connection.ops.sequence_reset_sql(no_style(), list(chosen.values())):
                        cursor.execute(sql)
                connection.check_constraints()
        except (DatabaseError, ValidationError, ValueError, KeyError, TypeError,
                ContentType.DoesNotExist, Permission.DoesNotExist) as exc:
            raise BackupError(f"{type(exc).__name__}: {str(exc)[:300]}") from exc
        media = _restore_media(archive)
    _make_image_copies(chosen, written)
    cache.clear()
    return {"rows": counts, "media": media, "missing": _missing_media(chosen, written)}
