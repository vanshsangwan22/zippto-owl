from unittest.mock import Mock, patch

from src.data_loader import PUBLIC_DATASET_URL, download_public_dataset


def test_public_dataset_download_reads_a_zip_from_the_challenge_url():
    response = Mock(content=b"PK\x03\x04challenge-archive")
    with patch("src.data_loader.requests.get", return_value=response) as mocked_get:
        result = download_public_dataset(timeout=7)

    assert mocked_get.call_args.args[0] == PUBLIC_DATASET_URL
    assert mocked_get.call_args.kwargs["timeout"] == 7
    response.raise_for_status.assert_called_once_with()
    assert result.startswith(b"PK")


def test_public_dataset_download_rejects_non_zip_content():
    with patch("src.data_loader.requests.get", return_value=Mock(content=b"not a zip")):
        try:
            download_public_dataset()
        except ValueError as exc:
            assert "did not return a ZIP" in str(exc)
        else:
            raise AssertionError("Expected a non-ZIP response to be rejected")
