from enum import Enum


class ImageCategory(str, Enum):
    TITLE_PAGE = "TitlePage"
    TABLE_OF_CONTENTS = "TableOfContents"
    FRONT_COVER = "FrontCover"
    BACK_COVER = "BackCover"
    IMPRESSUM = "Impressum"
    END_PAGE = "EndPage"
    FIDUCIAL = "Fiducial"
    MAP = "Map"
    ARTICLE = "Article"
    INDEX = "Index"
    UNKNOWN = "Unknown"
