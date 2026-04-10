from unittest.mock import Mock

from app.workflows.books.tasks.assign_bib_info.helpers import image_helpers


def test_get_images_for_extraction_encodes_only_non_none_images(monkeypatch) -> None:
    monkeypatch.setattr(
        image_helpers,
        "encode_image",
        lambda image: f"encoded:{image}",
    )

    result = image_helpers.get_images_for_extraction(["img1", None, "img2"])

    assert result == ["encoded:img1", "encoded:img2"]


def test_download_images_skips_missing_images() -> None:
    storage = Mock()
    storage.download_image.side_effect = [None, "img-b", "img-c"]

    result = image_helpers.download_images(storage, ["a.jpg", "b.jpg", "c.jpg"])

    assert result == ["img-b", "img-c"]
    assert storage.download_image.call_count == 3
