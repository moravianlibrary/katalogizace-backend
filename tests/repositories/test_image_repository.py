import pytest
from typing import Any, Generator

from app.models.batch import Batch
from app.models.book import Book
from app.models.image import Image
from app.models.user import User
from app.repositories.image_repository import ImageRepository
from app.schemas.workflow.image import PageType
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


def create_image(*, book_id: int, page_type: PageType | None = None) -> Image:
    with TestingSessionLocal() as session:
        image = Image(book_id=book_id, page_type=page_type)
        session.add(image)
        session.commit()
        session.refresh(image)
        return image


@pytest.mark.asyncio
async def test_get_images_by_book_id_respects_fiducial_filter(
    image_repository: ImageRepository,
):
    book = create_book(label="filter")
    non_fiducial = create_image(book_id=book.id, page_type=PageType.TITLE_PAGE)
    unknown = create_image(book_id=book.id, page_type=PageType.UNKNOWN)
    fiducial = create_image(book_id=book.id, page_type=PageType.FIDUCIAL)

    all_images = await image_repository.get_images_by_book_id(book.id, exclude_fiducial=False)
    without_fiducial = await image_repository.get_images_by_book_id(
        book.id, exclude_fiducial=True
    )

    assert {image.id for image in all_images} == {
        non_fiducial.id,
        unknown.id,
        fiducial.id,
    }
    assert {image.page_type for image in without_fiducial} == {
        PageType.TITLE_PAGE,
        PageType.UNKNOWN,
    }


@pytest.mark.asyncio
async def test_get_image_by_id_returns_entity_and_none(image_repository: ImageRepository):
    book = create_book(label="get-image")
    image = create_image(book_id=book.id, page_type=PageType.UNKNOWN)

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
    fiducial = create_image(book_id=book.id, page_type=PageType.FIDUCIAL)
    create_image(book_id=book.id, page_type=PageType.TITLE_PAGE)

    fiducials = await image_repository.get_fiducial_image_by_book_id(book.id)

    assert len(fiducials) == 1
    assert fiducials[0].id == fiducial.id
    assert fiducials[0].page_type == PageType.FIDUCIAL


@pytest.mark.asyncio
async def test_update_image_page_type_updates_and_can_clear(image_repository: ImageRepository):
    book = create_book(label="update-single")
    image = create_image(book_id=book.id, page_type=None)

    updated = await image_repository.update_image_page_type(image.id, PageType.END_PAGE)
    assert updated is not None
    assert updated.page_type == PageType.END_PAGE

    cleared = await image_repository.update_image_page_type(image.id, None)
    assert cleared is not None
    assert cleared.page_type is None


@pytest.mark.asyncio
async def test_update_image_page_type_returns_none_for_missing_image(
    image_repository: ImageRepository,
):
    updated = await image_repository.update_image_page_type(999999, PageType.END_PAGE)
    assert updated is None


@pytest.mark.asyncio
async def test_update_image_page_type_batch_updates_only_target_book(
    image_repository: ImageRepository,
):
    book_a = create_book(label="batch-a")
    book_b = create_book(label="batch-b")

    a1 = create_image(book_id=book_a.id, page_type=None)
    a2 = create_image(book_id=book_a.id, page_type=PageType.UNKNOWN)
    b1 = create_image(book_id=book_b.id, page_type=PageType.UNKNOWN)

    updated_images = await image_repository.update_image_page_type_batch(
        book_a.id,
        [
            (a1.id, PageType.TITLE_PAGE.value),
            (a2.id, None),
            (b1.id, PageType.FIDUCIAL.value),
            (999999, PageType.BACK_COVER.value),
        ],
    )

    by_id = {image.id: image for image in updated_images}
    assert by_id[a1.id].page_type == PageType.TITLE_PAGE
    assert by_id[a2.id].page_type is None

    b1_fresh = await image_repository.get_image_by_id(b1.id)
    assert b1_fresh is not None
    assert b1_fresh.page_type == PageType.UNKNOWN


@pytest.mark.asyncio
async def test_create_book_image_sets_expected_page_type(image_repository: ImageRepository):
    book = create_book(label="create-one")

    fiducial = await image_repository.create_book_image(book.id, is_fiducial=True)
    normal = await image_repository.create_book_image(book.id, is_fiducial=False)

    assert fiducial.id is not None
    assert fiducial.page_type == PageType.FIDUCIAL
    assert normal.id is not None
    assert normal.page_type is None


@pytest.mark.asyncio
async def test_create_book_images_creates_requested_count(image_repository: ImageRepository):
    book = create_book(label="create-many")

    images = await image_repository.create_book_images(book.id, count=3)

    assert len(images) == 3
    assert all(image.id is not None for image in images)
    assert all(image.page_type is None for image in images)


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
    image = create_image(book_id=book.id, page_type=PageType.UNKNOWN)

    deleted = await image_repository.delete_image(image.id)
    missing_delete = await image_repository.delete_image(999999)
    after_delete = await image_repository.get_image_by_id(image.id)

    assert deleted is True
    assert missing_delete is False
    assert after_delete is None
