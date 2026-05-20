from typing import Annotated
from app.repositories.image_repository import ImageRepository
from fastapi import Depends
from app.schemas.workflow.image import BookImage

from app.domain.enums.image import ImageCategory


class ImageService:
    def __init__(
        self, image_repository: Annotated[ImageRepository, Depends(ImageRepository)]
    ):
        self.image_repository = image_repository

    @staticmethod
    def _to_image_categories(page_categories: list[str] | None) -> list[ImageCategory]:
        return [ImageCategory(category) for category in (page_categories or [])]

    async def get_images_by_book_id(
        self, book_id: int, exclude_fiducial: bool = True
    ) -> list[BookImage]:
        images = await self.image_repository.get_images_by_book_id(
            book_id, exclude_fiducial
        )
        images = [
            BookImage(
                image_id=image.id,
                page_categories=self._to_image_categories(image.page_categories),
            )
            for image in images
        ]
        return images

    async def get_image_by_id(self, image_id: int) -> BookImage | None:
        image_db = await self.image_repository.get_image_by_id(image_id)
        if not image_db:
            return None

        return BookImage(
            image_id=image_db.id,
            page_categories=self._to_image_categories(image_db.page_categories),
        )

    async def get_fiducial_image_by_book_id(self, book_id: int) -> BookImage | None:
        images = await self.image_repository.get_fiducial_image_by_book_id(book_id)
        if images:
            image = images[0]
            return BookImage(
                image_id=image.id,
                page_categories=self._to_image_categories(image.page_categories),
            )
        return None

    async def update_image_categories(
        self, image_id: int, page_categories: list[ImageCategory] | None
    ) -> BookImage | None:
        if page_categories is None:
            return None
        updated_image = await self.image_repository.update_image_categories(
            image_id, page_categories
        )
        if not updated_image:
            return None
        return BookImage(
            image_id=updated_image.id,
            page_categories=self._to_image_categories(updated_image.page_categories),
        )

    async def update_book_images_classification(
        self, book_id: int, images_data: list[tuple[int, list[str]]]
    ) -> list[BookImage]:
        """Update page category classifications for existing images."""
        if not images_data:
            return []

        db_images = await self.image_repository.update_image_categories_batch(
            book_id, images_data
        )
        return [
            BookImage(
                image_id=img.id,
                page_categories=self._to_image_categories(img.page_categories),
            )
            for img in db_images
        ]

    async def create_book_image(
        self, book_id: int, page_categories: list[ImageCategory] | None
    ) -> BookImage:
        db_image = await self.image_repository.create_book_image(book_id, page_categories)
        return BookImage(
            image_id=db_image.id,
            page_categories=self._to_image_categories(db_image.page_categories),
        )

    async def create_book_images(self, book_id: int, count: int) -> list[BookImage]:
        """
        Create empty image records for a book.
        Returns DB Image objects with IDs that should be used for file naming.
        """
        db_images = await self.image_repository.create_book_images(book_id, count)
        return [
            BookImage(
                image_id=image.id,
                page_categories=self._to_image_categories(image.page_categories),
            )
            for image in db_images
        ]

    async def delete_book_image(self, image_id: int) -> bool:
        """
        Delete image record from the database
        """
        return await self.image_repository.delete_image(image_id)

    async def commit_images(self):
        """Commit image creation transaction"""
        await self.image_repository.commit_images()
