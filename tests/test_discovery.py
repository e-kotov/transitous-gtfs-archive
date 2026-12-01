import pytest
from src.discovery import parse_directory_listing, enrich_file_metadata, list_subdirectory_files

SAMPLE_HTML = """
<html>
<head><title>Index of /</title></head>
<body>
<h1>Index of /</h1><hr><pre><a href="../">../</a>
<a href="data/">data/</a>                                              21-Jan-2026 01:09                   -
<a href="ae_Dubai-RTA.gtfs.zip">ae_Dubai-RTA.gtfs.zip</a>                              30-Dec-2025 19:56            14481006
<a href="al_tirana.gtfs.zip">al_tirana.gtfs.zip</a>                                 16-Jan-2026 17:06             2321260
<a href="non-gtfs-file.txt">non-gtfs-file.txt</a>                                  16-Jan-2026 17:06             12345
<a href="au-nsw_Transport-for-New-South-Wales-complete.gtfs.zip">au-nsw_Transport-for-New-South-Wales-complete.g..&gt;</a> 20-Jan-2026 19:30           204766164
</pre>
</body>
</html>
"""

def test_parse_directory_listing():
    files = parse_directory_listing(SAMPLE_HTML)
    
    assert len(files) == 3
    
    assert files[0]['filename'] == "ae_Dubai-RTA.gtfs.zip"
    assert files[0]['last_modified'] == "30-Dec-2025 19:56"
    
    assert files[1]['filename'] == "al_tirana.gtfs.zip"
    assert files[1]['last_modified'] == "16-Jan-2026 17:06"
    
    # Test truncated text but full href
    assert files[2]['filename'] == "au-nsw_Transport-for-New-South-Wales-complete.gtfs.zip"
    assert files[2]['last_modified'] == "20-Jan-2026 19:30"

def test_enrich_file_metadata():
    discovered = [
        {'filename': 'ae_Dubai-RTA.gtfs.zip', 'last_modified': '30-Dec-2025 19:56'},
        {'filename': 'new_feed.gtfs.zip', 'last_modified': '21-Jan-2026 10:00'}
    ]
    
    license_data = [
        {
            'name': 'Dubai RTA',
            'filename': 'ae_Dubai-RTA.gtfs.zip',
            'country_code': 'ae',
            'url': 'http://example.com/dubai.zip'
        }
    ]
    
    enriched = enrich_file_metadata(discovered, license_data)
    
    assert len(enriched) == 2
    
    # Case 1: Match found
    meta1 = next(m for m in enriched if m['filename'] == 'ae_Dubai-RTA.gtfs.zip')
    assert meta1['name'] == 'Dubai RTA'
    assert meta1['source_last_modified'] == '30-Dec-2025 19:56'
    assert meta1['metadata_source'] == 'license_and_directory'
    
    # Case 2: No match in license.json
    meta2 = next(m for m in enriched if m['filename'] == 'new_feed.gtfs.zip')
    assert meta2['name'] == 'new_feed'
    assert meta2['source_last_modified'] == '21-Jan-2026 10:00'
    assert meta2['metadata_source'] == 'directory_only'
    assert meta2['country_code'] == 'new'
    assert meta1['in_license_list'] is True
    assert meta2['in_license_list'] is False


# Mirror listing: a directory is the first entry after ../ and there is no
# config/licence file (raw snapshot layout)
MIRROR_HTML = """<html><body><pre><a href="../">../</a>
<a href="ad_Andorra-Bus.gtfs.zip">ad_Andorra-Bus.gtfs.zip</a>                            29-Nov-2026 10:14              258348
<a href="it_trenitalia.netex.zip">it_trenitalia.netex.zip</a>                            29-Nov-2026 03:00            99999999
<a href="land-polygons-complete-4326.zip">land-polygons-complete-4326.zip</a>            01-Nov-2026 02:00           900000000
<a href="li_LIEmobil.gtfs.zip">li_LIEmobil.gtfs.zip</a>                               28-Nov-2026 02:00             1234567
</pre></body></html>"""


def test_mirror_listing_keeps_first_entry_and_uses_base_url():
    files = parse_directory_listing(MIRROR_HTML)
    assert [f['filename'] for f in files] == ['ad_Andorra-Bus.gtfs.zip', 'it_trenitalia.netex.zip', 'li_LIEmobil.gtfs.zip']

    base = "https://mirror.traines.eu/transitous-gtfs/2026-11-30/"
    enriched = enrich_file_metadata(files, [{'filename': 'li_LIEmobil.gtfs.zip', 'url': 'https://example.com/li.zip'}], base_url=base)
    li = next(m for m in enriched if m['filename'] == 'li_LIEmobil.gtfs.zip')
    ad = next(m for m in enriched if m['filename'] == 'ad_Andorra-Bus.gtfs.zip')
    assert li['url'] == base + 'li_LIEmobil.gtfs.zip'
    assert li['source_url'] == 'https://example.com/li.zip'
    assert ad['url'] == base + 'ad_Andorra-Bus.gtfs.zip'
    assert ad['in_license_list'] is False


def test_list_subdirectory_files():
    html = """<pre><a href="../">../</a>
<a href="at.lua">at.lua</a>   19-Jan-2026 01:00   1035
<a href="sub/">sub/</a>   19-Jan-2026 01:00   -
<a href="de-DELFI.lua">de-DELFI.lua</a>   19-Jan-2026 01:00   2546
<a href="notes.txt">notes.txt</a>   19-Jan-2026 01:00   10
</pre>"""
    assert list_subdirectory_files(html, '.lua') == ['at.lua', 'de-DELFI.lua']
