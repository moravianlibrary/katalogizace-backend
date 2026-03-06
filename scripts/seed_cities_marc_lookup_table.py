from pathlib import Path
import asyncio
import sys
from datasets import load_dataset
from sqlalchemy import delete, insert, text, select

# Add the project root to the Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.models.cities_marc import CityMARC  # noqa: E402
from app.core.database.db import AsyncSessionLocal, engine  # noqa: E402

DATASET_NAME = "vojtam/CityMarcCode"
DATASET_SPLIT = "train"
BATCH_SIZE = 100000

FORCE = False


async def seed_cities_marc_lookup_table():
    dataset = load_dataset(DATASET_NAME, split=DATASET_SPLIT, streaming=True)
    async with AsyncSessionLocal() as session:
        exists = await session.scalar(text("SELECT 1 FROM cities_marc LIMIT 1"))
        if exists is not None and not FORCE:
            print("table is already populated, exiting!")
            return
        if session.bind and session.bind.dialect.name == "postgresql":
            await session.execute(text("TRUNCATE TABLE cities_marc RESTART IDENTITY"))
        else:
            await session.execute(delete(CityMARC))
        await session.commit()

        total_inserted = 0

        for batch in dataset.iter(batch_size=BATCH_SIZE):
            rows_to_insert = []
            for city_name, country_code, marc_code, population in zip(
                batch["city_name"],
                batch["country_code"],
                batch["marc_code"],
                batch["population"],
            ):
                if (
                    not city_name
                    or not country_code
                    or not marc_code
                    or population is not None
                ):
                    continue

                rows_to_insert.append(
                    {
                        "name": city_name,
                        "country_code": country_code,
                        "marc_code": marc_code,
                        "population": int(population),
                    }
                )

            if rows_to_insert:
                await session.execute(insert(CityMARC), rows_to_insert)
                await session.commit()
                total_inserted += len(rows_to_insert)
                print(f"Inserted {total_inserted} rows")

        print(f"Seeding finished. Total inserted rows: {total_inserted}")


async def main():
    engine.echo = False
    await seed_cities_marc_lookup_table()


if __name__ == "__main__":
    asyncio.run(main())
