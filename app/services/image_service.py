from typing import Annotated
from app.repositories.image_repository import ImageRepository
from fastapi import Depends
from app.schemas.workflow.image import BookImage

from app.domain.enums.image import PageType


class ImageService:
    def __init__(
        self, image_repository: Annotated[ImageRepository, Depends(ImageRepository)]
    ):
        self.image_repository = image_repository

    async def get_images_by_book_id(
        self, book_id: int, exclude_fiducial: bool = True
    ) -> list[BookImage]:
        images = await self.image_repository.get_images_by_book_id(
            book_id, exclude_fiducial
        )
        images = [
            BookImage(
                image_id=image.id,
                page_type=image.page_type,
            )
            for image in images
        ]
        return images

    async def get_image_by_id(self, image_id: int) -> BookImage | None:
        image_db = await self.image_repository.get_image_by_id(image_id)
        if not image_db:
            return None

        return BookImage(image_id=image_db.id, page_type=image_db.page_type)

    async def get_fiducial_image_by_book_id(self, book_id: int) -> BookImage | None:
        images = await self.image_repository.get_fiducial_image_by_book_id(book_id)
        if images:
            image = images[0]
            return BookImage(image_id=image.id, page_type=image.page_type)
        return None

    async def update_image_page_type(
        self, image_id: int, page_type: PageType | None
    ) -> BookImage | None:
        if page_type is None:
            return None
        updated_image = await self.image_repository.update_image_page_type(
            image_id, page_type
        )
        if not updated_image:
            return None
        return BookImage(
            image_id=updated_image.id,
            page_type=updated_image.page_type,
        )

    async def update_book_images_classification(
        self, book_id: int, images_data: list[tuple[int, str | None]]
    ) -> list[BookImage]:
        """Update page type classifications for existing images"""
        if not images_data:
            return []

        db_images = await self.image_repository.update_image_page_type_batch(
            book_id, images_data
        )
        return [
            BookImage(
                image_id=img.id,
                page_type=img.page_type,
            )
            for img in db_images
        ]

    async def create_book_image(self, book_id: int, page_type: PageType | None) -> BookImage:
        db_image = await self.image_repository.create_book_image(book_id, page_type)
        return BookImage(image_id=db_image.id, page_type=db_image.page_type)

    async def create_book_images(self, book_id: int, count: int) -> list[BookImage]:
        """
        Create empty image records for a book.
        Returns DB Image objects with IDs that should be used for file naming.
        """
        db_images = await self.image_repository.create_book_images(book_id, count)
        return [
            BookImage(image_id=image.id, page_type=image.page_type)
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
