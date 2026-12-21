"""Check original worksheet drawings and the tables accompanying them."""
import posixpath
import re
import struct
from binascii import crc32
from datetime import date, datetime
from io import BytesIO
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from openpyxl.utils import get_column_letter

from .common import require

NS = {
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
ANCHORS = {f"{{{NS['xdr']}}}{kind}Anchor" for kind in ("oneCell", "twoCell", "absolute")}


def reader_input(path):
    # openpyxl reads drawing targets literally before we can inspect the original.
    # Only build a reader copy when internal targets need URI decoding.
    with ZipFile(path) as package:
        replacements = {}
        for name in package.namelist():
            if not name.endswith(".rels"):
                continue
            data = package.read(name)
            if b"%" not in data:
                continue
            root = ET.fromstring(data)
            for link in root:
                if link.get("TargetMode", "Internal") == "Internal" and "%" in link.get("Target", ""):
                    link.set("Target", unquote(link.attrib["Target"], errors="strict"))
                    replacements[name] = root
        if not replacements:
            return path
        copy = BytesIO()
        with ZipFile(copy, "w") as writer:
            for item in package.infolist():
                root = replacements.get(item.filename)
                writer.writestr(item, package.read(item) if root is None else ET.tostring(root))
        copy.seek(0)
        return copy


def related(package, source, rid, kind):
    folder, name = posixpath.split(source)
    path = posixpath.join(folder, "_rels", name + ".rels")
    matches = [r for r in ET.fromstring(package.read(path)) if r.get("Id") == rid]
    require(len(matches) == 1 and matches[0].get("Type", "").endswith("/" + kind)
            and matches[0].get("TargetMode", "Internal") == "Internal",
            f"invalid {kind} relationship {rid} in {path}")
    target = posixpath.join(folder, unquote(matches[0].attrib["Target"], errors="strict"))
    return posixpath.normpath(target).lstrip("/")


def png_dimensions(data):
    offset, size, pixels = 8, (0, 0), False
    while offset + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + length
        if end + 4 > len(data) or crc32(data[offset + 4:end]) != struct.unpack_from(">I", data, end)[0]:
            break
        if offset == 8:
            if kind != b"IHDR" or length != 13:
                break
            size = struct.unpack_from(">II", data, offset + 8)
        if kind == b"IDAT" and length:
            pixels = True
        if kind == b"IEND":
            return size if pixels and not length else (0, 0)
        offset = end + 4
    return 0, 0


def dimensions(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return png_dimensions(data)
    if data.startswith(b"\xff\xd8\xff") and b"\xff\xd9" in data:
        offset = 2
        while offset + 4 <= len(data) and data[offset] == 255:
            marker = data[offset + 1]
            if marker == 255:
                offset += 1
                continue
            size = int.from_bytes(data[offset + 2:offset + 4], "big")
            if size < 2 or offset + 2 + size > len(data) or marker in (0xda, 0xd9):
                break
            if 0xc0 <= marker <= 0xcf and marker not in (0xc4, 0xc8, 0xcc) and size >= 8:
                height, width = struct.unpack_from(">HH", data, offset + 5)
                return width, height
            offset += size + 2
    return 0, 0


def check_image(package, path, versions, limitations):
    require(path.startswith("xl/media/") and path in package.namelist(), f"missing image {path}")
    data = package.read(path)
    require(min(dimensions(data)) > 0, f"invalid image {path}")
    try:
        from PIL import Image, __version__
    except ImportError:
        note = "Pillow unavailable, image decode verification was structural only"
        if note not in limitations:
            limitations.append(note)
        return
    versions["Pillow"] = __version__
    with Image.open(BytesIO(data)) as image:
        image.verify()
    with Image.open(BytesIO(data)) as image:
        image.load()


def positive_extent(anchor):
    if anchor.tag.endswith("}twoCellAnchor"):
        # Compare cell indices first, then offsets within the same cell.
        def marker(end, axis):
            prefix = f"xdr:{end}/xdr:{axis}"
            return (int(anchor.findtext(prefix, namespaces=NS)),
                    int(anchor.findtext(prefix + "Off", "0", NS)))

        try:
            return all(marker("to", axis) > marker("from", axis) for axis in ("col", "row"))
        except (TypeError, ValueError):
            return False
    ext = anchor.find("xdr:ext", NS)
    return ext is not None and all(int(ext.get(axis, "0")) > 0 for axis in ("cx", "cy"))


def visible_pictures(parent):
    for tag, properties in (("pic", "nvPicPr"), ("grpSp", "nvGrpSpPr")):
        for shape in parent.findall("xdr:" + tag, NS):
            props = shape.find(f"xdr:{properties}/xdr:cNvPr", NS)
            if props is not None and props.get("hidden", "").lower() in ("1", "true"):
                continue
            if tag == "pic":
                yield shape
            else:
                yield from visible_pictures(shape)


def worksheet_drawings(package, book, sheets):
    owners, drawings = {}, {}
    for sheet in book.worksheets:
        name = sheet.title
        part = related(package, "xl/workbook.xml", sheets[name].attrib[REL + "id"], "worksheet")
        drawings[name] = set()
        for link in ET.fromstring(package.read(part)).findall("s:drawing", NS):
            drawing = related(package, part, link.attrib[REL + "id"], "drawing")
            owner = owners.setdefault(drawing, name)
            require(owner == name, f"shared drawing {drawing} on {owner} and {name}")
            drawings[name].add(drawing)
    return drawings


def count_images(package, drawings, versions, limitations):
    paths = set()
    for drawing in drawings:
        for anchor in ET.fromstring(package.read(drawing)):
            if anchor.tag not in ANCHORS or not positive_extent(anchor):
                continue
            for pic in visible_pictures(anchor):
                blip = pic.find("xdr:blipFill/a:blip", NS)
                if blip is not None and REL + "embed" in blip.attrib:
                    paths.add(related(package, drawing, blip.attrib[REL + "embed"], "image"))
    for path in sorted(paths):
        check_image(package, path, versions, limitations)
    return len(paths)


def check_table(entry, sheet, values, ref, canonical, check):
    name = sheet.title
    if "freeze_panes" in entry:
        pane = sheet.sheet_view.pane
        boundary = None
        if pane is not None and pane.state in ("frozen", "frozenSplit"):
            boundary = get_column_letter(int(pane.xSplit or 0) + 1) + str(int(pane.ySplit or 0) + 1)
        require(boundary == entry["freeze_panes"],
                f"{name} expected frozen pane {entry['freeze_panes']}")
    table = entry["table"]
    keys, metrics = table["key_columns"], table["metric_columns"]
    fields = canonical["keys"]
    scope = entry.get("scope", {"grain": name} if "grain" in fields else {})
    require(set(keys) | set(scope) == set(fields), f"{name} invalid key coverage")
    require(set(metrics) == set(canonical["value_columns"]), f"{name} invalid metric coverage")
    expected = {key for key, row in ref.items() if all(row[k] == v for k, v in scope.items())}
    require(expected, f"{name} empty scope")

    header, start = table["header_row"], table.get("start_col", 1)
    columns = {}
    for col in range(start, sheet.max_column + 1):
        label = sheet.cell(header, col).value
        if label is not None:
            require(label not in columns, f"{name} duplicate header {label}")
            columns[label] = col
    labels = [*keys.values(), *metrics.values()]
    require(len(set(labels)) == len(labels), f"{name} repeated column mapping")
    percentages = table.get("percent_columns", [])
    for label in labels + percentages:
        require(label in columns, f"{name} missing header {label}")

    seen = set()
    for row in range(header + 1, sheet.max_row + 1):
        key = dict(scope)
        for field, label in keys.items():
            value = values.cell(row, columns[label]).value
            require(value is not None and str(value).strip(), f"{name} blank key at row {row}")
            if isinstance(value, datetime):
                value = value.date()
            key[field] = value.isoformat() if isinstance(value, date) else str(value)
        index = tuple(key[k] for k in fields)
        require(index in expected, f"{name} extra key {index}")
        require(index not in seen, f"{name} duplicate key {index}")
        seen.add(index)
        for metric, label in metrics.items():
            cell = values.cell(row, columns[label])
            check(cell.value, {"metric": metric}, key, f"{name}!{cell.coordinate}")
        for label in percentages:
            cell = sheet.cell(row, columns[label])
            code = re.sub(r'"[^"]*"|\\.', "", cell.number_format)
            require("%" in code, f"{name}!{cell.coordinate} expected percentage format")
    require(seen == expected, f"{name} missing keys {expected - seen}")


def verify_embedded(path, entries, book, values, ref, canonical, check, versions, limitations):
    counts = []
    with ZipFile(path) as package:
        workbook = "xl/workbook.xml"
        sheets = {node.attrib["name"]: node
                  for node in ET.fromstring(package.read(workbook)).findall("s:sheets/s:sheet", NS)}
        drawings = worksheet_drawings(package, book, sheets)
        for entry in entries:
            name = entry["sheet"]
            require(name in sheets, f"missing sheet {name}")
            require(sheets[name].get("state", "visible") == "visible", f"hidden sheet {name}")
            check_table(entry, book[name], values[name], ref, canonical, check)
            count = count_images(package, drawings[name], versions, limitations)
            require(count >= entry["min_plots"], f"{name} only {count} anchored images")
            counts.append(f"{name}={count}")
    return ", ".join(counts)
