"""Carry an edition's own footnotes from a volume file into per-text files.

parse_thai.py and parse_bjt.py keep each printed edition's footnotes in a
'notes' list beside the volume 'text' (offset = character offset of the
footnote reference in 'text'). The splitters (split_thai.py, split_bjt.py)
cut per-sutta / per-text files out of the volume text as plain slices; this
module finds a slice's position in its volume and returns the notes whose
reference falls inside it, with offsets rebased to the slice.

Notes are not used by the collator. They are kept so that the editions' own
variant notes can later be added to the apparatus.
"""

_volumes = []   # list of (text, notes) registered by the splitters


def register_volume(text: str, notes: list) -> None:
    """Remember a loaded volume so later slices of it can find their notes."""
    if notes:
        _volumes.append((text, notes))


def notes_for_slice(slice_text: str) -> list:
    """Notes whose reference lies inside slice_text (offsets rebased).

    slice_text is matched against registered volume texts after stripping
    leading/trailing whitespace (the splitters save text.strip()). Notes
    without an anchored offset cannot be placed and are not returned.
    """
    s = slice_text.strip()
    if not s:
        return []
    for text, notes in _volumes:
        start = text.find(s)
        if start < 0:
            continue
        end = start + len(s)
        out = []
        for n in notes:
            off = n.get('offset')
            if off is not None and start <= off <= end:
                m = dict(n)
                m['offset'] = off - start
                out.append(m)
        return out
    return []


def reset() -> None:
    _volumes.clear()
