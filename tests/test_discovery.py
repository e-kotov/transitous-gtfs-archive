import pytest
from src.discovery import parse_directory_listing, enrich_file_metadata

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
