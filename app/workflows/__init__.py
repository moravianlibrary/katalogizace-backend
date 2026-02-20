import string


if not hasattr(string, "join"):
    def _string_join(seq, sep=" "):
        return sep.join(seq)


    string.join = _string_join
