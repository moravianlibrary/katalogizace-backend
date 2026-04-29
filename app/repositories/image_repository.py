from fastapi import Depends
from sqlalchemy import select
from app.core.dependencies import get_db
from app.models.image import Image
from typing import Optional

from app.domain.enums.image import ImageCategory


class ImageRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_images_by_book_id(
        self, book_id: int, exclude_fiducial: bool
    ) -> list[Image]:
        query = select(Image).where(Image.book_id == book_id)
        result = await self.db.execute(query)
        images = result.scalars().all()
        if exclude_fiducial:
            images = [
                image
                for image in images
                if ImageCategory.FIDUCIAL.value not in (image.page_categories or [])
            ]
        return images

    async def get_image_by_id(self, image_id: int) -> Image | None:
        image = await self.db.get(Image, image_id)
        return image

    async def get_fiducial_image_by_book_id(self, book_id: int) -> list[Image]:
        query = select(Image).where(Image.book_id == book_id)

        result = await self.db.execute(query)
        images = [
            image
            for image in result.scalars().all()
            if ImageCategory.FIDUCIAL.value in (image.page_categories or [])
        ]
        return images

    async def update_image_categories(
        self, image_id: int, page_categories: list[ImageCategory] | None
    ) -> Image | None:
        image = await self.db.get(Image, image_id)
        if not image:
            return None

        image.page_categories = [category.value for category in (page_categories or [])]
        await self.db.commit()
        await self.db.refresh(image)
        return image

    async def update_image_categories_batch(
        self, book_id: int, images_data: list[tuple[int, list[str]]]
    ):
        """
        Update page categories for multiple images of a book.

        Args:
            book_id: The ID of the book
            images_data: List of tuples (image_id, page_categories).
        """
        for image_id, page_categories in images_data:
            image = await self.db.get(Image, image_id)
            if image and image.book_id == book_id:
                image.page_categories = page_categories

        await self.db.commit()

        return await self.get_images_by_book_id(book_id, False)

    async def create_book_image(
        self, book_id: int, page_categories: list[ImageCategory] | None
    ) -> Image:
        image = Image(
            book_id=book_id,
            page_categories=[category.value for category in (page_categories or [])],
        )

        self.db.add(image)
        await self.db.flush()

        return image

    async def create_book_images(self, book_id: int, count: int) -> list[Image]:
        """
        Create empty image records for a book and return them with their IDs.
        Image files should be uploaded to S3 using these IDs.

        Args:
            book_id: The ID of the book
            count: Number of images to create

        Returns:
            List of created Image objects with their PostgreSQL IDs
        """

        new_images = []
        for _ in range(count):
            image = Image(book_id=book_id, page_categories=[])
            self.db.add(image)
            new_images.append(image)

        # Flush to get IDs without committing
        await self.db.flush()

        for image in new_images:
            await self.db.refresh(image)

        return new_images

    async def delete_image(self, image_id: int) -> bool:
        image = await self.db.get(Image, image_id)
        if not image:
            return False

        await self.db.delete(image)
        await self.db.commit()
        return True

    async def commit_images(self):
        """Commit the image creation transaction"""
        await self.db.commit()
