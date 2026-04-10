from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.schemas.workflow.image import PageType
from app.services.image_service import ImageService


@pytest.fixture
def repo() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def service(repo: AsyncMock) -> ImageService:
    return ImageService(image_repository=repo)


def make_image(*, image_id: int, page_type: PageType | None) -> SimpleNamespace:
    return SimpleNamespace(id=image_id, page_type=page_type)


@pytest.mark.asyncio
async def test_get_images_by_book_id_uses_default_filter_and_maps_results(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.get_images_by_book_id.return_value = [
        make_image(image_id=1, page_type=PageType.TITLE_PAGE),
        make_image(image_id=2, page_type=None),
    ]

    images = await service.get_images_by_book_id(11)

    repo.get_images_by_book_id.assert_awaited_once_with(11, True)
    assert [img.image_id for img in images] == [1, 2]
    assert [img.page_type for img in images] == [PageType.TITLE_PAGE, None]


@pytest.mark.asyncio
async def test_get_images_by_book_id_passes_explicit_exclude_flag(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.get_images_by_book_id.return_value = []

    await service.get_images_by_book_id(11, exclude_fiducial=False)

    repo.get_images_by_book_id.assert_awaited_once_with(11, False)


@pytest.mark.asyncio
async def test_get_image_by_id_returns_none_when_missing(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.get_image_by_id.return_value = None

    image = await service.get_image_by_id(999)

    assert image is None


@pytest.mark.asyncio
async def test_get_image_by_id_maps_repository_entity(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.get_image_by_id.return_value = make_image(
        image_id=15,
        page_type=PageType.UNKNOWN,
    )

    image = await service.get_image_by_id(15)

    assert image is not None
    assert image.image_id == 15
    assert image.page_type == PageType.UNKNOWN


@pytest.mark.asyncio
async def test_get_fiducial_image_by_book_id_returns_first_match(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.get_fiducial_image_by_book_id.return_value = [
        make_image(image_id=10, page_type=PageType.FIDUCIAL),
        make_image(image_id=11, page_type=PageType.FIDUCIAL),
    ]

    image = await service.get_fiducial_image_by_book_id(20)

    assert image is not None
    assert image.image_id == 10
    assert image.page_type == PageType.FIDUCIAL


@pytest.mark.asyncio
async def test_get_fiducial_image_by_book_id_returns_none_when_no_match(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.get_fiducial_image_by_book_id.return_value = []

    image = await service.get_fiducial_image_by_book_id(20)

    assert image is None


@pytest.mark.asyncio
async def test_update_image_page_type_returns_none_without_repository_call(
    service: ImageService, repo: AsyncMock
) -> None:
    updated = await service.update_image_page_type(12, None)

    assert updated is None
    repo.update_image_page_type.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_image_page_type_returns_none_when_repository_missing(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.update_image_page_type.return_value = None

    updated = await service.update_image_page_type(12, PageType.END_PAGE)

    assert updated is None


@pytest.mark.asyncio
async def test_update_image_page_type_maps_updated_image(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.update_image_page_type.return_value = make_image(
        image_id=12,
        page_type=PageType.END_PAGE,
    )

    updated = await service.update_image_page_type(12, PageType.END_PAGE)

    assert updated is not None
    assert updated.image_id == 12
    assert updated.page_type == PageType.END_PAGE
    repo.update_image_page_type.assert_awaited_once_with(12, PageType.END_PAGE)


@pytest.mark.asyncio
async def test_update_book_images_classification_short_circuits_empty_input(
    service: ImageService, repo: AsyncMock
) -> None:
    updated = await service.update_book_images_classification(7, [])

    assert updated == []
    repo.update_image_page_type_batch.assert_not_awaited()


@pytest.mark.asyncio
async def test_update_book_images_classification_maps_batch_update_results(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.update_image_page_type_batch.return_value = [
        make_image(image_id=1, page_type=PageType.TITLE_PAGE),
        make_image(image_id=2, page_type=None),
    ]

    payload = [(1, PageType.TITLE_PAGE.value), (2, None)]
    updated = await service.update_book_images_classification(7, payload)

    repo.update_image_page_type_batch.assert_awaited_once_with(7, payload)
    assert [img.image_id for img in updated] == [1, 2]
    assert [img.page_type for img in updated] == [PageType.TITLE_PAGE, None]


@pytest.mark.asyncio
async def test_create_book_image_maps_repository_response(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.create_book_image.return_value = make_image(
        image_id=51,
        page_type=PageType.FIDUCIAL,
    )

    created = await service.create_book_image(9, PageType.FIDUCIAL)

    repo.create_book_image.assert_awaited_once_with(9, PageType.FIDUCIAL)
    assert created.image_id == 51
    assert created.page_type == PageType.FIDUCIAL


@pytest.mark.asyncio
async def test_create_book_images_maps_repository_response(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.create_book_images.return_value = [
        make_image(image_id=60, page_type=None),
        make_image(image_id=61, page_type=None),
    ]

    created = await service.create_book_images(9, 2)

    repo.create_book_images.assert_awaited_once_with(9, 2)
    assert [img.image_id for img in created] == [60, 61]
    assert [img.page_type for img in created] == [None, None]


@pytest.mark.asyncio
async def test_delete_book_image_delegates_to_repository(
    service: ImageService, repo: AsyncMock
) -> None:
    repo.delete_image.return_value = True

    deleted = await service.delete_book_image(77)

    assert deleted is True
    repo.delete_image.assert_awaited_once_with(77)


@pytest.mark.asyncio
async def test_commit_images_delegates_to_repository(
    service: ImageService, repo: AsyncMock
) -> None:
    await service.commit_images()

    repo.commit_images.assert_awaited_once()
