from sqlalchemy.orm import Mapped, mapped_column
from app.core.database.base import Base


class CityMARC(Base):
    __tablename__ = "cities_marc"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column()
    country_code: Mapped[str] = mapped_column()
    marc_code: Mapped[str] = mapped_column()
    population: Mapped[int] = mapped_column()
