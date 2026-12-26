"""Tiny dependency-free .xlsx (Office Open XML) writer with styles, merges and column widths."""
import io
import re
import zipfile
from xml.sax.saxutils import escape


def col_letter(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def ref(row: int, col: int) -> str:
    return f"{col_letter(col)}{row}"


def _clean_text(v: str) -> str:
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", v)


class Sheet:
    def __init__(self, name: str):
        self.name = name
        self.cells = {}
        self.widths = {}
        self.heights = {}
        self.merges = []
        self.freeze = None

    def set(self, row, col, value, style=0):
        self.cells[(row, col)] = (value, style)

    def merge(self, r1, c1, r2, c2):
        self.merges.append(f"{ref(r1, c1)}:{ref(r2, c2)}")

    def xml(self) -> str:
        out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
               '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">']
        if self.freeze:
            r, c = self.freeze
            out.append('<sheetViews><sheetView workbookViewId="0">'
                       f'<pane xSplit="{c - 1}" ySplit="{r - 1}" topLeftCell="{ref(r, c)}" state="frozen"/>'
                       '</sheetView></sheetViews>')
        out.append('<sheetFormatPr defaultRowHeight="15"/>')
        if self.widths:
            out.append("<cols>")
            for c in sorted(self.widths):
                out.append(f'<col min="{c}" max="{c}" width="{self.widths[c]}" customWidth="1"/>')
            out.append("</cols>")
        out.append("<sheetData>")
        rows = sorted({r for r, _ in self.cells} | set(self.heights))
        for r in rows:
            attrs = f' ht="{self.heights[r]}" customHeight="1"' if r in self.heights else ""
            out.append(f'<row r="{r}"{attrs}>')
            for c in sorted(c for rr, c in self.cells if rr == r):
                value, style = self.cells[(r, c)]
                s = f' s="{style}"' if style else ""
                if value is None or value == "":
                    out.append(f'<c r="{ref(r, c)}"{s}/>')
                elif isinstance(value, (int, float)) and not isinstance(value, bool):
                    out.append(f'<c r="{ref(r, c)}"{s}><v>{value}</v></c>')
                else:
                    txt = escape(_clean_text(str(value)))
                    out.append(f'<c r="{ref(r, c)}"{s} t="inlineStr"><is><t xml:space="preserve">{txt}</t></is></c>')
            out.append("</row>")
        out.append("</sheetData>")
        if self.merges:
            out.append(f'<mergeCells count="{len(self.merges)}">')
            out.extend(f'<mergeCell ref="{m}"/>' for m in self.merges)
            out.append("</mergeCells>")
        out.append('<pageMargins left="0.4" right="0.4" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>')
        out.append('<pageSetup orientation="landscape" fitToWidth="1"/>')
        out.append("</worksheet>")
        return "".join(out)


class Workbook:
    def __init__(self):
        self.sheets = []
        self._fonts = ['<font><sz val="11"/><name val="Calibri"/></font>']
        self._fills = ['<fill><patternFill patternType="none"/></fill>',
                       '<fill><patternFill patternType="gray125"/></fill>']
        self._borders = ['<border><left/><right/><top/><bottom/><diagonal/></border>',
                         '<border><left style="thin"><color rgb="FFCBD5E1"/></left><right style="thin">'
                         '<color rgb="FFCBD5E1"/></right><top style="thin"><color rgb="FFCBD5E1"/></top>'
                         '<bottom style="thin"><color rgb="FFCBD5E1"/></bottom><diagonal/></border>']
        self._xfs = ['<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>']
        self._style_cache = {}

    def add_sheet(self, name: str) -> Sheet:
        name = re.sub(r"[\[\]:*?/\\]", "-", name)[:31] or "Sheet"
        base, i = name, 2
        existing = {s.name.lower() for s in self.sheets}
        while name.lower() in existing:
            suffix = f" ({i})"
            name = base[:31 - len(suffix)] + suffix
            i += 1
        sheet = Sheet(name)
        self.sheets.append(sheet)
        return sheet

    def style(self, bold=False, italic=False, size=11, color="1F2937", fill=None, border=False,
              h=None, v="center", wrap=False, rotate=0) -> int:
        key = (bold, italic, size, color, fill, border, h, v, wrap, rotate)
        if key in self._style_cache:
            return self._style_cache[key]
        font = (f'<font>{"<b/>" if bold else ""}{"<i/>" if italic else ""}<sz val="{size}"/>'
                f'<color rgb="FF{color.lstrip("#").upper()}"/><name val="Calibri"/></font>')
        if font not in self._fonts:
            self._fonts.append(font)
        font_id = self._fonts.index(font)
        fill_id = 0
        if fill:
            fx = (f'<fill><patternFill patternType="solid"><fgColor rgb="FF{fill.lstrip("#").upper()}"/>'
                  '<bgColor indexed="64"/></patternFill></fill>')
            if fx not in self._fills:
                self._fills.append(fx)
            fill_id = self._fills.index(fx)
        align = "<alignment"
        if h:
            align += f' horizontal="{h}"'
        if v:
            align += f' vertical="{v}"'
        if wrap:
            align += ' wrapText="1"'
        if rotate:
            align += f' textRotation="{rotate}"'
        align += "/>"
        xf = (f'<xf numFmtId="0" fontId="{font_id}" fillId="{fill_id}" borderId="{1 if border else 0}" xfId="0" '
              f'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">{align}</xf>')
        self._xfs.append(xf)
        idx = len(self._xfs) - 1
        self._style_cache[key] = idx
        return idx

    def _styles_xml(self) -> str:
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<fonts count="{len(self._fonts)}">{"".join(self._fonts)}</fonts>'
                f'<fills count="{len(self._fills)}">{"".join(self._fills)}</fills>'
                f'<borders count="{len(self._borders)}">{"".join(self._borders)}</borders>'
                '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                f'<cellXfs count="{len(self._xfs)}">{"".join(self._xfs)}</cellXfs>'
                '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
                '</styleSheet>')

    def to_bytes(self) -> bytes:
        if not self.sheets:
            self.add_sheet("Sheet1")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            overrides = "".join(
                f'<Override PartName="/xl/worksheets/sheet{i}.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                for i in range(1, len(self.sheets) + 1))
            z.writestr("[Content_Types].xml",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                       '<Default Extension="xml" ContentType="application/xml"/>'
                       '<Override PartName="/xl/workbook.xml" '
                       'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                       '<Override PartName="/xl/styles.xml" '
                       'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                       f'{overrides}</Types>')
            z.writestr("_rels/.rels",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       '<Relationship Id="rId1" '
                       'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
                       'Target="xl/workbook.xml"/></Relationships>')
            sheets_xml = "".join(
                f'<sheet name="{escape(s.name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                for i, s in enumerate(self.sheets, 1))
            z.writestr("xl/workbook.xml",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                       f'<sheets>{sheets_xml}</sheets></workbook>')
            rels = "".join(
                f'<Relationship Id="rId{i}" '
                'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
                f'Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(self.sheets) + 1))
            n = len(self.sheets) + 1
            rels += (f'<Relationship Id="rId{n}" '
                     'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
                     'Target="styles.xml"/>')
            z.writestr("xl/_rels/workbook.xml.rels",
                       '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                       f'{rels}</Relationships>')
            z.writestr("xl/styles.xml", self._styles_xml())
            for i, s in enumerate(self.sheets, 1):
                z.writestr(f"xl/worksheets/sheet{i}.xml", s.xml())
        return buf.getvalue()
