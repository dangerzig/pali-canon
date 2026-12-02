"""PTS Jātaka: only the canonical verses are collated (fix 2026-11)."""
import json
from pathlib import Path

import pytest

import extract_jataka_gathas as ej

HTML = """<b>[page 003]</b><BR>
&nbsp;&nbsp;<b>JaNi_1:&nbsp;&nbsp;Jātikoṭisahassehi pamāṇarahitaṃ hitaṃ</b><BR>
dvāraṃ vivarāpetuṃ paṭhamaṃ gātham āha:<BR>
&nbsp;&nbsp;<span class="blue">Ja_IV,1.1(=301).1:&nbsp;Vivaratha imāsaṃ dvāraṃ, nagaraṃ pavisantu<BR>
&nbsp;&nbsp;&nbsp;Aruṇarājassa sīhena susatthena surakkhitaṃ Nandisenenā 'ti. || Ja_IV:1 ||</span><BR>
&nbsp;&nbsp;&nbsp;Tattha Aruṇarājassā 'ti so hi rajje patiṭṭhito.<BR>
&nbsp;&nbsp;<span class="blue">Ja_IV,1.1(=301).2:&nbsp;&#8216;Jayo Kaliṅgānaṃ asayhasāhinaṃ,<BR>
parājayo anayo Assakānaṃ',</span><BR>
<b>[page 007]</b><BR>
<i>  1. Cullakāliṅgajātaka. (301.)  7</i><BR>
<span class="blue">&nbsp;&nbsp;icc-eva te bhāsitaṃ brahmacāri,<BR>
na ujjubhūtā vitathaṃ bhaṇantīti. || Ja_IV:2 ||</span><BR>
&nbsp;Tattha asayhasāhinan ti asayhaṃ dussahaṃ.<BR>
"""


def test_verses_only_with_page_break_continuation():
    ex = ej.extract_from_html(HTML)
    lines = ex["text"].split("\n")
    assert len(lines) == 2
    assert lines[0].startswith("Vivaratha imāsaṃ dvāraṃ") and lines[0].endswith("Nandisenenā 'ti.")
    assert lines[1].startswith("‘Jayo Kaliṅgānaṃ") and lines[1].endswith("bhaṇantīti.")
    assert "Tattha" not in ex["text"] and "Jātikoṭi" not in ex["text"]   # commentary, Nidānakathā
    assert "Ja_" not in ex["text"] and "Cullakāliṅga" not in ex["text"]  # refs, running head
    v = ex["verses"]
    assert (v[0]["jataka"], v[0]["verse_no"], v[0]["page"]) == (301, 1, 3)
    assert v[1]["end_ref"] == "Ja_IV:2"
    assert ex["n_nidanakatha_verses"] == 1


JA3 = Path(__file__).parent.parent / "data" / "gretil-parsed" / "kn" / "jataka3.json"


@pytest.mark.corpus
@pytest.mark.skipif(not JA3.exists(), reason="GRETIL parsed data absent")
def test_jataka_files_are_verses_only():
    d = json.loads(JA3.read_text())
    assert d["gathas_only"] and d["word_count"] < 0.2 * d["words_with_commentary"]
    assert d["text"].startswith("Vivaratha imāsaṃ dvāraṃ")
