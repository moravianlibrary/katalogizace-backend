import pytest
from typing import Any, Generator

from app.models.batch import Batch
from app.models.book import Book
from app.models.image import Image
from app.models.user import User
from app.domain.enums.image import ImageCategory
from app.repositories.image_repository import ImageRepository
from tests.test_db import AsyncSessionAdapter, TestingSessionLocal, reset_database


@pytest.fixture
def image_repository() -> Generator[ImageRepository, Any, Any]:
    reset_database()
    session = TestingSessionLocal()
    adapter = AsyncSessionAdapter(session)
    repo = ImageRepository(db=adapter)
    try:
        yield repo
    finally:
        session.close()


def create_book(*, label: str) -> Book:
    with TestingSessionLocal() as session:
        user = User(
            email=f"{label}@example.com",
            full_name=f"{label} user",
            hashed_password="hashed",
        )
        session.add(user)
        session.flush()

        batch = Batch(
            name=f"batch-{label}",
            description="desc",
            created_by=user.email,
        )
        session.add(batch)
        session.flush()

        book = Book(batch_id=batch.id, created_by=user.email)
        session.add(book)
        session.commit()
        session.refresh(book)
        return book


def create_image(*, book_id: int, page_categories: list[ImageCategory] | None = None) -> Image:
    with TestingSessionLocal() as session:
        image = Image(
            book_id=book_id,
            page_categories=[category.value for category in (page_categories or [])],
        )
        session.add(image)
        session.commit()
        session.refresh(image)
        return image


@pytest.mark.asyncio
async def test_get_images_by_book_id_respects_fiducial_filter(
    image_repository: ImageRepository,
):
    book = create_book(label="filter")
    non_fiducial = create_image(book_id=book.id, page_categories=[ImageCategory.TITLE_PAGE])
    unknown = create_image(book_id=book.id, page_categories=[ImageCategory.UNKNOWN])
    fiducial = create_image(book_id=book.id, page_categories=[ImageCategory.FIDUCIAL])

    all_images = await image_repository.get_images_by_book_id(book.id, exclude_fiducial=False)
    without_fiducial = await image_repository.get_images_by_book_id(
        book.id, exclude_fiducial=True
    )

    assert {image.id for image in all_images} == {
        non_fiducial.id,
        unknown.id,
        fiducial.id,
    }
    assert {tuple(image.page_categories) for image in without_fiducial} == {
        (ImageCategory.TITLE_PAGE.value,),
        (ImageCategory.UNKNOWN.value,),
    }


@pytest.mark.asyncio
async def test_get_image_by_id_returns_entity_and_none(image_repository: ImageRepository):
    book = create_book(label="get-image")
    image = create_image(book_id=book.id, page_categories=[ImageCategory.UNKNOWN])

    fetched = await image_repository.get_image_by_id(image.id)
    missing = await image_repository.get_image_by_id(999999)

    assert fetched is not None
    assert fetched.id == image.id
    assert missing is None


@pytest.mark.asyncio
async def test_get_fiducial_image_by_book_id_returns_only_fiducials(
    image_repository: ImageRepository,
):
    book = create_book(label="fiducials")
    fiducial = create_image(book_id=book.id, page_categories=[ImageCategory.FIDUCIAL])
    create_image(book_id=book.id, page_categories=[ImageCategory.TITLE_PAGE])

    fiducials = await image_repository.get_fiducial_image_by_book_id(book.id)

    assert len(fiducials) == 1
    assert fiducials[0].id == fiducial.id
    assert fiducials[0].page_categories == [ImageCategory.FIDUCIAL.value]


@pytest.mark.asyncio
async def test_update_image_categories_updates_and_can_clear(image_repository: ImageRepository):
    book = create_book(label="update-single")
    image = create_image(book_id=book.id, page_categories=[])

    updated = await image_repository.update_image_categories(image.id, [ImageCategory.LAST_PAGE_ARABIC])
    assert updated is not None
    assert updated.page_categories == [ImageCategory.LAST_PAGE_ARABIC.value]

    cleared = await image_repository.update_image_categories(image.id, None)
    assert cleared is not None
    assert cleared.page_categories == []


@pytest.mark.asyncio
async def test_update_image_categories_returns_none_for_missing_image(
    image_repository: ImageRepository,
):
    updated = await image_repository.update_image_categories(999999, [ImageCategory.LAST_PAGE_ARABIC])
    assert updated is None


@pytest.mark.asyncio
async def test_update_image_categories_batch_updates_only_target_book(
    image_repository: ImageRepository,
):
    book_a = create_book(label="batch-a")
    book_b = create_book(label="batch-b")

    a1 = create_image(book_id=book_a.id, page_categories=[])
    a2 = create_image(book_id=book_a.id, page_categories=[ImageCategory.UNKNOWN])
    b1 = create_image(book_id=book_b.id, page_categories=[ImageCategory.UNKNOWN])

    updated_images = await image_repository.update_image_categories_batch(
        book_a.id,
        [
            (a1.id, [ImageCategory.TITLE_PAGE.value]),
            (a2.id, []),
            (b1.id, [ImageCategory.FIDUCIAL.value]),
            (999999, [ImageCategory.BACK_COVER.value]),
        ],
    )

    by_id = {image.id: image for image in updated_images}
    assert by_id[a1.id].page_categories == [ImageCategory.TITLE_PAGE.value]
    assert by_id[a2.id].page_categories == []

    b1_fresh = await image_repository.get_image_by_id(b1.id)
    assert b1_fresh is not None
    assert b1_fresh.page_categories == [ImageCategory.UNKNOWN.value]


@pytest.mark.asyncio
async def test_create_book_image_sets_expected_page_categories(image_repository: ImageRepository):
    book = create_book(label="create-one")

    fiducial = await image_repository.create_book_image(book.id, [ImageCategory.FIDUCIAL])
    normal = await image_repository.create_book_image(book.id, None)

    assert fiducial.id is not None
    assert fiducial.page_categories == [ImageCategory.FIDUCIAL.value]
    assert normal.id is not None
    assert normal.page_categories == []


@pytest.mark.asyncio
async def test_create_book_images_creates_requested_count(image_repository: ImageRepository):
    book = create_book(label="create-many")

    images = await image_repository.create_book_images(book.id, count=3)

    assert len(images) == 3
    assert all(image.id is not None for image in images)
    assert all(image.page_categories == [] for image in images)


@pytest.mark.asyncio
async def test_commit_images_persists_flushed_records(image_repository: ImageRepository):
    book = create_book(label="commit")

    created = await image_repository.create_book_images(book.id, count=2)
    await image_repository.commit_images()

    with TestingSessionLocal() as session:
        persisted = session.query(Image).filter(Image.book_id == book.id).all()

    assert len(persisted) == 2
    assert {image.id for image in persisted} == {img.id for img in created}


@pytest.mark.asyncio
async def test_delete_image_deletes_existing_and_handles_missing(
    image_repository: ImageRepository,
):
    book = create_book(label="delete")
    image = create_image(book_id=book.id, page_categories=[ImageCategory.UNKNOWN])

    deleted = await image_repository.delete_image(image.id)
    missing_delete = await image_repository.delete_image(999999)
    after_delete = await image_repository.get_image_by_id(image.id)

    assert deleted is True
    assert missing_delete is False
    assert after_delete is None
