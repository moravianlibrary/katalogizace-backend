def count_non_ordering_characters(str_value: str) -> str:
    """Count non-ordering characters at the beginning of str_value 
    used in ind2 in 245 and ind1 in 830 

    Args:
       str_value 
    Returns:
        String representation of number of characters to skip for search
    """
    value = str_value.strip()
    if not value:
        return "0"

    # Common articles
    common_articles = [
        "the ",
        "a ",
        "an ",
        "der ",
        "die ",
        "das ",
        "le ",
        "la ",
        "les ",
        "un ",
        "une ",
    ]

    value_lower  = value.lower()

    for article in common_articles:
        if value_lower.startswith(article):
            return str(len(article))

    # Check for contractions like "l'" in French
    if len(value) >= 2 and value_lower[1] == "'":
        return "2"

    return "0"
