from enum import Enum


class AUTAttribute(Enum):
    """Z39.50 attributes for AUT (Authority) database search."""

    PERSONAL_NAME = 1  # Osobní jméno
    CORPORATE_NAME = 2  # Název korporace
    CONFERENCE_NAME = 3  # Název konference
    UNIFORM_TITLE = 6  # Unifikovaný název
    IDENTIFICATION_NUMBER = 12  # Identifikační číslo

    SUBJECT_HEADING = 21  # Předmětové heslo
    GEOGRAPHIC_NAME = 58  # Geografické jméno

    PERSONAL_NAME_EXTENDED = 1003  # Osobní jméno
    PERSONAL_NAME_VARIANT = 1004  # Osobní jméno
    CORPORATE_NAME_EXTENDED = 1005  # Název korporace
    CONFERENCE_NAME_EXTENDED = 1006  # Název konference
    STANDARD_IDENTIFIER = 1007  # Standardní identifikátor
    SYSTEM_NUMBER = 1032  # Systémové číslo
    ANYWHERE = 1035  # Kdekoliv (všechna pole)

    PROCESSED = 2000  # Zpracováno
    PROPOSALS = 2001  # Návrhy

    PERSONAL_NAME_WITH_ID = 2003  # Osobní jméno + ident. číslo (pouze pro rejstřík)
    CORPORATE_CONFERENCE_WITH_ID = (
        2005  # Název korp./konf. + ident. číslo (pouze pro rejstřík)
    )

    KONSPEKT_SUBJECT = 5005  # Konspekt u předmětových hesel (pouze pro rejstřík)
    CHRONOLOGICAL_DATA = 5010  # Chronologický údaj
    FORMAL_DESCRIPTOR = 5011  # Formální deskriptor
    KONSPEKT_ENTRY = (
        5015  # Konspekt - vlastní heslo (spolehlivé jen pro slovní vyjádření)
    )
    OLD_PRINTS_CITIES = 5059  # Města pro staré tisky
