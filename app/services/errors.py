"""Reasons to refuse something. The message is shown to the user as it is."""


class Refused(Exception):
    """This isn't possible, or what was entered isn't valid."""


class NotFound(Refused):
    pass


class NotAllowed(Refused):
    """Someone else may do this, but not this person."""


class TooMany(Refused):
    """They tried too often."""
