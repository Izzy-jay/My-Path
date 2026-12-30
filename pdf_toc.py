"""Local PDF outline, text extraction, and manual chapter parsing."""
from pathlib import Path
import re

HEADING = re.compile(r"^\s*(?:chapter\s+\S.*|\d+(?:\.\d+)*[.)]?\s+\S.*)", re.I)


def _reader(path):
    from pypdf import PdfReader
    reader=PdfReader(path)
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValueError("This PDF is password protected.")
    return reader


def _entries(reader):
    entries=[]
    def visit(items):
        for item in items:
            if isinstance(item,list):
                visit(item)
            else:
                try:
                    page=reader.get_destination_page_number(item)
                    title=str(item.title).strip()
                    if title and page is not None and page>=0:
                        entries.append((title,page+1))
                except (AttributeError,ValueError,KeyError,TypeError):
                    continue
    visit(reader.outline)
    if not entries:
        for index in range(min(100,len(reader.pages))):
            for line in (reader.pages[index].extract_text() or "").splitlines():
                line=line.strip()
                if len(line)<=180 and HEADING.match(line):
                    entries.append((line,index+1))
    unique=[]
    seen=set()
    for title,page in entries:
        key=(title,page)
        if key not in seen:
            seen.add(key)
            unique.append((title,page))
    return unique


def parse_pdf(path):
    return _entries(_reader(path))


def extract_pdf(path):
    """Return TOC entries plus page-addressable text for each section."""
    reader=_reader(path)
    entries=_entries(reader)
    if not entries:
        return []
    page_count=len(reader.pages)
    ranges=[]
    needed=set()
    for index,(title,start) in enumerate(entries):
        next_start=entries[index+1][1] if index+1<len(entries) else page_count+1
        end=max(start,min(page_count,next_start-1))
        ranges.append((title,start,end))
        needed.update(range(start,end+1))

    # Some PDFs contain multiple bookmarks on the same page. Extract each page once
    # and reuse it when building adjacent section records.
    page_text={}
    for page_number in sorted(needed):
        page_text[page_number]=(reader.pages[page_number-1].extract_text() or "").strip()
    return [{"title":title,"page":start,"end_page":end,
             "pages":[{"page":page_number,"text":page_text[page_number]}
                      for page_number in range(start,end+1) if page_text[page_number]]}
            for title,start,end in ranges]


def parse_manual(text):
    entries=[]
    for line in text.splitlines():
        if not line.strip():
            continue
        title,separator,page=line.rpartition("|")
        if not separator or not title.strip() or not page.strip().isdigit() or int(page)<1:
            raise ValueError("Use one Title | Page line per entry, with positive page numbers.")
        entries.append((title.strip(),int(page)))
    if not entries:
        raise ValueError("Enter at least one chapter.")
    return entries
