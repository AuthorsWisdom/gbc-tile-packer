"""Errors a person can fix by changing the command or the input files."""


class UserError(Exception):
    """Bad input. The message is safe to print as-is."""
