from pathlib import Path
import asyncio
import sys

# Add the project root to the Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.models.cities_marc import CityMARC
from app.core.database.db import AsyncSessionLocal
import polars as pl
from sqlalchemy import delete


async def seed_cities_marc_lookup_table():
    df = pl.read_csv("../data/cities_marc_lookup_expanded.csv")
    df = df.drop_nulls()
    async with AsyncSessionLocal() as session:
        await session.execute(delete(CityMARC))
        for i, row in enumerate(df.iter_rows(named=True)):
            if i % 1000 == 0:
                print(f"Processed {i} rows")
            city_marc = CityMARC(
                name=row["city_name"],
                country_code=row["country_code"],
                marc_code=row["marc_code"],
                population=row["population"],
            )
            session.add(city_marc)
        await session.commit()


if __name__ == "__main__":
    asyncio.run(seed_cities_marc_lookup_table())
