from fastapi import Depends
from app.core.dependencies import get_db
from app.models.cities_marc import CityMARC
from sqlalchemy import select
from typing import Optional


class CityMARCRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def get_country_code_by_city(self, city_name: str) -> Optional[str]:
        query = (
            select(CityMARC.marc_code)
            .where(CityMARC.name == city_name)
            .order_by(CityMARC.population.desc())
            .limit(1)
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()
