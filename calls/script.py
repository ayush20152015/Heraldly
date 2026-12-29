"""The words spoken on every call."""


def opening_line(sender_name):
    """Every call says it is from an AI, and who sent it, before anything else."""
    return f"Hello. This is an automated call from an A.I. voice, with a message from {sender_name}."
