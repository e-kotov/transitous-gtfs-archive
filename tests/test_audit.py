"""
Tests for the audit module.
"""

import pytest
from unittest.mock import patch, MagicMock

from src.audit import get_allowed_feeds, fetch_license_json, generate_feed_report


# Sample license.json data for testing (List format)
SAMPLE_LICENSE_DATA = [
    {
        "human_name": "Allowed Feed 1",
        "source": "https://example.com/feed1.zip",
        "spdx_license_identifier": "CC-BY-4.0"
    },
    {
        "human_name": "Allowed Feed 2",
        "source": "https://example.com/feed2.zip",
        "spdx_license_identifier": "ODbL-1.0"
    },
    {
        "human_name": "Restricted Feed",
        "source": "https://example.com/restricted.zip",
        "spdx_license_identifier": "Proprietary"
    },
    {
        "human_name": "Unknown License Feed",
        "source": "https://example.com/unknown.zip",
        "spdx_license_identifier": "UNKNOWN"
    },
    {
        "human_name": "No License Feed",
        "source": "https://example.com/nolicense.zip"
        # Missing spdx_license_identifier
    }
]


class TestGetAllowedFeeds:
    """Tests for get_allowed_feeds function."""
    
    def test_keeps_every_feed_regardless_of_license(self):
        """All feeds are archived; licences are recorded, not used to filter."""
        allowed = get_allowed_feeds(SAMPLE_LICENSE_DATA)
        names = [f["name"] for f in allowed]

        assert names == [
            "Allowed Feed 1", "Allowed Feed 2", "Restricted Feed",
            "Unknown License Feed", "No License Feed",
        ]
        assert allowed[2]["license"] == {"type": "Proprietary"}
        assert allowed[4]["license"] == {"type": ""}

    def test_include_all_when_no_filter(self):
        """When exclude_restricted=False, include all feeds."""
        allowed = get_allowed_feeds(SAMPLE_LICENSE_DATA, exclude_restricted=False)
        
        assert len(allowed) == 5


class TestFetchLicenseJson:
    """Tests for fetch_license_json function."""
    
    @patch('src.audit.requests.get')
    def test_successful_fetch(self, mock_get):
        """Should return parsed JSON list on success."""
        mock_response = MagicMock()
        mock_response.json.return_value = []
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response
        
        result = fetch_license_json("https://example.com/license.json")
        
        assert result == []
        mock_get.assert_called_once()
    
    @patch('src.audit.requests.get')
    def test_raises_on_http_error(self, mock_get):
        """Should raise on HTTP errors."""
        import requests
        mock_get.side_effect = requests.RequestException("Network error")
        
        with pytest.raises(requests.RequestException):
            fetch_license_json("https://example.com/license.json")


class TestGenerateFeedReport:
    """Tests for generate_feed_report function."""
    
    def test_report_contains_counts(self):
        """Report should include feed counts."""
        report = generate_feed_report(SAMPLE_LICENSE_DATA)
        
        assert "Total feeds discovered: 5" in report
        assert "Feeds prepared for archival: 5" in report

    def test_report_lists_allowed_feeds(self):
        """Report should list allowed feed names."""
        report = generate_feed_report(SAMPLE_LICENSE_DATA)
        
        assert "Allowed Feed 1" in report
        assert "Allowed Feed 2" in report
